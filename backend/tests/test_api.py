"""Tests d'intégration : nécessitent PostgreSQL + pgvector (TEST_DATABASE_URL). Exécutés en CI."""
import os

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL non défini")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app.db import engine
    from app.main import app

    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def admin(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@p23.local", "password": "admin1234"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_full_flow(client, admin):
    col = client.post("/api/v1/collections", json={"nom": "tests", "publique": False}, headers=admin).json()
    body = b"# Guide mot de passe\n\nPour reinitialiser votre mot de passe, cliquez sur le lien recu par email."
    r = client.post("/api/v1/documents", files={"file": ("guide.md", body)},
                    data={"collection_id": col["id"], "categorie": "support"}, headers=admin)
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]

    doc = client.get(f"/api/v1/documents/{doc_id}", headers=admin).json()
    assert doc["statut"] == "indexe" and doc["titre"] == "Guide mot de passe" and doc["langue"] == "fr"

    # doublon : même contenu -> même document
    r2 = client.post("/api/v1/documents", files={"file": ("copie.md", body)},
                     data={"collection_id": col["id"]}, headers=admin)
    assert r2.json()["id"] == doc_id

    for mode in ("semantic", "lexical", "hybrid"):
        res = client.post("/api/v1/search", json={"query": "réinitialiser mot de passe", "mode": mode}, headers=admin)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["resultats"] and data["resultats"][0]["document_id"] == doc_id

    res = client.post("/api/v1/search", json={"query": "mot de passe", "filters": {"langues": ["en"]}}, headers=admin)
    assert res.json()["resultats"] == []

    # contrôle d'accès : un lecteur ne voit pas la collection privée
    client.post("/api/v1/users", json={"email": "lecteur@p23.local", "password": "lecteur123", "role": "lecteur"},
                headers=admin)
    tok = client.post("/api/v1/auth/login", json={"email": "lecteur@p23.local", "password": "lecteur123"}).json()
    reader = {"Authorization": f"Bearer {tok['access_token']}"}
    assert client.post("/api/v1/search", json={"query": "mot de passe"}, headers=reader).json()["resultats"] == []
    assert client.get(f"/api/v1/documents/{doc_id}", headers=reader).status_code == 404

    # feedback + stats
    search = client.post("/api/v1/search", json={"query": "mot de passe"}, headers=admin).json()
    fb = client.post("/api/v1/feedback", json={"requete_id": search["requete_id"],
                                               "passage_id": search["resultats"][0]["passage_id"], "note": 1},
                     headers=admin)
    assert fb.status_code == 201
    stats = client.get("/api/v1/stats", headers=admin).json()
    assert stats["requetes"]["total"] >= 4 and stats["feedback"]["positifs"] == 1

    # clé d'API
    key = client.post("/api/v1/api-keys", json={"nom": "ci"}, headers=admin).json()["cle"]
    assert client.post("/api/v1/search", json={"query": "mot"}, headers={"X-API-Key": key}).status_code == 200

    assert client.delete(f"/api/v1/documents/{doc_id}", headers=admin).status_code == 204
    assert client.get(f"/api/v1/documents/{doc_id}", headers=admin).status_code == 404
