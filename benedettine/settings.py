"""Impostazioni del progetto Residence Le Benedettine.

Un solo file guidato da variabili d'ambiente (vedi .env.example).
DJANGO_ENV=dev per l'anteprima locale, DJANGO_ENV=production sul server del gestore.
"""

from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured

from .env import env, env_bool, env_int, env_list, load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DJANGO_ENV = env("DJANGO_ENV", "dev")
IS_PRODUCTION = DJANGO_ENV == "production"
DEBUG = env_bool("DJANGO_DEBUG", not IS_PRODUCTION)

SECRET_KEY = env("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY è obbligatoria in produzione.")
    # Chiave usa e getta per l'anteprima locale: cambia a ogni avvio se non impostata.
    SECRET_KEY = "dev-only-" + "x" * 50

# Su Vercel (variabile VERCEL impostata dalla piattaforma) gli host della distribuzione
# si ricavano dalle variabili di sistema: dominio di produzione, ramo e singola distribuzione.
IS_VERCEL = bool(env("VERCEL", ""))
_vercel_hosts = [
    h for h in (env("VERCEL_PROJECT_PRODUCTION_URL", ""), env("VERCEL_BRANCH_URL", ""), env("VERCEL_URL", "")) if h
]
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "testserver"]) + _vercel_hosts
_default_base_url = f"https://{_vercel_hosts[0]}" if _vercel_hosts else "http://localhost:8000"
SITE_BASE_URL = env("SITE_BASE_URL", _default_base_url).rstrip("/")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [SITE_BASE_URL]) + [f"https://{h}" for h in _vercel_hosts]
SITE_ENVIRONMENT_LABEL = env("SITE_ENVIRONMENT_LABEL", "" if IS_PRODUCTION else "Anteprima locale")

INSTALLED_APPS = [
    "apps.core",
    "apps.media",
    "apps.rooms",
    "apps.rates",
    "apps.pages",
    "apps.stays",
    "apps.mailqueue",
    "apps.newsletter",
    "apps.accounts",
    "wagtail.contrib.redirects",
    "wagtail.contrib.settings",
    "wagtail.contrib.sitemaps",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "taggit",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "django.contrib.sitemaps",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "apps.accounts.middleware.TwoFactorMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SiteRequestMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
]

ROOT_URLCONF = "benedettine.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
            ],
        },
    },
]

WSGI_APPLICATION = "benedettine.wsgi.application"


def _database_from_url(url: str) -> dict:
    parsed = urlparse(url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ImproperlyConfigured("DATABASE_URL deve essere un URL PostgreSQL.")
    # Parametri dell'URL (es. sslmode=require dei servizi gestiti come Neon) passati al driver.
    options = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parsed.path.lstrip("/"),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "localhost",
        "PORT": str(parsed.port or 5432),
        "OPTIONS": options,
        "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
        "CONN_HEALTH_CHECKS": True,
        "ATOMIC_REQUESTS": False,
    }


# Con Neon (integrazione Vercel) si usa la connessione diretta, senza pooler a transazioni:
# lock di riga (SELECT … FOR UPDATE SKIP LOCKED) e migrazioni funzionano senza eccezioni.
DATABASE_URL = env("DATABASE_URL_UNPOOLED", "") or env("DATABASE_URL", "")
if not DATABASE_URL:
    raise ImproperlyConfigured("Impostare DATABASE_URL (vedi .env.example).")
DATABASES = {"default": _database_from_url(DATABASE_URL)}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.ScryptPasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

LANGUAGE_CODE = "it"
LANGUAGES = [("it", "Italiano")]
TIME_ZONE = "Europe/Rome"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = Path(env("STATIC_ROOT", str(BASE_DIR / "staticfiles")))

# Tutti i file caricati (immagini, documenti, varianti) stanno fuori dalla radice pubblica:
# vengono serviti solo dalla vista con controllo di autorizzazione (apps.media.views).
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "var" / "media")))
MEDIA_URL = "/media/"
MEDIA_ACCEL_REDIRECT_PREFIX = env("MEDIA_ACCEL_REDIRECT_PREFIX", "")

# MEDIA_STORAGE=vercel-blob: file su Vercel Blob privato (anteprima su Vercel); altrimenti disco locale.
MEDIA_STORAGE = env("MEDIA_STORAGE", "vercel-blob" if IS_VERCEL else "filesystem")
# Su Vercel i file statici sono serviti da WhiteNoise leggendo direttamente le cartelle sorgente:
# non serve collectstatic né il manifesto, che il pacchetto della funzione potrebbe non includere.
STATIC_FROM_FINDERS = env_bool("STATIC_FROM_FINDERS", IS_VERCEL)
WHITENOISE_USE_FINDERS = STATIC_FROM_FINDERS
WHITENOISE_MAX_AGE = 3600 if STATIC_FROM_FINDERS else 60

STORAGES = {
    "default": {
        "BACKEND": (
            "apps.media.storage.VercelBlobStorage"
            if MEDIA_STORAGE == "vercel-blob"
            else "apps.media.storage.GatedMediaStorage"
        )
    },
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
            if IS_PRODUCTION and not STATIC_FROM_FINDERS
            else "django.contrib.staticfiles.storage.StaticFilesStorage"
        )
    },
}

# Sessioni e cookie
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE", 8 * 60 * 60)
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_NAME = "benedettine_sid"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "SAMEORIGIN"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

if IS_PRODUCTION:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_REDIRECT_EXEMPT = [r"^healthz/$", r"^cron/"]

# Cache: in memoria per processo. Le pagine non vengono messe in cache lato server;
# i prezzi sono letti una volta per richiesta (vedi apps.rates.services).
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Posta: due mailer distinti. «default» per la posta transazionale (richieste, inviti,
# sicurezza); «newsletter» per le campagne, su un flusso outbound dedicato.
def _smtp_mailer(prefix: str, fallback: dict | None = None) -> dict:
    fallback = fallback or {}
    backend = env(f"{prefix}BACKEND", "apps.mailqueue.backends.CaptureBackend" if IS_VERCEL else "django.core.mail.backends.smtp.EmailBackend")
    if not backend.endswith("smtp.EmailBackend"):
        # Backend senza connessione (es. raccolta nel gestionale per l'anteprima): nessuna opzione SMTP.
        return {"BACKEND": backend}
    options = {
        "host": env(f"{prefix}HOST", fallback.get("host", "127.0.0.1")),
        "port": env_int(f"{prefix}PORT", fallback.get("port", 1025)),
        "username": env(f"{prefix}HOST_USER", "") or None,
        "password": env(f"{prefix}HOST_PASSWORD", "") or None,
        "use_tls": env_bool(f"{prefix}USE_TLS", False),
        "use_ssl": env_bool(f"{prefix}USE_SSL", False),
        "timeout": 20,
    }
    return {"BACKEND": backend, "OPTIONS": options}


_transactional = _smtp_mailer("EMAIL_")
MAILERS = {
    "default": _transactional,
    "newsletter": _smtp_mailer("NEWSLETTER_EMAIL_", _transactional.get("OPTIONS")),
}
# Senza worker permanente (Vercel) la coda viene elaborata subito dopo ogni operazione che la riempie,
# oltre che dal cron giornaliero e dal pulsante «Elabora la coda» del gestionale.
QUEUE_PROCESS_INLINE = env_bool("QUEUE_PROCESS_INLINE", IS_VERCEL)
# Segreto inviato da Vercel Cron nell'intestazione Authorization.
CRON_SECRET = env("CRON_SECRET", "")
# Codice monouso per creare il primo amministratore quando non esiste ancora nessun account.
BOOTSTRAP_CODE = env("BOOTSTRAP_CODE", "")
DEFAULT_FROM_EMAIL = env("EMAIL_FROM_TRANSACTIONAL", "Residence Le Benedettine <lebenedettine@siglobal.it>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Vuoto = mittente newsletter non ancora approvato: le campagne reali restano bloccate.
NEWSLETTER_FROM = env(
    "NEWSLETTER_FROM", "" if IS_PRODUCTION and not IS_VERCEL else "Residence Le Benedettine <newsletter@anteprima.invalid>"
)
EMAIL_WEBHOOK_SECRET = env("EMAIL_WEBHOOK_SECRET", "" if IS_PRODUCTION else "anteprima-webhook")

# Wagtail
WAGTAIL_SITE_NAME = "Residence Le Benedettine · Gestionale"
WAGTAILADMIN_BASE_URL = SITE_BASE_URL
WAGTAILIMAGES_IMAGE_MODEL = "media.Photo"
WAGTAILDOCS_DOCUMENT_MODEL = "media.Attachment"
WAGTAILIMAGES_IMAGE_FORM_BASE = "apps.media.forms.PhotoForm"
WAGTAILDOCS_DOCUMENT_FORM_BASE = "apps.media.forms.AttachmentForm"
WAGTAILIMAGES_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "avif"]
WAGTAILIMAGES_MAX_UPLOAD_SIZE = 25 * 1024 * 1024
WAGTAILIMAGES_MAX_IMAGE_PIXELS = 80_000_000
WAGTAILDOCS_EXTENSIONS = ["pdf", "docx", "odt", "doc"]
WAGTAILDOCS_SERVE_METHOD = "serve_view"
WAGTAIL_ENABLE_UPDATE_CHECK = False
WAGTAIL_ENABLE_WHATS_NEW_BANNER = False
WAGTAIL_GRAVATAR_PROVIDER_URL = None  # nessuna chiamata a servizi esterni per gli avatar
WAGTAILADMIN_PERMITTED_LANGUAGES = [("it", "Italiano")]
WAGTAIL_I18N_ENABLED = False
WAGTAIL_ALLOW_UNICODE_SLUGS = False
WAGTAIL_MODERATION_ENABLED = False
WAGTAIL_WORKFLOW_ENABLED = False
WAGTAILSEARCH_BACKENDS = {"default": {"BACKEND": "wagtail.search.backends.database"}}
WAGTAIL_DATE_FORMAT = "%d/%m/%Y"
WAGTAIL_DATETIME_FORMAT = "%d/%m/%Y %H:%M"
WAGTAIL_TIME_FORMAT = "%H:%M"
WAGTAILADMIN_LOGIN_URL = "/gestionale/login/"
LOGIN_URL = WAGTAILADMIN_LOGIN_URL
WAGTAIL_PASSWORD_RESET_ENABLED = True
WAGTAILADMIN_UNSAFE_PAGE_DELETION_LIMIT = 5
WAGTAILADMIN_COMMENTS_ENABLED = True

# 2FA (django-otp)
OTP_TOTP_ISSUER = "Residence Le Benedettine"
OTP_TOTP_THROTTLE_FACTOR = 1

# Limiti di frequenza
LOGIN_RATE_LIMIT = (5, 15 * 60)  # 5 tentativi falliti ogni 15 minuti per utente e indirizzo
OTP_RATE_LIMIT = (6, 15 * 60)
PUBLIC_FORM_RATE_LIMIT = (env_int("PUBLIC_FORM_RATE_LIMIT_PER_HOUR", 8), 60 * 60)  # invii per indirizzo IP in un'ora

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "apps.core.logging.RedactSecretsFilter"}},
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain", "filters": ["redact"]},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "benedettine": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django_tasks": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "wagtail": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}
