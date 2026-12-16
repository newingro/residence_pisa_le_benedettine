"""Stato della verifica in due passaggi (TOTP + codici di recupero)."""

from django_otp.plugins.otp_totp.models import TOTPDevice

from .models import RecoveryCodeDevice, SecuritySettings


def confirmed_totp(user):
    return TOTPDevice.objects.filter(user=user, confirmed=True).first()


def recovery_device(user):
    return RecoveryCodeDevice.objects.filter(user=user, confirmed=True).first()


def has_2fa(user) -> bool:
    return bool(user and user.is_authenticated and TOTPDevice.objects.filter(user=user, confirmed=True).exists())


def enforcement_active() -> bool:
    return SecuritySettings.load().require_2fa


def is_2fa_required(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    if has_2fa(user):
        return True
    return enforcement_active() and user.has_perm("wagtailadmin.access_admin")


def account_status_label(user) -> str:
    return "2FA attiva su questo account" if has_2fa(user) else "2FA non attiva su questo account"


def global_status_label() -> str:
    return "2FA obbligatoria per il personale" if enforcement_active() else "2FA disponibile (non obbligatoria)"


def remove_all_devices(user) -> None:
    TOTPDevice.objects.filter(user=user).delete()
    RecoveryCodeDevice.objects.filter(user=user).delete()
