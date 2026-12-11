from django.conf import settings
from django.db import models
from django.http import HttpResponseRedirect
from django.shortcuts import render
from wagtail.admin.panels import FieldPanel, HelpPanel, MultiFieldPanel
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Page
from wagtail.url_routing import RouteResult

from apps.core import ratelimit

from .blocks import BODY_BLOCKS, RICH_FEATURES


class BasePage(Page):
    """Pagina con anteprima bozze per il personale e metadati SEO/social."""

    og_image = models.ForeignKey(
        "media.Photo",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Immagine per la condivisione",
    )
    verification_notes = models.TextField(
        "Verifiche prima della pubblicazione (solo gestionale)",
        blank=True,
        help_text="Promemoria interno: fonti da controllare, dati da confermare. Non compare sul sito.",
    )

    promote_panels = Page.promote_panels + [FieldPanel("og_image")]
    settings_panels = Page.settings_panels + [FieldPanel("verification_notes")]

    class Meta:
        abstract = True

    def route(self, request, path_components):
        if not path_components and not self.live and getattr(request, "preview_drafts", False):
            return RouteResult(self)
        return super().route(request, path_components)

    def serve(self, request, *args, **kwargs):
        if (
            getattr(request, "preview_drafts", False)
            and not getattr(request, "is_preview", False)
            and self.has_unpublished_changes
            and request.method == "GET"
        ):
            latest = self.get_latest_revision_as_object()
            return latest.serve_preview(request, self.default_preview_mode)
        return super().serve(request, *args, **kwargs)

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["is_draft_view"] = getattr(request, "is_preview", False) or not self.live
        return context


class HomePage(BasePage):
    hero_title = models.CharField("Titolo", max_length=120, default="Residence Le Benedettine")
    hero_subtitle = models.CharField("Sottotitolo", max_length=160, default="La foresteria dell'Università di Pisa")
    hero_audience = models.TextField(
        "Chi può soggiornare (breve)",
        max_length=400,
        default=(
            "Camere con bagno privato riservate a studenti, docenti e ricercatori dell'Università di Pisa "
            "e alle richieste istituzionali dei suoi dipartimenti."
        ),
    )
    hero_image = models.ForeignKey(
        "media.Photo",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Immagine di copertina",
        help_text="Per cambiare copertina basta scegliere un'altra immagine: il titolo resta in un'area stabile, mai sopra la foto.",
    )
    rooms_page = models.ForeignKey(
        "wagtailcore.Page", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="Pagina «Camere e tariffe»",
    )
    request_page = models.ForeignKey(
        "wagtailcore.Page", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="Pagina «Richiedi disponibilità»",
    )
    prices_title = models.CharField("Titolo del confronto prezzi", max_length=120, default="Quanto costa una camera")
    body = StreamField(BODY_BLOCKS, verbose_name="Sezioni successive", blank=True)

    content_panels = Page.content_panels + [
        MultiFieldPanel(
            [
                FieldPanel("hero_title"),
                FieldPanel("hero_subtitle"),
                FieldPanel("hero_audience"),
                FieldPanel("hero_image"),
                FieldPanel("rooms_page"),
                FieldPanel("request_page"),
            ],
            heading="Presentazione",
        ),
        FieldPanel("prices_title"),
        HelpPanel(
            content="<p>Subito dopo la presentazione il sito mostra il confronto dei prezzi del listino in vigore. "
            "I prezzi si modificano da <strong>Tariffe</strong>, non da qui.</p>"
        ),
        FieldPanel("body"),
    ]

    max_count = 1
    parent_page_types = ["wagtailcore.Page"]
    template = "pages/home_page.html"

    class Meta:
        verbose_name = "Home"


class ContentPage(BasePage):
    intro = models.TextField("Introduzione", blank=True, max_length=600)
    body = StreamField(BODY_BLOCKS, verbose_name="Contenuto", blank=True)

    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("body")]
    template = "pages/content_page.html"

    class Meta:
        verbose_name = "Pagina informativa"


class StayRequestPage(BasePage):
    """Pagina con il modulo di richiesta (individuale o dipartimento)."""

    KIND_CHOICES = [("individuale", "Richiesta individuale"), ("dipartimento", "Richiesta di un dipartimento")]

    kind = models.CharField("Tipo di modulo", max_length=20, choices=KIND_CHOICES, default="individuale")
    intro = models.TextField("Introduzione", blank=True, max_length=600)
    body = StreamField(BODY_BLOCKS, verbose_name="Contenuto prima del modulo", blank=True)
    form_title = models.CharField("Titolo del modulo", max_length=120, default="Modulo di richiesta")
    privacy_text = RichTextField(
        "Testo informativa breve", features=RICH_FEATURES, blank=True,
        help_text="Testo vicino alla casella dell'informativa, con collegamento alla pagina completa.",
    )
    thank_you_text = RichTextField(
        "Messaggio dopo l'invio", features=RICH_FEATURES, blank=True,
        help_text="Il sito aggiunge sempre il riferimento e precisa che la richiesta non è ancora una conferma.",
    )

    content_panels = Page.content_panels + [
        FieldPanel("kind"),
        FieldPanel("intro"),
        FieldPanel("body"),
        MultiFieldPanel([FieldPanel("form_title"), FieldPanel("privacy_text"), FieldPanel("thank_you_text")], heading="Modulo"),
    ]
    template = "pages/stay_request_page.html"

    class Meta:
        verbose_name = "Pagina con modulo di richiesta"

    def get_form_class(self):
        from apps.stays.forms import DepartmentStayForm, IndividualStayForm

        return DepartmentStayForm if self.kind == "dipartimento" else IndividualStayForm

    def serve(self, request, *args, **kwargs):
        if getattr(request, "is_preview", False) or request.method != "POST":
            return self._render(request, self._initial_form(request))
        from apps.stays.services import create_stay_request

        form_class = self.get_form_class()
        form = form_class(request.POST, today=getattr(request, "today", None))
        ident = ratelimit.client_ip(request)
        token = request.POST.get("submission_token", "")
        from apps.stays.models import StayRequest

        duplicate = token and StayRequest.objects.filter(submission_token=token).first()
        if duplicate:
            return self._redirect_done(request, duplicate)
        if ratelimit.is_limited("stay-form", ident, settings.PUBLIC_FORM_RATE_LIMIT):
            form.is_valid()
            form.add_error(None, "Abbiamo ricevuto molte richieste da questa connessione. Riprova più tardi o scrivi all'email del residence.")
            return self._render(request, form, status=429)
        if not form.is_valid():
            return self._render(request, form, status=400)
        stay, created = create_stay_request(kind=self.kind, data=form.cleaned_data, request=request)
        if created:
            ratelimit.hit("stay-form", ident)
        return self._redirect_done(request, stay)

    def _redirect_done(self, request, stay):
        request.session["benedettine_ultima_richiesta"] = stay.reference
        return HttpResponseRedirect(self.url + "?inviata=1#esito")

    def _initial_form(self, request):
        form_class = self.get_form_class()
        initial = {}
        room = request.GET.get("camera")
        if room and self.kind == "individuale":
            initial["preferred_room"] = room
        return form_class(initial=initial, today=getattr(request, "today", None))

    def _render(self, request, form, status=200):
        context = self.get_context(request)
        context["form"] = form
        if request.GET.get("inviata") and request.method == "GET":
            context["sent_reference"] = request.session.get("benedettine_ultima_richiesta")
        return render(request, self.get_template(request), context, status=status)


class NewsletterPage(BasePage):
    intro = models.TextField(
        "Introduzione",
        blank=True,
        default="Aggiornamenti occasionali sul residence. L'iscrizione è volontaria e si conferma con un link via email.",
    )
    consent_label = models.CharField(
        "Testo della casella di consenso",
        max_length=255,
        default="Voglio ricevere la newsletter del Residence Le Benedettine e ho letto l'informativa.",
    )
    body = StreamField(BODY_BLOCKS, verbose_name="Contenuto", blank=True)

    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("consent_label"), FieldPanel("body")]
    template = "pages/newsletter_page.html"
    max_count = 1

    class Meta:
        verbose_name = "Pagina newsletter"

    def serve(self, request, *args, **kwargs):
        from apps.newsletter.forms import SubscribeForm
        from apps.newsletter.services import request_subscription

        form = SubscribeForm(request.POST or None, consent_label=self.consent_label)
        context = self.get_context(request)
        status = 200
        if request.method == "POST" and not getattr(request, "is_preview", False):
            ident = ratelimit.client_ip(request)
            if ratelimit.is_limited("newsletter", ident, settings.PUBLIC_FORM_RATE_LIMIT):
                form.is_valid()
                form.add_error(None, "Troppe richieste da questa connessione. Riprova più tardi.")
                status = 429
            elif form.is_valid():
                ratelimit.hit("newsletter", ident)
                request_subscription(form.cleaned_data["email"], source=f"Modulo pagina {self.url}")
                request.session["benedettine_newsletter_inviata"] = True
                return HttpResponseRedirect(self.url + "?richiesta=1#esito")
            else:
                status = 400
        context["form"] = form
        context["requested"] = bool(request.GET.get("richiesta")) and request.session.pop("benedettine_newsletter_inviata", False)
        return render(request, self.get_template(request), context, status=status)
