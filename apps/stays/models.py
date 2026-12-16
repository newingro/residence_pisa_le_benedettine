from django.conf import settings
from django.db import models
from wagtail.search import index

from apps.core.formatting import format_cents


class StayRequest(index.Indexed, models.Model):
    class Kind(models.TextChoices):
        INDIVIDUAL = "individuale", "Richiesta individuale"
        DEPARTMENT = "dipartimento", "Richiesta di un dipartimento"

    class Status(models.TextChoices):
        NEW = "nuova", "Nuova"
        IN_PROGRESS = "in_lavorazione", "In lavorazione"
        ANSWERED = "risposta_inviata", "Risposta inviata"
        CLOSED = "chiusa", "Chiusa"

    class Category(models.TextChoices):
        STUDENT = "studente", "Studente o studentessa dell'Università di Pisa"
        TEACHER = "docente", "Docente dell'Università di Pisa"
        RESEARCHER = "ricercatore", "Ricercatore o ricercatrice dell'Università di Pisa"

    reference = models.CharField("Riferimento", max_length=30, unique=True, null=True, editable=False)
    submission_token = models.UUIDField(unique=True, editable=False)
    kind = models.CharField("Tipo", max_length=20, choices=Kind.choices, db_index=True)
    status = models.CharField("Stato", max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)

    # Individuale
    full_name = models.CharField("Nome e cognome", max_length=150, blank=True)
    email = models.EmailField("Email")
    category = models.CharField("Categoria", max_length=20, choices=Category.choices, blank=True)
    affiliation = models.CharField("Afferenza", max_length=200, blank=True)

    # Dipartimento
    department = models.CharField("Dipartimento o struttura", max_length=200, blank=True)
    contact_name = models.CharField("Referente", max_length=150, blank=True)
    guests = models.PositiveSmallIntegerField("Ospiti", default=1)
    rooms = models.PositiveSmallIntegerField("Camere", default=1)

    arrival = models.DateField("Arrivo")
    departure = models.DateField("Partenza")
    preferred_room = models.ForeignKey(
        "rooms.RoomType", null=True, blank=True, on_delete=models.SET_NULL, verbose_name="Camera preferita"
    )
    preferences = models.CharField("Preferenze sulle camere", max_length=300, blank=True)
    notes = models.TextField("Note del richiedente", blank=True, max_length=1500)
    privacy_version = models.CharField("Informativa presa visione", max_length=60)

    # Prezzi al momento della richiesta: restano invariati anche se il listino cambia.
    price_snapshot = models.JSONField("Tariffe indicative al momento della richiesta", default=dict, blank=True)
    spans_price_lists = models.BooleanField(
        "Soggiorno a cavallo di due listini", default=False,
        help_text="Il preventivo va predisposto dal gestore finché la regola non è concordata.",
    )

    # Preventivo emesso (importi congelati)
    quote_amount_cents = models.PositiveIntegerField("Importo del preventivo (centesimi)", null=True, blank=True)
    quote_price_list = models.ForeignKey(
        "rates.PriceList", null=True, blank=True, on_delete=models.PROTECT, verbose_name="Listino del preventivo",
        related_name="+",
    )
    quote_sent_at = models.DateTimeField("Preventivo inviato il", null=True, blank=True)

    created_at = models.DateTimeField("Ricevuta il", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="In carico a",
    )

    search_fields = [
        index.SearchField("reference"),
        index.SearchField("full_name"),
        index.SearchField("email"),
        index.SearchField("department"),
        index.SearchField("contact_name"),
        index.SearchField("affiliation"),
        index.AutocompleteField("reference"),
        index.AutocompleteField("full_name"),
        index.AutocompleteField("department"),
        index.FilterField("status"),
        index.FilterField("kind"),
    ]

    class Meta:
        verbose_name = "richiesta di soggiorno"
        verbose_name_plural = "richieste di soggiorno"
        ordering = ["-created_at"]
        permissions = [("export_stayrequest", "Può esportare le richieste")]
        constraints = [
            models.CheckConstraint(condition=models.Q(departure__gt=models.F("arrival")), name="stay_dates_order"),
        ]

    def __str__(self):
        return f"{self.reference} · {self.requester_name}"

    @property
    def requester_name(self) -> str:
        return self.contact_name if self.kind == self.Kind.DEPARTMENT else self.full_name

    @property
    def nights(self) -> int:
        return (self.departure - self.arrival).days

    @property
    def quote_display(self) -> str:
        return format_cents(self.quote_amount_cents) if self.quote_amount_cents is not None else ""

    @property
    def notification(self):
        from apps.mailqueue.models import OutboundEmail

        return self.emails.filter(kind=OutboundEmail.Kind.STAY_NOTIFICATION).order_by("-created_at").first()


class StayRequestNote(models.Model):
    request = models.ForeignKey(StayRequest, on_delete=models.CASCADE, related_name="internal_notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField("Nota interna")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "nota interna"
        verbose_name_plural = "note interne"
        ordering = ["created_at"]
