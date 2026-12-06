# Astra Agent — Docker image (app only; Ollama runs in its own container).
# Build:  docker build -t astra-agent .
# Run:    docker run -d -p 8000:8000 \
#             -v astra-data:/app/data \
#             -e OLLAMA_URL=http://host.docker.internal:11434 \
#             astra-agent
FROM python:3.11-slim

WORKDIR /app

# slim image extras needed by piper/onnxruntime & friends
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY config.json ./config.json
COPY scripts ./scripts

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4)" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
