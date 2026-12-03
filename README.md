# P23 · Moteur de recherche sémantique multilingue

Recherche **sémantique**, **lexicale** et **hybride** (fusion RRF) sur des documents en français, anglais,
malgache, espagnol et arabe, avec recherche cross-lingue (une requête FR retrouve un document EN ou MG).

| Couche | Techno |
|---|---|
| API | FastAPI (Python 3.12) |
| Embeddings | `intfloat/multilingual-e5-small` via sentence-transformers (configurable : e5-base, BGE-M3) |
| Reranker (option) | `BAAI/bge-reranker-v2-m3` |
| Index vectoriel + lexical | PostgreSQL 16 + pgvector (HNSW cosinus) + `tsvector` (GIN) |
| Indexation async | Celery + Redis (worker + beat) |
| Front | Next.js 16 / React 19 |
| Déploiement | Docker Compose |

## Démarrage

Prérequis : Docker + Docker Compose, ~4 Go de RAM.

```bash
cp .env.example .env      # adapter JWT_SECRET / ADMIN_PASSWORD
make up                   # = docker compose up -d --build
make seed                 # documents de démonstration multilingues
```

- Interface : http://localhost:3000 (admin@p23.local / admin1234 par défaut)
- API + Swagger : http://localhost:8000/docs
- Métriques Prometheus : http://localhost:8000/metrics

Au premier démarrage, l'API télécharge le modèle d'embeddings (~470 Mo) dans le volume `models` :
compter quelques minutes avant que le healthcheck passe (`make logs`).

### Sans Docker (dev)

```bash
# Postgres avec pgvector + Redis requis
cd backend
pip install -r requirements-dev.txt -r requirements-ml.txt
export DATABASE_URL=postgresql+psycopg://p23:p23@localhost:5432/p23 INDEXING_MODE=sync
uvicorn app.main:app --reload
# autre terminal
cd frontend && npm install && npm run dev
```

`INDEXING_MODE=sync` indexe dans le process API (pas besoin de worker). `EMBEDDING_PROVIDER=hash`
remplace le modèle par des embeddings de n-grammes : utile pour les tests, **sans** capacité cross-lingue.

## Utilisation de l'API

```bash
TOKEN=$(curl -s localhost:8000/api/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"admin@p23.local","password":"admin1234"}' | jq -r .access_token)

# Indexer un document
curl -H "Authorization: Bearer $TOKEN" -F file=@guide.pdf -F categorie=support localhost:8000/api/v1/documents

# Rechercher
curl -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' localhost:8000/api/v1/search \
  -d '{"query":"comment réinitialiser mon mot de passe","mode":"hybrid","filters":{"langues":["en","mg"]},"top_k":10}'
```

Les intégrations tierces utilisent une clé d'API (onglet *Clés d'API*) dans l'en-tête `X-API-Key`.

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/api/v1/auth/login` | — |
| POST | `/api/v1/search` · GET `/api/v1/suggest?q=` | lecteur |
| POST | `/api/v1/feedback` | lecteur |
| GET | `/api/v1/documents`, `/documents/{id}`, `/documents/{id}/file` | lecteur |
| POST | `/api/v1/documents` (fichier), `/documents/url` | éditeur |
| DELETE | `/api/v1/documents/{id}` | éditeur |
| CRUD | `/api/v1/collections`, `/collections/{id}/membres` | éditeur |
| POST | `/api/v1/reindex` | admin |
| GET | `/api/v1/stats` | admin |
| CRUD | `/api/v1/users` | admin |
| CRUD | `/api/v1/api-keys` | tous |

## Pipeline

**Indexation** : hash SHA-256 (anti-doublon par collection) → extraction (PyMuPDF, python-docx,
BeautifulSoup, CSV) → détection de langue (langdetect + heuristique malgache) → passages de 200-400
tokens, chevauchement 15 % → embeddings par lots → `passages` (vecteur HNSW + tsvector).

**Recherche** : normalisation + langue → embedding requête (`query:` e5) → top 50 vectoriel + top 50
lexical, filtres et droits appliqués en SQL → fusion RRF (k=60) → reranking optionnel du top 20 →
10 meilleurs documents avec extrait surligné.

**Ingestion** : envoi manuel, URL (protection SSRF, suivi sécurisé de cinq redirections maximum),
dossier surveillé (`./watch/<collection>/…`, scanné chaque minute par le worker ; un fichier
modifié est réindexé).

## Droits d'accès

Un utilisateur ne voit que les collections **publiques**, celles qu'il **possède** ou dont il est
**membre** ; l'admin voit tout. Le filtre est appliqué dans la requête SQL de recherche elle-même.

## Qualité

```bash
make eval   # Recall@10, MRR, nDCG@10, écart cross-lingue, latence p95 par mode
```

Le jeu `backend/eval/dataset.sample.jsonl` (10 requêtes) n'est qu'un exemple : le cahier des charges
prévoit 200 à 500 requêtes annotées. Pour comparer les modèles (phase 1), changer `EMBEDDING_MODEL` /
`EMBEDDING_DIM`, `make reset && make up && make seed && make eval`.

## Tests

```bash
make test       # tests unitaires (chunking, langue, extraction, RRF, métriques)
make test-api   # intégration complète, nécessite Postgres + pgvector (TEST_DATABASE_URL)
```

La CI GitHub Actions lance les deux (service pgvector), la couverture (seuil 70 %), le build Next.js
et `docker compose build`.

## Limites connues de la V1

- Le score lexical est `ts_rank_cd` de PostgreSQL (configuration `simple`, sans stemming), une
  approximation de BM25. Pour un vrai BM25 et des analyseurs par langue : migrer vers OpenSearch
  (prévu par le CDC au-delà de quelques millions de passages).
- Pas d'OCR des PDF scannés : ils passent en statut `erreur` (« aucun texte extrait »). Tesseract est
  à brancher dans `services/extraction.py`.
- Pas d'analyse antivirus des fichiers envoyés (validation de type, signature et taille uniquement).
- La correction orthographique calcule son vocabulaire via `ts_stat`, coûteux au-delà de ~1 M de
  passages : à remplacer par une table de vocabulaire maintenue à l'indexation.
- Schéma créé au démarrage (`create_all`) : ajouter Alembic avant la première évolution de schéma.
- Grafana n'est pas inclus ; `/metrics` est prêt pour Prometheus.
