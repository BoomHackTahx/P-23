.PHONY: up down logs seed eval test test-api reset

up:            ## Construit et démarre toute la stack
	@test -f .env || cp .env.example .env
	@mkdir -p watch
	docker compose up -d --build

down:
	docker compose down

reset:         ## Supprime aussi les données (base, fichiers, modèles)
	docker compose down -v

logs:
	docker compose logs -f api worker

seed:          ## Charge les documents de démonstration multilingues
	docker compose exec api python -m scripts.seed

eval:          ## Évalue Recall@10 / MRR / nDCG@10 sur le jeu d'exemple
	docker compose exec api python -m eval.evaluate --api http://localhost:8000

test:          ## Tests unitaires (sans base)
	cd backend && python -m pytest -q

test-api:      ## Tests d'intégration (base pgvector requise)
	cd backend && TEST_DATABASE_URL=$${TEST_DATABASE_URL:-postgresql+psycopg://p23:p23@localhost:5432/p23_test} python -m pytest -q
