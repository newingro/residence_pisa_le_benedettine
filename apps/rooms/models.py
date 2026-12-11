from django.db import models
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.models import DraftStateMixin, LockableMixin, PreviewableMixin, RevisionMixin
from wagtail.search import index


class RoomTypeQuerySet(models.QuerySet):
    def published(self):
        return self.filter(live=True, visible=True).order_by("sort_order", "pk")


class RoomType(PreviewableMixin, DraftStateMixin, LockableMixin, RevisionMixin, index.Indexed, models.Model):
    """Tipologia di camera mostrata sul sito (scheda, foto, dotazioni)."""

    code = models.SlugField(
        "Codice",
        max_length=60,
        unique=True,
        help_text="Identificativo stabile usato nei listini e nel modulo (?camera=codice). Non modificarlo.",
    )
    name = models.CharField("Nome", max_length=120)
    short_description = models.TextField("Descrizione breve", blank=True)
    occupancy = models.PositiveSmallIntegerField("Ospiti al massimo", default=1)
    private_bathroom = models.BooleanField("Bagno privato", default=True)
    kitchenette = models.BooleanField("Angolo cottura", default=False)
    bed_info = models.CharField(
        "Letti", max_length=120, blank=True, help_text="Lasciare vuoto finché la disposizione non è confermata."
    )
    photo = models.ForeignKey(
        "media.Photo",
        verbose_name="Fotografia",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Per sostituire la foto ovunque basta caricare il nuovo file sull'immagine nella Mediateca.",
    )
    sort_order = models.PositiveSmallIntegerField("Ordine", default=0)
    visible = models.BooleanField("Visibile sul sito", default=True)

    objects = RoomTypeQuerySet.as_manager()

    panels = [
        MultiFieldPanel(
            [FieldPanel("name"), FieldPanel("code", read_only=True), FieldPanel("short_description")],
            heading="Scheda",
        ),
        MultiFieldPanel(
            [
                FieldPanel("occupancy"),
                FieldPanel("private_bathroom"),
                FieldPanel("kitchenette"),
                FieldPanel("bed_info"),
            ],
            heading="Dotazioni",
        ),
        FieldPanel("photo"),
        MultiFieldPanel([FieldPanel("sort_order"), FieldPanel("visible")], heading="Visualizzazione"),
    ]

    search_fields = [index.SearchField("name"), index.AutocompleteField("name")]

    class Meta:
        verbose_name = "tipologia di camera"
        verbose_name_plural = "tipologie di camera"
        ordering = ["sort_order", "pk"]

    def __str__(self):
        return self.name

    @property
    def occupancy_label(self) -> str:
        return "1 ospite" if self.occupancy == 1 else f"fino a {self.occupancy} ospiti"

    def get_preview_template(self, request, mode_name):
        return "rooms/roomtype_preview.html"

    def get_preview_context(self, request, mode_name):
        from apps.rates.services import get_snapshot

        context = super().get_preview_context(request, mode_name)
        context["room"] = self
        context["snapshot"] = get_snapshot(request)
        return context
