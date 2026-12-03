FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# torch CPU (évite ~2 Go de dépendances CUDA)
RUN pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt requirements-ml.txt ./
RUN pip install -r requirements.txt -r requirements-ml.txt

COPY . .

# Téléchargement optionnel du modèle à la construction (sinon au premier démarrage, dans le volume /models)
ARG PRELOAD_MODEL=""
RUN if [ -n "$PRELOAD_MODEL" ]; then python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('$PRELOAD_MODEL')"; fi

RUN useradd -m -u 1000 app && mkdir -p /data/files /models && chown -R app /data /models /app
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
