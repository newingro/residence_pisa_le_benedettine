import contextvars
import datetime

from django.conf import settings
from django.utils import timezone

from .preview import SESSION_DATE_KEY, SESSION_PRICE_LIST_KEY, preview_drafts_enabled

ADMIN_PREFIXES = ("/gestionale/", "/django-admin/")

# Utente della richiesta in corso, per registrare chi modifica le impostazioni di sicurezza.
current_user = contextvars.ContextVar("benedettine_current_user", default=None)

PUBLIC_CSP = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' data:",
        "style-src 'self'",
        "script-src 'self'",
        "font-src 'self'",
        "connect-src 'self'",
        "form-action 'self'",
        "frame-ancestors 'self'",
        "base-uri 'self'",
        "object-src 'none'",
    ]
)


class SiteRequestMiddleware:
    """Fissa per tutta la richiesta la data di riferimento (Europe/Rome) e la modalità anteprima."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        token = current_user.set(user if user is not None and user.is_authenticated else None)
        try:
            return self._handle(request)
        finally:
            current_user.reset(token)

    def _handle(self, request):
        request.today = timezone.localdate()
        request.preview_drafts = preview_drafts_enabled(request)
        request.preview_price_list_id = None
        if request.preview_drafts:
            request.preview_price_list_id = request.session.get(SESSION_PRICE_LIST_KEY)
            preview_date = request.session.get(SESSION_DATE_KEY)
            if preview_date:
                try:
                    request.today = datetime.date.fromisoformat(preview_date)
                except ValueError:
                    pass
        response = self.get_response(request)
        if request.preview_drafts:
            response["Cache-Control"] = "private, no-store"
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response


class SecurityHeadersMiddleware:
    """CSP rigorosa sul sito pubblico; intestazioni di cache coerenti per l'HTML."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        is_admin = path.startswith(ADMIN_PREFIXES)
        if not is_admin:
            response.setdefault("Content-Security-Policy", PUBLIC_CSP)
        response.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        )
        content_type = response.get("Content-Type", "")
        if content_type.startswith("text/html") and "Cache-Control" not in response:
            # Nessuna copia intermedia può mostrare prezzi o orari di una versione diversa:
            # proxy e browser devono riconvalidare a ogni visita.
            response["Cache-Control"] = "no-cache" if not request.user.is_authenticated else "private, no-cache"
        if is_admin or settings.SITE_ENVIRONMENT_LABEL:
            response.setdefault("X-Robots-Tag", "noindex, nofollow")
        return response
