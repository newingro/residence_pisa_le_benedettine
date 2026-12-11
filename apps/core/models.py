import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from wagtail import blocks
from wagtail.admin.panels import FieldPanel, HelpPanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import DraftStateMixin, LockableMixin, PreviewableMixin, RevisionMixin
from wagtail.search import index


class FooterLinkBlock(blocks.StructBlock):
    label = blocks.CharBlock(label="Testo del collegamento", max_length=80)
    page = blocks.PageChooserBlock(label="Pagina del sito", required=False)
    url = blocks.URLBlock(label="Oppure indirizzo esterno", required=False)

    class Meta:
        icon = "link"
        label = "Collegamento"

    def clean(self, value):
        value = super().clean(value)
        if not value.get("page") and not value.get("url"):
            raise blocks.StructBlockValidationError(
                block_errors={"page": ValidationError("Scegliere una pagina o indicare un indirizzo.")}
            )
        return value


class SiteInfo(PreviewableMixin, DraftStateMixin, LockableMixin, RevisionMixin, index.Indexed, models.Model):
    """Dati ricorrenti della struttura, gestiti in un punto solo.

    Alimentano home, FAQ, contatti, moduli, email e footer. Le modifiche si salvano in bozza,
    si verificano in anteprima e si pubblicano; lo storico consente il ripristino.
    """

    # Orari
    checkin_from = models.TimeField("Apertura e check-in dalle", default=datetime.time(7, 0))
    checkin_to = models.TimeField("Apertura e check-in fino alle", default=datetime.time(23, 0))
    night_note = models.CharField(
        "Nota sulla notte",
        max_length=200,
        blank=True,
        default="Di notte è prevista la sola custodia passiva dell'immobile.",
    )
    checkout_time = models.TimeField(
        "Orario di check-out",
        null=True,
        blank=True,
        help_text="Lasciare vuoto finché l'orario non è confermato: il sito non lo mostra.",
    )

    # Recapiti
    reception_phone = models.CharField(
        "Telefono della reception",
        max_length=40,
        blank=True,
        help_text="Recapito pubblicato dalla struttura, da riconfermare al subentro.",
    )
    operational_email = models.EmailField("Email operativa del servizio", default="lebenedettine@siglobal.it")
    pec = models.EmailField(
        "PEC (anche per i buoni d'ordine)", default="lebenedettine@legalmail.it"
    )
    notification_email = models.EmailField(
        "Casella che riceve le notifiche dei moduli",
        default="lebenedettine@siglobal.it",
        help_text="Di norma coincide con l'email operativa.",
    )

    # Indirizzo
    address_street = models.CharField("Indirizzo", max_length=120, default="Lungarno Sidney Sonnino 18")
    address_postcode = models.CharField("CAP", max_length=10, default="56125")
    address_city = models.CharField("Città", max_length=60, default="Pisa")
    route_destination = models.CharField(
        "Destinazione per il percorso",
        max_length=200,
        default="Lungarno Sidney Sonnino 18, 56125 Pisa",
        help_text="Testo usato dal bottone «Percorso». Aggiornarlo quando l'ingresso sarà confermato.",
    )
    cin = models.CharField("CIN", max_length=40, blank=True)

    # Gestore
    company_name = models.CharField("Denominazione del gestore", max_length=120, default="Siglobal srl")
    company_address = models.CharField(
        "Sede legale", max_length=200, default="Via Primo Maggio n. 9, 50053 Empoli (FI)"
    )
    company_vat = models.CharField("C.F. e P.IVA", max_length=40, default="02333090484")
    company_sdi = models.CharField(
        "Codice SDI (uso interno)",
        max_length=20,
        blank=True,
        help_text="Non pubblicato. Verificare prima dell'uso in fatturazione.",
    )
    company_phone = models.CharField(
        "Telefono aziendale",
        max_length=40,
        blank=True,
        help_text="Da confermare. Il footer lo mostra solo quando è compilato.",
    )
    company_website = models.URLField("Sito aziendale", default="https://siglobal.it/")

    payment_text = models.CharField(
        "Pagamento",
        max_length=255,
        default="Il pagamento avviene al momento della prenotazione, con carta o bonifico.",
    )
    gender_equality_text = models.TextField(
        "Testo sulla parità di genere",
        blank=True,
        default=(
            "Siglobal srl si avvale, ai sensi dell'art. 104 del D.Lgs. 36/2023, della certificazione "
            "per la parità di genere (UNI/PdR 125:2022) e del relativo sistema organizzativo del "
            "proprio socio di maggioranza Copma scpa."
        ),
    )
    gender_equality_url = models.URLField(
        "Documento di certificazione (Copma)",
        blank=True,
        default="https://copma.it/wp-content/uploads/certificazione-parita-di-genere.pdf",
    )

    footer_links = StreamField(
        [("link", FooterLinkBlock())],
        verbose_name="Collegamenti del footer (testi applicabili)",
        blank=True,
    )

    logo_light = models.ForeignKey(
        "media.Photo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="Marchio su fondo chiaro (intestazione)",
        help_text="Compare solo se l'immagine è autorizzata. Le proporzioni originali vengono mantenute.",
    )
    logo_dark = models.ForeignKey(
        "media.Photo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="Marchio su fondo scuro (footer)",
    )

    internal_notes = models.TextField(
        "Verifiche aperte (solo gestionale)",
        blank=True,
        help_text="Promemoria interno, mai pubblicato sul sito.",
    )

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("checkin_from"),
                FieldPanel("checkin_to"),
                FieldPanel("night_note"),
                FieldPanel("checkout_time"),
            ],
            heading="Orari",
        ),
        MultiFieldPanel(
            [
                FieldPanel("reception_phone"),
                FieldPanel("operational_email"),
                FieldPanel("pec"),
                FieldPanel("notification_email"),
                FieldPanel("payment_text"),
            ],
            heading="Recapiti e pagamento",
        ),
        MultiFieldPanel(
            [
                FieldPanel("address_street"),
                FieldPanel("address_postcode"),
                FieldPanel("address_city"),
                FieldPanel("route_destination"),
                FieldPanel("cin"),
            ],
            heading="Indirizzo e identificativi",
        ),
        MultiFieldPanel(
            [
                FieldPanel("company_name"),
                FieldPanel("company_address"),
                FieldPanel("company_vat"),
                FieldPanel("company_phone"),
                FieldPanel("company_website"),
                FieldPanel("company_sdi"),
                FieldPanel("gender_equality_text"),
                FieldPanel("gender_equality_url"),
            ],
            heading="Gestore (footer e sezione «Chi gestisce il residence»)",
        ),
        FieldPanel("footer_links"),
        MultiFieldPanel([FieldPanel("logo_light"), FieldPanel("logo_dark")], heading="Marchi"),
        HelpPanel(
            content=(
                "<p>Nei testi delle pagine e delle FAQ si possono usare i segnaposto "
                "<code>[orario-arrivo]</code>, <code>[pec]</code>, <code>[email]</code>, "
                "<code>[telefono-reception]</code>, <code>[indirizzo]</code>, <code>[pagamento]</code> e <code>[nota-notte]</code>: "
                "il sito li sostituisce con i valori pubblicati qui.</p>"
            ),
            heading="Segnaposto disponibili",
        ),
        FieldPanel("internal_notes"),
    ]

    search_fields = [index.SearchField("company_name"), index.SearchField("internal_notes")]

    class Meta:
        verbose_name = "Recapiti, orari e gestore"
        verbose_name_plural = "Recapiti, orari e gestore"

    def __str__(self):
        return "Recapiti, orari e gestore"

    def clean(self):
        super().clean()
        if self.checkin_from and self.checkin_to and self.checkin_from >= self.checkin_to:
            raise ValidationError({"checkin_to": "L'orario di chiusura deve seguire quello di apertura."})
        others = SiteInfo.objects.exclude(pk=self.pk)
        if others.exists():
            raise ValidationError("Esiste già una scheda «Recapiti, orari e gestore»: modificare quella.")

    @property
    def checkin_hours(self) -> str:
        return f"{self.checkin_from:%H:%M}–{self.checkin_to:%H:%M}"

    @property
    def full_address(self) -> str:
        return f"{self.address_street}, {self.address_postcode} {self.address_city}"

    @property
    def reception_phone_href(self) -> str:
        return "tel:" + "".join(ch for ch in self.reception_phone if ch.isdigit() or ch == "+")

    @property
    def company_phone_href(self) -> str:
        return "tel:" + "".join(ch for ch in self.company_phone if ch.isdigit() or ch == "+")

    def get_preview_template(self, request, mode_name):
        return "core/siteinfo_preview.html"

    def get_preview_context(self, request, mode_name):
        # L'anteprima mostra la bozza ovunque (intestazione, footer, blocchi), non la versione pubblicata.
        request._benedettine_siteinfo = self
        context = super().get_preview_context(request, mode_name)
        context["preview_hours"] = {"title": "Orario di arrivo"}
        context["preview_contacts"] = {"title": "Recapiti", "show_reception": True, "show_admin": True, "show_orders": True}
        return context


class RateLimitHit(models.Model):
    """Singolo evento conteggiato dal limitatore (login, 2FA, moduli pubblici)."""

    key = models.CharField(max_length=200, db_index=True)
    created_at = models.DateTimeField(db_index=True)

    class Meta:
        verbose_name = "evento limitato"
        verbose_name_plural = "eventi limitati"


def site_base_url() -> str:
    return settings.SITE_BASE_URL
