FROM python:3.13-slim
WORKDIR /app
# MALLOC_ARENA_MAX: glibc otherwise keeps freed memory in one arena per thread; the API host has 512 MB in all
ENV MALLOC_ARENA_MAX=2 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FSH_PDF_FONT_PATH=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
# DejaVu gives PDF exports full Latin/French coverage (otherwise text is transliterated to Latin-1);
# pg_dump/pg_restore for the backup and restore-test jobs must match the server's major version (16): Debian
# trixie ships only v17, whose pg_restore sends settings a v16 server rejects, so add the PGDG repository.
# Change PG_CLIENT_MAJOR together with the Render database version.
# libexpat1: rasterio's bundled GDAL links the system expat, which the slim image leaves out (CHIRPS v3).
ARG PG_CLIENT_MAJOR=16
RUN export DEBIAN_FRONTEND=noninteractive && apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core libexpat1 postgresql-common \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends postgresql-client-${PG_CLIENT_MAJOR} \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock \
    && python -c "import numpy, rasterio; print('rasterio', rasterio.__version__, 'GDAL', rasterio.__gdal_version__)"
COPY . .
# The entrypoint starts as root only to make a mounted disk writable, then drops to `fsh` (see the script).
RUN useradd -m fsh && mkdir -p /data && chown fsh /data \
    && sed -i 's/\r$//' docker-entrypoint.sh && chmod +x docker-entrypoint.sh
EXPOSE 8000
HEALTHCHECK CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\",\"8000\")}/health')"
ENTRYPOINT ["/app/docker-entrypoint.sh"]
