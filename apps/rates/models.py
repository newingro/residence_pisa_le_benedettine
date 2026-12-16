import datetime

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.backends.postgresql.psycopg_any import DateRange
from django.db.models import Q

from apps.core.formatting import format_basis_points, format_cents


class Duration(models.TextChoices):
    NIGHT = "notte", "Notte"
    WEEK = "settimana", "Settimana"
    MONTH = "mese", "Mese"


DURATION_ORDER = [Duration.NIGHT, Duration.WEEK, Duration.MONTH]


def apply_discount(base_cents: int, discount_bp: int) -> int:
    """Prezzo pubblico dal prezzo base: sempre ricalcolato dalla base, mai dal netto.

    Aritmetica intera in centesimi, arrotondamento al centesimo «half up».
    42,00 € con ribasso 2,00 % -> 41,16 €.
    """
    if base_cents < 0 or not 0 <= discount_bp <= 10000:
        raise ValueError("Valori non validi")
    return (base_cents * (10000 - discount_bp) + 5000) // 10000


class PriceListQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=PriceList.Status.PUBLISHED)

    def in_force_on(self, day: datetime.date):
        return self.published().filter(valid_from__lte=day).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=day))


class PriceList(models.Model):
    class Status(models.TextChoices):
        DRAFT = "bozza", "Bozza"
        PUBLISHED = "pubblicato", "Pubblicato"
        WITHDRAWN = "ritirato", "Ritirato"

    name = models.CharField("Nome del listino", max_length=120)
    status = models.CharField("Stato", max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    valid_from = models.DateField("In vigore dal", help_text="Data nel fuso Europe/Rome; vale dalle 00:00.")
    valid_to = models.DateField("Fino al (compreso)", null=True, blank=True, help_text="Facoltativo.")
    discount_bp = models.PositiveIntegerField(
        "Ribasso (centesimi di punto)",
        default=200,
        validators=[MaxValueValidator(10000)],
        help_text="200 = 2,00 %. Si applica a tutte le tipologie e durate.",
    )
    discount_label = models.CharField("Motivo del ribasso", max_length=120, default="Ribasso di gara")
    source_note = models.TextField("Base documentale e note interne", blank=True)
    public_note = models.CharField(
        "Nota pubblica sotto le tariffe",
        max_length=255,
        blank=True,
        help_text="Es. indicazioni su IVA e imposta di soggiorno, solo quando approvate.",
    )
    duplicated_from = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="copies", verbose_name="Copia di"
    )
    created_at = models.DateTimeField("Creato il", auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField("Modificato il", auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    published_at = models.DateTimeField("Pubblicato il", null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Pubblicato da",
    )
    version = models.PositiveIntegerField(default=1, editable=False)

    objects = PriceListQuerySet.as_manager()

    class Meta:
        verbose_name = "listino"
        verbose_name_plural = "listini"
        ordering = ["-valid_from", "-pk"]
        permissions = [("publish_pricelist", "Può pubblicare o programmare un listino")]
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=models.F("valid_from")),
                name="pricelist_valid_range",
            )
        ]

    def __str__(self):
        return self.name

    @property
    def discount_display(self) -> str:
        return format_basis_points(self.discount_bp)

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT

    def period(self) -> DateRange:
        upper = self.valid_to + datetime.timedelta(days=1) if self.valid_to else None
        return DateRange(self.valid_from, upper, "[)")

    def period_display(self) -> str:
        start = self.valid_from.strftime("%d/%m/%Y")
        if self.valid_to:
            return f"dal {start} al {self.valid_to:%d/%m/%Y}"
        return f"dal {start}, senza scadenza"

    def state_on(self, day: datetime.date) -> str:
        if self.status != self.Status.PUBLISHED:
            return self.get_status_display()
        if self.valid_from > day:
            return "Programmato"
        if self.valid_to and self.valid_to < day:
            return "Concluso (storico)"
        return "In vigore"


class PriceListItem(models.Model):
    price_list = models.ForeignKey(PriceList, on_delete=models.CASCADE, related_name="items")
    room_type = models.ForeignKey("rooms.RoomType", on_delete=models.PROTECT, related_name="price_items")
    duration = models.CharField(max_length=12, choices=Duration.choices)
    base_cents = models.PositiveIntegerField("Prezzo base (centesimi)")
    net_cents = models.PositiveIntegerField("Prezzo pubblico (centesimi)", editable=False)
    # Valorizzato solo per i listini pubblicati: impedisce a livello di database periodi
    # pubblicati sovrapposti per la stessa tipologia e durata.
    published_period = DateRangeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "tariffa"
        verbose_name_plural = "tariffe"
        constraints = [
            models.UniqueConstraint(fields=["price_list", "room_type", "duration"], name="unique_rate_in_list"),
            ExclusionConstraint(
                name="no_overlapping_published_rates",
                expressions=[
                    ("room_type", RangeOperators.EQUAL),
                    ("duration", RangeOperators.EQUAL),
                    ("published_period", RangeOperators.OVERLAPS),
                ],
                condition=Q(published_period__isnull=False),
            ),
        ]

    def __str__(self):
        return f"{self.room_type} · {self.get_duration_display()}: {format_cents(self.net_cents)}"

    def recompute(self, discount_bp: int) -> None:
        self.net_cents = apply_discount(self.base_cents, discount_bp)
