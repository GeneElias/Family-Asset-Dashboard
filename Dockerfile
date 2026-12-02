FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_DATA_DIR=/var/data COOKIE_SECURE=true
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements-lock.txt ./
RUN python -m pip install --no-cache-dir -r requirements-lock.txt
COPY app ./app
COPY start.sh ./
RUN mkdir -p /var/data && chmod 700 /var/data && chmod +x start.sh
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT',os.getenv('APP_PORT','3000'))+'/healthz')"
CMD ["./start.sh"]
