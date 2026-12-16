import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from modelcluster.fields import ParentalManyToManyField
from modelcluster.models import ClusterableModel
from wagtail import blocks
from wagtail.admin.panels import FieldPanel, HelpPanel, MultiFieldPanel
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageChooserBlock
from wagtail.models import LockableMixin, PreviewableMixin, RevisionMixin
from wagtail.search import index

from apps.mailqueue.models import DeliveryStatus, new_message_id


def new_token_key() -> str:
    return secrets.token_hex(16)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


class Subscriber(models.Model):
    class Status(models.TextChoices):
        PENDING = "in_attesa", "In attesa di conferma"
        ACTIVE = "attivo", "Iscritto (confermato)"
        UNSUBSCRIBED = "disiscritto", "Disiscritto"
        BOUNCED = "rimbalzo", "Rimbalzo permanente"
        COMPLAINED = "reclamo", "Reclamo"

    email = models.EmailField("Email", unique=True)
    status = models.CharField("Stato", max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    source = models.CharField("Fonte dell'iscrizione", max_length=120)
    privacy_version = models.CharField("Versione dell'informativa", max_length=120)
    requested_at = models.DateTimeField("Richiesta il", auto_now_add=True)
    confirmed_at = models.DateTimeField("Confermata il", null=True, blank=True)
    unsubscribed_at = models.DateTimeField("Disiscritto il", null=True, blank=True)
    confirm_nonce = models.CharField(max_length=32, blank=True, editable=False)
    token_key = models.CharField(max_length=32, default=new_token_key, editable=False)

    class Meta:
        verbose_name = "iscritto"
        verbose_name_plural = "iscritti"
        ordering = ["-requested_at"]

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = normalize_email(self.email)
        super().save(*args, **kwargs)


class SubscriberEvent(models.Model):
    subscriber = models.ForeignKey(Subscriber, on_delete=models.CASCADE, related_name="events")
    event = models.CharField("Evento", max_length=40)
    source = models.CharField("Fonte", max_length=120, blank=True)
    privacy_version = models.CharField(max_length=120, blank=True)
    detail = models.CharField(max_length=255, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at"]
        verbose_name = "evento dell'iscritto"
        verbose_name_plural = "eventi degli iscritti"


class Suppression(models.Model):
    """Indirizzi che non devono ricevere campagne: non si reinseriscono per errore."""

    class Reason(models.TextChoices):
        UNSUBSCRIBED = "disiscrizione", "Disiscrizione"
        BOUNCE = "rimbalzo", "Rimbalzo permanente"
        COMPLAINT = "reclamo", "Reclamo"
        MANUAL = "manuale", "Inserita dal personale"

    email = models.EmailField("Email", unique=True)
    reason = models.CharField("Motivo", max_length=20, choices=Reason.choices)
    note = models.CharField("Nota", max_length=255, blank=True)
    created_at = models.DateTimeField("Dal", auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "soppressione"
        verbose_name_plural = "soppressioni"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.email} ({self.get_reason_display()})"

    def save(self, *args, **kwargs):
        self.email = normalize_email(self.email)
        super().save(*args, **kwargs)


class ButtonEmailBlock(blocks.StructBlock):
    label = blocks.CharBlock(label="Testo del pulsante", max_length=60)
    url = blocks.URLBlock(label="Indirizzo")

    class Meta:
        icon = "link"
        label = "Pulsante"


class ImageEmailBlock(blocks.StructBlock):
    image = ImageChooserBlock(label="Immagine", help_text="Solo immagini autorizzate per il sito pubblico.")
    caption = blocks.CharBlock(label="Didascalia", required=False, max_length=200)

    class Meta:
        icon = "image"
        label = "Immagine"


CAMPAIGN_BLOCKS = [
    ("heading", blocks.CharBlock(label="Titolo", max_length=120, icon="title")),
    ("paragraph", blocks.RichTextBlock(label="Testo", features=["bold", "italic", "link", "ol", "ul"])),
    ("image", ImageEmailBlock()),
    ("button", ButtonEmailBlock()),
]


class Campaign(PreviewableMixin, LockableMixin, RevisionMixin, index.Indexed, ClusterableModel):
    class Status(models.TextChoices):
        DRAFT = "bozza", "Bozza"
        SCHEDULED = "programmata", "Programmata"
        SENDING = "in_invio", "In invio"
        DONE = "completata", "Completata"
        CANCELLED = "annullata", "Annullata"

    class Audience(models.TextChoices):
        ALL = "tutti", "Tutti gli iscritti confermati"
        SELECTED = "selezione", "Solo gli iscritti selezionati"

    title = models.CharField("Nome interno", max_length=150)
    subject = models.CharField("Oggetto", max_length=150)
    preheader = models.CharField("Preheader", max_length=150, blank=True, help_text="Anteprima mostrata dai programmi di posta.")
    body = StreamField(CAMPAIGN_BLOCKS, verbose_name="Contenuto", blank=True)
    audience = models.CharField("Destinatari", max_length=20, choices=Audience.choices, default=Audience.ALL)
    selected_subscribers = ParentalManyToManyField(
        Subscriber, blank=True, verbose_name="Iscritti selezionati", limit_choices_to={"status": Subscriber.Status.ACTIVE}
    )

    status = models.CharField("Stato", max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True, editable=False)
    scheduled_at = models.DateTimeField("Invio programmato per", null=True, blank=True, editable=False)
    started_at = models.DateTimeField("Invio iniziato il", null=True, blank=True, editable=False)
    completed_at = models.DateTimeField("Completata il", null=True, blank=True, editable=False)
    scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", editable=False
    )
    confirmed_recipient_count = models.PositiveIntegerField(default=0, editable=False)
    rendered_html = models.TextField(blank=True, editable=False)
    rendered_text = models.TextField(blank=True, editable=False)
    rendered_subject = models.CharField(max_length=150, blank=True, editable=False)

    panels = [
        MultiFieldPanel([FieldPanel("title"), FieldPanel("subject"), FieldPanel("preheader")], heading="Messaggio"),
        FieldPanel("body"),
        MultiFieldPanel([FieldPanel("audience"), FieldPanel("selected_subscribers")], heading="Destinatari"),
        HelpPanel(
            content="<p>Ogni email contiene automaticamente il collegamento personale per disiscriversi. "
            "Prova, programmazione e invio si avviano dal pulsante «Invio» nell'elenco delle campagne "
            "e richiedono il permesso «Invio newsletter».</p>",
            heading="Invio",
        ),
    ]

    search_fields = [index.SearchField("title"), index.SearchField("subject"), index.AutocompleteField("title")]
    preview_modes = [("", "Email (HTML)"), ("testo", "Versione testuale")]

    class Meta:
        verbose_name = "campagna"
        verbose_name_plural = "campagne"
        ordering = ["-pk"]
        permissions = [("send_campaign", "Può inviare prove e programmare o inviare campagne")]

    def __str__(self):
        return self.title

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT

    def clean(self):
        super().clean()
        if self.pk:
            current = Campaign.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if current and current != self.Status.DRAFT:
                raise ValidationError("La campagna è già programmata o inviata: annulla la programmazione per modificarla.")

    def serve_preview(self, request, mode_name):
        from django.http import HttpResponse

        from .rendering import render_campaign

        rendered = render_campaign(self, unsubscribe_url="#disiscrizione-anteprima", request=request)
        if mode_name == "testo":
            return HttpResponse(rendered.text, content_type="text/plain; charset=utf-8")
        return HttpResponse(rendered.html)


class CampaignRecipient(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="recipients")
    subscriber = models.ForeignKey(Subscriber, null=True, on_delete=models.SET_NULL, related_name="deliveries")
    email = models.EmailField()
    status = models.CharField(max_length=20, choices=DeliveryStatus.choices, default=DeliveryStatus.QUEUED, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    message_id = models.CharField(max_length=255, unique=True, default=new_message_id)
    last_error = models.CharField(max_length=500, blank=True)
    provider_detail = models.CharField(max_length=500, blank=True)
    excluded_reason = models.CharField(max_length=120, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "destinatario"
        verbose_name_plural = "destinatari"
        constraints = [models.UniqueConstraint(fields=["campaign", "email"], name="unique_recipient_per_campaign")]
        ordering = ["pk"]

    def __str__(self):
        return f"{self.email} · {self.get_status_display()}"


@register_setting(icon="mail")
class NewsletterSettings(BaseGenericSetting):
    privacy_version = models.CharField(
        "Versione dell'informativa newsletter", max_length=120, default="Informativa newsletter v1 (bozza da approvare)"
    )
    privacy_page = models.ForeignKey(
        "wagtailcore.Page", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="Pagina dell'informativa",
    )
    test_recipients = models.TextField(
        "Indirizzi autorizzati per le prove",
        blank=True,
        help_text="Uno per riga. Le email di prova partono solo verso questi indirizzi.",
    )

    panels = [FieldPanel("privacy_version"), FieldPanel("privacy_page"), FieldPanel("test_recipients")]

    class Meta:
        verbose_name = "Newsletter"

    @property
    def test_recipient_list(self) -> list[str]:
        return [normalize_email(line) for line in self.test_recipients.splitlines() if line.strip()]
