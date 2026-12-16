"""Modalità «anteprima bozze»: il personale verificato vede bozze e media non autorizzati.

Il visitatore anonimo vede sempre e solo i contenuti pubblicati.
"""

SESSION_KEY = "benedettine_anteprima_bozze"
SESSION_PRICE_LIST_KEY = "benedettine_anteprima_listino"
SESSION_DATE_KEY = "benedettine_anteprima_data"


def is_verified_staff(request) -> bool:
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    if not user.has_perm("wagtailadmin.access_admin"):
        return False
    # Il middleware 2FA imposta questo attributo: False se manca la verifica richiesta.
    return getattr(request, "two_factor_satisfied", False)


def preview_drafts_enabled(request) -> bool:
    return is_verified_staff(request) and bool(request.session.get(SESSION_KEY))
