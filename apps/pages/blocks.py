"""Blocchi dell'editor visuale. Libreria chiusa e già accessibile: niente HTML libero,
colori o caratteri arbitrari. I blocchi dinamici leggono camere, prezzi e recapiti pubblicati."""

from django.core.exceptions import ValidationError
from wagtail import blocks
from wagtail.documents.blocks import DocumentChooserBlock
from wagtail.images.blocks import ImageChooserBlock

RICH_FEATURES = ["bold", "italic", "link", "document-link", "ol", "ul"]


class HeadingBlock(blocks.StructBlock):
    text = blocks.CharBlock(label="Titolo", max_length=120)
    level = blocks.ChoiceBlock(
        label="Livello", choices=[("h2", "Titolo di sezione"), ("h3", "Sottotitolo")], default="h2"
    )

    class Meta:
        icon = "title"
        label = "Titolo"
        template = "blocks/heading.html"


class ListItemsBlock(blocks.StructBlock):
    style = blocks.ChoiceBlock(label="Tipo", choices=[("ul", "Puntato"), ("ol", "Numerato")], default="ul")
    items = blocks.ListBlock(blocks.CharBlock(label="Voce", max_length=300), label="Voci")

    class Meta:
        icon = "list-ul"
        label = "Elenco"
        template = "blocks/list.html"


class ButtonBlock(blocks.StructBlock):
    label = blocks.CharBlock(label="Testo del pulsante", max_length=60)
    page = blocks.PageChooserBlock(label="Pagina del sito", required=False)
    url = blocks.URLBlock(label="Oppure indirizzo esterno", required=False)
    style = blocks.ChoiceBlock(
        label="Stile", choices=[("primary", "Principale"), ("secondary", "Secondario")], default="primary"
    )

    class Meta:
        icon = "link"
        label = "Pulsante"
        template = "blocks/button.html"

    def clean(self, value):
        value = super().clean(value)
        if not value.get("page") and not value.get("url"):
            raise blocks.StructBlockValidationError(
                block_errors={"page": ValidationError("Scegliere una pagina o indicare un indirizzo.")}
            )
        return value


class ImageBlock(blocks.StructBlock):
    image = ImageChooserBlock(label="Fotografia")
    caption = blocks.CharBlock(label="Didascalia", required=False, max_length=250)
    show_credit = blocks.BooleanBlock(label="Mostra il credito registrato in Mediateca", required=False, default=True)
    size = blocks.ChoiceBlock(label="Ampiezza", choices=[("normal", "Colonna di testo"), ("wide", "Ampia")], default="normal")

    class Meta:
        icon = "image"
        label = "Foto con didascalia"
        template = "blocks/image.html"


class GalleryItemBlock(blocks.StructBlock):
    image = ImageChooserBlock(label="Fotografia")
    caption = blocks.CharBlock(label="Didascalia specifica", max_length=200)


class GalleryBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo della galleria", max_length=120)
    kind = blocks.ChoiceBlock(
        label="Contenuto",
        choices=[("residence", "Il residence (struttura e camere)"), ("citta", "La città di Pisa (non è il residence)")],
        default="residence",
    )
    intro = blocks.CharBlock(label="Introduzione", required=False, max_length=300)
    items = blocks.ListBlock(GalleryItemBlock(), label="Foto", min_num=1)

    class Meta:
        icon = "image"
        label = "Galleria"
        template = "blocks/gallery.html"


class FaqItemBlock(blocks.StructBlock):
    question = blocks.CharBlock(label="Domanda", max_length=200)
    answer = blocks.RichTextBlock(label="Risposta", features=RICH_FEATURES)


class FaqBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo del gruppo", required=False, max_length=120)
    items = blocks.ListBlock(FaqItemBlock(), label="Domande", min_num=1)

    class Meta:
        icon = "help"
        label = "Domande frequenti"
        template = "blocks/faq.html"


class DocumentBlock(blocks.StructBlock):
    document = DocumentChooserBlock(label="Documento")
    label = blocks.CharBlock(label="Testo del collegamento", max_length=120)
    description = blocks.CharBlock(label="Descrizione", required=False, max_length=250)

    class Meta:
        icon = "doc-full"
        label = "Documento"
        template = "blocks/document.html"


class CalloutBlock(blocks.StructBlock):
    tone = blocks.ChoiceBlock(label="Tono", choices=[("info", "Informazione"), ("warning", "Attenzione")], default="info")
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120)
    text = blocks.RichTextBlock(label="Testo", features=RICH_FEATURES)

    class Meta:
        icon = "warning"
        label = "Riquadro"
        template = "blocks/callout.html"


class LinkCardBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", max_length=80)
    text = blocks.CharBlock(label="Testo", max_length=250)
    page = blocks.PageChooserBlock(label="Pagina")
    link_label = blocks.CharBlock(label="Testo del collegamento", max_length=60)


class LinkCardsBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo della sezione", required=False, max_length=120)
    cards = blocks.ListBlock(LinkCardBlock(), label="Schede", min_num=1, max_num=4)

    class Meta:
        icon = "list-ul"
        label = "Schede di collegamento"
        template = "blocks/link_cards.html"


# --- Blocchi dinamici -------------------------------------------------------------------------


class RoomsBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120, default="Le camere")
    intro = blocks.CharBlock(label="Introduzione", required=False, max_length=300)

    class Meta:
        icon = "home"
        label = "Schede delle camere (dinamico)"
        template = "blocks/rooms.html"
        help_text = "Mostra foto, dotazioni e i tre prezzi di ogni tipologia dal listino in vigore."


class PricesBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120, default="Tariffe a confronto")
    intro = blocks.CharBlock(label="Introduzione", required=False, max_length=300)

    class Meta:
        icon = "table"
        label = "Tabella delle tariffe (dinamico)"
        template = "blocks/prices.html"


class ContactsBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120)
    show_reception = blocks.BooleanBlock(label="Reception", required=False, default=True)
    show_admin = blocks.BooleanBlock(label="Amministrazione", required=False, default=True)
    show_orders = blocks.BooleanBlock(label="Buoni d'ordine (PEC)", required=False, default=True)

    class Meta:
        icon = "mail"
        label = "Recapiti (dinamico)"
        template = "blocks/contacts.html"


class HoursBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120, default="Orario di arrivo")

    class Meta:
        icon = "time"
        label = "Orario di arrivo (dinamico)"
        template = "blocks/hours.html"


class PecBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120, default="PEC per i buoni d'ordine")
    text = blocks.CharBlock(label="Testo", required=False, max_length=300)

    class Meta:
        icon = "mail"
        label = "PEC copiabile (dinamico)"
        template = "blocks/pec.html"


class RouteBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", required=False, max_length=120, default="Indirizzo")
    image = ImageChooserBlock(label="Foto di contesto (facoltativa)", required=False)
    caption = blocks.CharBlock(label="Didascalia della foto", required=False, max_length=200)

    class Meta:
        icon = "site"
        label = "Indirizzo e percorso (dinamico)"
        template = "blocks/route.html"


class ManagementBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Titolo", max_length=120, default="Chi gestisce il residence")
    text = blocks.RichTextBlock(label="Testo", features=RICH_FEATURES)

    class Meta:
        icon = "group"
        label = "Chi gestisce il residence (dinamico)"
        template = "blocks/management.html"
        help_text = "Aggiunge denominazione, sede, P.IVA e collegamenti del gestore dai Recapiti."


BODY_BLOCKS = [
    ("heading", HeadingBlock()),
    ("paragraph", blocks.RichTextBlock(label="Paragrafo", features=RICH_FEATURES, template="blocks/paragraph.html")),
    ("list", ListItemsBlock()),
    ("button", ButtonBlock()),
    ("image", ImageBlock()),
    ("gallery", GalleryBlock()),
    ("faq", FaqBlock()),
    ("document", DocumentBlock()),
    ("callout", CalloutBlock()),
    ("link_cards", LinkCardsBlock()),
    ("rooms", RoomsBlock()),
    ("prices", PricesBlock()),
    ("contacts", ContactsBlock()),
    ("hours", HoursBlock()),
    ("pec", PecBlock()),
    ("route", RouteBlock()),
    ("management", ManagementBlock()),
]
