import uuid

from django.conf import settings
from django.db import models


class DeliveryStatus(models.TextChoices):
    QUEUED = "in_coda", "In coda"
    SENDING = "in_invio", "In invio"
    RETRY = "da_ritentare", "Errore temporaneo · nuovo tentativo programmato"
    ACCEPTED = "accettato", "Accettato dal server di posta"
    DELIVERED = "consegnato", "Consegnato (esito del provider)"
    FAILED = "fallito", "Non inviato · intervento richiesto"
    UNCERTAIN = "incerto", "Esito incerto · verificare prima di reinviare"
    BOUNCED = "rimbalzato", "Rimbalzo permanente"
    COMPLAINED = "reclamo", "Segnalato come indesiderato"
    EXCLUDED = "escluso", "Escluso al momento dell'invio"
    CANCELLED = "annullato", "Annullato"


PENDING_STATUSES = {DeliveryStatus.QUEUED, DeliveryStatus.RETRY}
PROBLEM_STATUSES = {DeliveryStatus.FAILED, DeliveryStatus.UNCERTAIN, DeliveryStatus.BOUNCED, DeliveryStatus.RETRY}

RETRY_DELAYS = [60, 5 * 60, 15 * 60, 60 * 60, 3 * 60 * 60, 6 * 60 * 60]


def new_message_id() -> str:
    domain = settings.SITE_BASE_URL.split("//")[-1].split("/")[0].split(":")[0] or "localhost"
    return f"<{uuid.uuid4().hex}@{domain}>"


class OutboundEmail(models.Model):
    """Email transazionale accodata nella stessa transazione del dato che la origina."""

    class Kind(models.TextChoices):
        STAY_NOTIFICATION = "notifica_richiesta", "Notifica richiesta alla casella operativa"
        STAY_RECEIPT = "ricevuta_richiesta", "Ricevuta al richiedente"
        INVITATION = "invito", "Invito al gestionale"
        SECURITY = "sicurezza", "Avviso di sicurezza"
        NEWSLETTER_CONFIRM = "conferma_newsletter", "Conferma iscrizione newsletter"
        NEWSLETTER_TEST = "prova_newsletter", "Prova newsletter"
        OTHER = "altro", "Altro"

    class Stream(models.TextChoices):
        TRANSACTIONAL = "transazionale", "Transazionale"
        NEWSLETTER = "newsletter", "Newsletter"

    kind = models.CharField("Tipo", max_length=30, choices=Kind.choices)
    stream = models.CharField("Flusso", max_length=20, choices=Stream.choices, default=Stream.TRANSACTIONAL)
    to = models.EmailField("Destinatario")
    reply_to = models.EmailField("Rispondi a", blank=True)
    from_email = models.CharField("Mittente", max_length=255, blank=True)
    subject = models.CharField("Oggetto", max_length=255)
    body_text = models.TextField("Testo")
    body_html = models.TextField("HTML", blank=True)
    extra_headers = models.JSONField(default=dict, blank=True)

    status = models.CharField(
        "Stato", max_length=20, choices=DeliveryStatus.choices, default=DeliveryStatus.QUEUED, db_index=True
    )
    attempts = models.PositiveSmallIntegerField("Tentativi", default=0)
    max_attempts = models.PositiveSmallIntegerField(default=len(RETRY_DELAYS) + 1)
    next_attempt_at = models.DateTimeField(null=True, blank=True, db_index=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField("Ultimo errore", max_length=500, blank=True)
    message_id = models.CharField(max_length=255, unique=True, default=new_message_id, editable=False)
    provider_detail = models.CharField("Esito del provider", max_length=500, blank=True)
    resend_if_uncertain = models.BooleanField(
        default=False, help_text="Se l'invio si interrompe a metà, ripetere automaticamente (solo caselle interne)."
    )
    idempotency_key = models.CharField(max_length=120, unique=True, null=True, blank=True)

    stay_request = models.ForeignKey(
        "stays.StayRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="emails"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField("Accettata il", null=True, blank=True)
    delivered_at = models.DateTimeField("Consegnata il", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "email in uscita"
        verbose_name_plural = "email in uscita"
        ordering = ["-created_at"]
        permissions = [("retry_outboundemail", "Può ritentare l'invio di un'email")]

    def __str__(self):
        return f"{self.get_kind_display()} → {self.to}"

    @property
    def is_problem(self) -> bool:
        return self.status in PROBLEM_STATUSES


class CapturedEmail(models.Model):
    """Email trattenuta dall'anteprima (nessun invio reale): consultabile nel gestionale."""

    mailer = models.CharField("Flusso", max_length=40)
    to = models.CharField("Destinatari", max_length=500)
    from_email = models.CharField("Mittente", max_length=255)
    subject = models.CharField("Oggetto", max_length=255)
    body_text = models.TextField("Testo")
    body_html = models.TextField("HTML", blank=True)
    headers = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField("Ricevuta il", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "email dell'anteprima"
        verbose_name_plural = "posta dell'anteprima"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} → {self.to}"
