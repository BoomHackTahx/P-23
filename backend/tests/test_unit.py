import io

import numpy as np
import pytest
import httpx
from fastapi import HTTPException

from app.services.chunking import chunk_text, count_tokens
from app.services.embeddings import HashProvider
from app.services.extraction import extract, normalize_type, validate_content
from app.services.language import detect_language
from app.routers.documents import _check_public_url, _fetch_public_url
from app.services.search import _tsquery_or, highlight, rrf_fuse
from eval.metrics import mrr, ndcg_at_k, recall_at_k


def test_fetch_public_url_follows_and_revalidates_redirects(monkeypatch):
    checked = []
    monkeypatch.setattr("app.routers.documents._check_public_url", checked.append)
    responses = [
        httpx.Response(301, headers={"location": "https://www.google.com/"}, request=httpx.Request("GET", "https://google.com")),
        httpx.Response(200, text="<html>OK</html>", request=httpx.Request("GET", "https://www.google.com/")),
    ]

    class Client:
        def get(self, url, headers):
            return responses.pop(0)

    final_url, response = _fetch_public_url(Client(), "https://google.com")

    assert final_url == "https://www.google.com/"
    assert response.status_code == 200
    assert checked == ["https://google.com", "https://www.google.com/"]


def test_fetch_public_url_rejects_private_redirect(monkeypatch):
    def check(url):
        if url == "http://127.0.0.1/admin":
            raise HTTPException(422, "Adresse non autorisée")

    monkeypatch.setattr("app.routers.documents._check_public_url", check)
    requests = []
    responses = [httpx.Response(
        302,
        headers={"location": "http://127.0.0.1/admin"},
        request=httpx.Request("GET", "https://public.example"),
    )]

    class Client:
        def get(self, url, headers):
            requests.append(url)
            return responses.pop(0)

    with pytest.raises(HTTPException, match="Adresse non autorisée"):
        _fetch_public_url(Client(), "https://public.example")

    assert requests == ["https://public.example"]


def test_check_public_url_rejects_private_addresses(monkeypatch):
    monkeypatch.setattr(
        "app.routers.documents.socket.getaddrinfo",
        lambda *args: [(2, 1, 6, "", ("127.0.0.1", 0))],
    )

    with pytest.raises(HTTPException, match="Adresse non autorisée"):
        _check_public_url("http://private.example")


# ---------- chunking

def _text(n_sentences: int) -> str:
    return " ".join(f"Phrase numéro {i} décrivant le fonctionnement du moteur de recherche." for i in range(n_sentences))


def test_chunk_sizes_and_overlap():
    chunks = chunk_text(_text(300), size=300, overlap_ratio=0.15)
    assert len(chunks) > 5
    for c in chunks[:-1]:
        assert 200 <= c.n_tokens <= 400, c.n_tokens
    # chevauchement : la fin d'un passage se retrouve au début du suivant
    a, b = chunks[0].text, chunks[1].text
    assert a.split(". ")[-1][:30] in b


def test_chunk_short_text_single_passage():
    chunks = chunk_text("Un texte court.", size=300)
    assert len(chunks) == 1 and chunks[0].position == 0


def test_chunk_huge_paragraph_is_split():
    chunks = chunk_text("mot " * 2000, size=300)
    assert all(c.n_tokens <= 400 for c in chunks)
    assert sum(1 for _ in chunks) >= 5


def test_count_tokens():
    assert count_tokens("Bonjour, le monde !") == 5


# ---------- langue

@pytest.mark.parametrize("text,lang", [
    ("Comment réinitialiser mon mot de passe sur la plateforme ?", "fr"),
    ("How do I reset my password on the platform?", "en"),
    ("¿Cómo puedo restablecer mi contraseña en la plataforma?", "es"),
    ("كيف يمكنني إعادة تعيين كلمة المرور الخاصة بي؟", "ar"),
    ("Ahoana no hanovana ny tenimiafina amin'ny sehatra?", "mg"),
])
def test_detect_language(text, lang):
    assert detect_language(text) == lang


# ---------- extraction

def test_extract_html_and_md():
    ex = extract(b"<html><head><title>Guide</title></head><body><script>x()</script><p>Bonjour</p></body></html>", "html")
    assert ex.title == "Guide" and ex.text == "Bonjour"
    ex = extract(b"# Titre\n\nDu **texte**.", "md")
    assert ex.title == "Titre" and "Du texte." in ex.text


def test_extract_csv():
    ex = extract(b"nom,ville\nRakoto,Ambositra\nRabe,Antsirabe\n", "csv")
    assert "nom: Rakoto; ville: Ambositra" in ex.text


def test_extract_docx():
    import docx

    d = docx.Document()
    d.add_paragraph("Paragraphe Word")
    d.core_properties.title = "Doc test"
    buf = io.BytesIO()
    d.save(buf)
    ex = extract(buf.getvalue(), "docx")
    assert ex.title == "Doc test" and "Paragraphe Word" in ex.text


def test_extract_pdf():
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Bonjour depuis un PDF")
    ex = extract(doc.tobytes(), "pdf")
    assert "Bonjour depuis un PDF" in ex.text


def test_validate_content_rejects_fake_pdf():
    with pytest.raises(ValueError):
        validate_content(b"not a pdf", "pdf")
    assert normalize_type("a.HTM") == "html"


# ---------- recherche

def test_rrf_fuse():
    fused = rrf_fuse([[1, 2, 3], [3, 1, 4]], k=60)
    ids = [i for i, _ in fused]
    assert ids[0] == 1 and ids[1] == 3 and set(ids) == {1, 2, 3, 4}


def test_tsquery_or_sanitizes():
    assert _tsquery_or("mot de passe & ' |") == "mot | de | passe"
    assert _tsquery_or("!!!") is None


def test_highlight_escapes_and_marks():
    out = highlight("Le <b>mot de passe</b> doit être réinitialisé.", "mot passe reinitialise")
    assert "&lt;b&gt;" in out and "<mark>mot</mark>" in out and "<mark>réinitialisé</mark>" in out


def test_hash_embeddings_normalized_and_similar():
    p = HashProvider(384)
    a, b, c = (np.array(p.embed_query(t)) for t in ("réinitialiser mot de passe", "réinitialisation du mot de passe", "recette de cuisine"))
    assert abs(np.linalg.norm(a) - 1) < 1e-5
    assert a @ b > a @ c


# ---------- métriques

def test_metrics():
    ranked, relevant = [5, 2, 9, 1], {2, 1}
    assert recall_at_k(ranked, relevant, 10) == 1.0
    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert mrr(ranked, relevant) == 0.5
    assert 0 < ndcg_at_k(ranked, relevant, 10) < 1
    assert ndcg_at_k([2, 1], relevant, 10) == pytest.approx(1.0)
