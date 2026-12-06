# Astra Agent — cloud-brain server for Hugging Face Spaces
#
# This file is a COPY of deploy/Dockerfile.cloud placed at the repo root,
# because Hugging Face Spaces looks for "Dockerfile" in the root.
# The thinking happens on the free Groq cloud brain — no GPU, no Ollama.
FROM python:3.11-slim

WORKDIR /app

# slim image extras needed by the non-heavy deps
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Only the packages a cloud-brain server needs (small, fast build)
COPY deploy/requirements.cloud.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts
COPY deploy/config.cloud.json ./config.json

EXPOSE 7860

# Hugging Face Spaces expects the app on port 7860
CMD python -m uvicorn app.main:app --host 0.0.0.0 --port 7860
