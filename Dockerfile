# Immagine dell'applicazione (sito + gestionale + worker email).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_ENV=production \
    MEDIA_ROOT=/data/media \
    STATIC_ROOT=/app/staticfiles

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Valori fittizi solo per raccogliere i file statici durante la build.
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=postgresql://build@localhost/build \
    python manage.py collectstatic --noinput

RUN useradd --system --uid 1000 --home /app app \
    && mkdir -p /data/media \
    && chown -R app /data /app/staticfiles
USER app

EXPOSE 8000
# Niente log di accesso: le URL di invito, conferma e disiscrizione contengono token personali.
CMD ["gunicorn", "benedettine.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60"]
