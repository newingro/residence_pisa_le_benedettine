"""Quando la 2FA è richiesta e non ancora verificata, nel gestionale si può solo
configurarla, verificarla, usare un codice di recupero o uscire. Vale anche per le
chiamate dirette al backend (POST, JSON, anteprime, esportazioni, media privati).
"""

from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import urlencode

from .twofactor import has_2fa, is_2fa_required

PROTECTED_PREFIXES = ("/gestionale/", "/django-admin/")
ALWAYS_ALLOWED = (
    "/gestionale/login/",
    "/gestionale/logout/",
    "/gestionale/2fa/verifica/",
    "/gestionale/2fa/configura/",
    "/gestionale/2fa/recupero/",
    "/gestionale/invito/",
    "/gestionale/primo-accesso/",
    "/gestionale/password_reset/",
    "/gestionale/jsi18n/",
)


class TwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        request.two_factor_required = False
        request.two_factor_satisfied = False
        if user is not None and user.is_authenticated:
            required = is_2fa_required(user)
            verified = bool(getattr(user, "is_verified", lambda: False)())
            request.two_factor_required = required
            request.two_factor_satisfied = (not required) or verified
            path = request.path
            if required and not verified and path.startswith(PROTECTED_PREFIXES) and not path.startswith(ALWAYS_ALLOWED):
                return self._block(request, user)
        return self.get_response(request)

    def _block(self, request, user):
        wants_json = (
            request.method not in ("GET", "HEAD")
            or "application/json" in request.headers.get("Accept", "")
            or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        )
        if wants_json:
            return JsonResponse(
                {"errore": "Verifica in due passaggi richiesta prima di continuare.", "codice": "2fa_richiesta"},
                status=403,
            )
        target = reverse("twofactor_verify") if has_2fa(user) else reverse("twofactor_setup")
        return redirect(f"{target}?{urlencode({'next': request.get_full_path()})}")
