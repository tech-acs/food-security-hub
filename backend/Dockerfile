FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FSH_PDF_FONT_PATH=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
# DejaVu gives PDF exports full Latin/French coverage (otherwise text is transliterated to Latin-1);
# postgresql-client provides pg_dump/pg_restore for the backup and restore-test jobs (v17 dumps a v16 server)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core postgresql-client && rm -rf /var/lib/apt/lists/*
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY . .
# The entrypoint starts as root only to make a mounted disk writable, then drops to `fsh` (see the script).
RUN useradd -m fsh && mkdir -p /data && chown fsh /data \
    && sed -i 's/\r$//' docker-entrypoint.sh && chmod +x docker-entrypoint.sh
EXPOSE 8000
HEALTHCHECK CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\",\"8000\")}/health')"
ENTRYPOINT ["/app/docker-entrypoint.sh"]
