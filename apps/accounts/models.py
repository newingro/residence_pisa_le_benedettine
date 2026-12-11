import hashlib
import hmac
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone
from django_otp.models import Device
from wagtail.admin.panels import FieldPanel, HelpPanel
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting


class Role(models.TextChoices):
    ADMIN = "amministratore", "Amministratore (utenti, configurazioni e accessi)"
    MANAGER = "gestore", "Gestore (contenuti, tariffe e richieste)"


GROUP_NAMES = {
    Role.ADMIN: "Amministratori",
    Role.MANAGER: "Gestori",
}
NEWSLETTER_SENDER_GROUP = "Invio newsletter"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Invitation(models.Model):
    """Unico modo per creare un account del personale: niente registrazione libera."""

    email = models.EmailField("Email")
    first_name = models.CharField("Nome", max_length=150)
    last_name = models.CharField("Cognome", max_length=150)
    role = models.CharField("Ruolo", max_length=20, choices=Role.choices)
    can_send_newsletter = models.BooleanField("Permesso di invio newsletter", default=False)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", verbose_name="Creato da"
    )
    created_at = models.DateTimeField("Creato il", auto_now_add=True)
    expires_at = models.DateTimeField("Scade il")
    accepted_at = models.DateTimeField("Accettato il", null=True, blank=True)
    accepted_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    revoked_at = models.DateTimeField("Revocato il", null=True, blank=True)

    class Meta:
        verbose_name = "invito"
        verbose_name_plural = "inviti"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.first_name} {self.last_name} <{self.email}>"

    @property
    def state(self) -> str:
        if self.accepted_at:
            return "Accettato"
        if self.revoked_at:
            return "Revocato"
        if self.expires_at < timezone.now():
            return "Scaduto"
        return "In attesa"

    @property
    def is_usable(self) -> bool:
        return self.state == "In attesa"


@register_setting(icon="lock")
class SecuritySettings(BaseGenericSetting):
    require_2fa = models.BooleanField(
        "Rendi obbligatoria la verifica in due passaggi per tutto il personale",
        default=False,
        help_text="Quando è attiva, chi entra nel gestionale senza 2FA può solo configurarla o uscire.",
    )

    panels = [
        HelpPanel(
            content="<p><strong>2FA disponibile</strong>: ogni persona può attivarla dal proprio profilo. "
            "<strong>2FA obbligatoria</strong>: chi non l'ha attivata viene guidato alla configurazione al "
            "primo accesso. Concordare la data con il referente informatico prima di attivare l'obbligo.</p>",
            heading="Come funziona",
        ),
        FieldPanel("require_2fa"),
    ]

    class Meta:
        verbose_name = "Sicurezza degli accessi"


def _hash_recovery(code: str, salt: str) -> str:
    normalized = code.replace("-", "").replace(" ", "").upper()
    return hashlib.scrypt(normalized.encode(), salt=salt.encode(), n=2**12, r=8, p=1).hex()


def generate_recovery_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


class RecoveryCodeDevice(Device):
    """Codici di recupero monouso, conservati solo come hash."""

    class Meta:
        verbose_name = "codici di recupero"
        verbose_name_plural = "codici di recupero"

    def regenerate(self, count: int = 10) -> list[str]:
        self.codes.all().delete()
        plain = [generate_recovery_code() for _ in range(count)]
        for code in plain:
            salt = secrets.token_hex(8)
            RecoveryCode.objects.create(device=self, salt=salt, code_hash=_hash_recovery(code, salt))
        return plain

    def remaining(self) -> int:
        return self.codes.filter(used_at__isnull=True).count()

    def verify_token(self, token) -> bool:
        if not token:
            return False
        for code in self.codes.filter(used_at__isnull=True):
            if hmac.compare_digest(code.code_hash, _hash_recovery(str(token), code.salt)):
                # Uso singolo garantito a livello di database.
                updated = RecoveryCode.objects.filter(pk=code.pk, used_at__isnull=True).update(used_at=timezone.now())
                return updated == 1
        return False


class RecoveryCode(models.Model):
    device = models.ForeignKey(RecoveryCodeDevice, on_delete=models.CASCADE, related_name="codes")
    salt = models.CharField(max_length=32)
    code_hash = models.CharField(max_length=128)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "codice di recupero"
        verbose_name_plural = "codici di recupero"


class AccountSecurity(models.Model):
    """Permessi amministrativi legati alla sicurezza degli account (modello senza dati)."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("reset_2fa", "Può reimpostare la 2FA di un altro account"),
            ("manage_staff", "Può invitare personale e gestire gli accessi"),
        ]
