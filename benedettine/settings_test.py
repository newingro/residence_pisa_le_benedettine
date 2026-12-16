"""Impostazioni per i test automatici: posta in memoria, media temporanei, hash veloci."""

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR

# Cartella stabile: la base dati di test viene riusata tra le esecuzioni (--reuse-db).
MEDIA_ROOT = BASE_DIR / "var" / "test-media"
MAILERS = {
    "default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"},
    "newsletter": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"},
}
NEWSLETTER_FROM = "Residence Le Benedettine <newsletter@anteprima.invalid>"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_WEBHOOK_SECRET = "segreto-di-test"
SITE_ENVIRONMENT_LABEL = "Test"
