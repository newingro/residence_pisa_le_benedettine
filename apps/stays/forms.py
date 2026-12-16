import datetime
import time
import uuid

from django import forms
from django.core import signing
from django.utils import timezone

from apps.rooms.models import RoomType

from .models import StayRequest

PRIVACY_VERSION = "Informativa richieste v1 (bozza da approvare)"
MAX_NIGHTS = 366
MIN_FILL_SECONDS = 3
MAX_ROOMS = 44


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class BaseStayForm(forms.Form):
    """Campi comuni, con controlli lato server e messaggi vicini ai campi."""

    arrival = forms.DateField(label="Data di arrivo", widget=DateInput())
    departure = forms.DateField(label="Data di partenza", widget=DateInput())
    notes = forms.CharField(
        label="Note (facoltative)",
        required=False,
        max_length=1500,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Solo informazioni utili al preventivo. Non inserire dati sanitari o documenti.",
    )
    privacy = forms.BooleanField(
        label="Ho letto l'informativa sul trattamento dei dati della richiesta",
        error_messages={"required": "Per inviare la richiesta conferma di aver letto l'informativa."},
    )
    # Protezioni: token unico (doppio clic), campo esca e tempo minimo di compilazione.
    submission_token = forms.UUIDField(widget=forms.HiddenInput())
    started = forms.CharField(widget=forms.HiddenInput(), required=False)
    website = forms.CharField(
        required=False,
        label="Lasciare vuoto questo campo",
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
    )

    error_messages_map = {
        "required": "Questo campo è obbligatorio.",
        "invalid": "Valore non valido.",
    }

    def __init__(self, *args, today=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = today or timezone.localdate()
        for name, field in self.fields.items():
            field.error_messages.setdefault("required", "Questo campo è obbligatorio.")
            if name in ("arrival", "departure"):
                field.error_messages["invalid"] = "Inserisci una data valida (giorno, mese, anno)."
        if not self.is_bound:
            self.initial.setdefault("submission_token", uuid.uuid4())
            self.initial.setdefault("started", signing.dumps(time.time(), salt="stay-form"))
        self.fields["arrival"].widget.attrs["min"] = self.today.isoformat()
        self.fields["departure"].widget.attrs["min"] = (self.today + datetime.timedelta(days=1)).isoformat()

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Richiesta non valida.")
        return ""

    def clean_started(self):
        value = self.cleaned_data.get("started") or ""
        try:
            started = signing.loads(value, salt="stay-form", max_age=24 * 3600)
        except signing.BadSignature:
            raise forms.ValidationError("Il modulo è scaduto: ricarica la pagina e riprova.") from None
        if time.time() - float(started) < MIN_FILL_SECONDS:
            raise forms.ValidationError("Invio troppo rapido: attendi qualche secondo e riprova.")
        return value

    def clean(self):
        cleaned = super().clean()
        arrival, departure = cleaned.get("arrival"), cleaned.get("departure")
        if arrival and arrival < self.today:
            self.add_error("arrival", "La data di arrivo non può essere nel passato.")
        if arrival and arrival > self.today + datetime.timedelta(days=730):
            self.add_error("arrival", "Si possono richiedere soggiorni con arrivo entro due anni.")
        if arrival and departure:
            if departure <= arrival:
                self.add_error("departure", "La partenza deve essere successiva all'arrivo.")
            elif (departure - arrival).days > MAX_NIGHTS:
                self.add_error("departure", f"Per soggiorni oltre {MAX_NIGHTS} notti contatta direttamente il residence.")
        return cleaned


def room_choices(include_none=True):
    choices = [("", "Nessuna preferenza")] if include_none else []
    choices += [(room.code, room.name) for room in RoomType.objects.published()]
    return choices


class IndividualStayForm(BaseStayForm):
    full_name = forms.CharField(label="Nome e cognome", max_length=150, widget=forms.TextInput(attrs={"autocomplete": "name"}))
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        error_messages={"invalid": "Inserisci un indirizzo email valido, ad esempio nome@studenti.unipi.it."},
    )
    category = forms.ChoiceField(
        label="Categoria",
        choices=[("", "Seleziona")] + list(StayRequest.Category.choices),
        help_text="Il residence ospita studenti, docenti e ricercatori dell'Università di Pisa.",
    )
    affiliation = forms.CharField(
        label="Afferenza",
        max_length=200,
        help_text="Dipartimento, corso o struttura dell'Università di Pisa.",
    )
    preferred_room = forms.ChoiceField(label="Camera preferita", required=False)

    field_order = [
        "full_name", "email", "category", "affiliation", "arrival", "departure", "preferred_room", "notes",
        "privacy", "submission_token", "started", "website",
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["preferred_room"].choices = room_choices()


class DepartmentStayForm(BaseStayForm):
    department = forms.CharField(label="Dipartimento o struttura dell'Università di Pisa", max_length=200)
    contact_name = forms.CharField(label="Referente", max_length=150, widget=forms.TextInput(attrs={"autocomplete": "name"}))
    email = forms.EmailField(
        label="Email del referente",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        error_messages={"invalid": "Inserisci un indirizzo email valido, ad esempio nome.cognome@unipi.it."},
    )
    guests = forms.IntegerField(
        label="Numero di ospiti", min_value=1, max_value=MAX_ROOMS * 2,
        error_messages={"min_value": "Indica almeno un ospite.", "max_value": "Numero di ospiti troppo alto.",
                        "invalid": "Inserisci un numero intero."},
    )
    rooms = forms.IntegerField(
        label="Numero di camere", min_value=1, max_value=MAX_ROOMS,
        error_messages={"min_value": "Indica almeno una camera.", "max_value": f"Il residence ha {MAX_ROOMS} camere.",
                        "invalid": "Inserisci un numero intero."},
    )
    preferences = forms.MultipleChoiceField(
        label="Tipologie preferite (facoltativo)", required=False, widget=forms.CheckboxSelectMultiple
    )
    eligibility = forms.BooleanField(
        label="Gli ospiti rientrano tra gli aventi diritto (studenti, docenti, ricercatori o ospiti per attività "
        "istituzionali del dipartimento). Il gestore verifica l'ammissione.",
        error_messages={"required": "Conferma che gli ospiti rientrano tra gli aventi diritto."},
    )

    field_order = [
        "department", "contact_name", "email", "arrival", "departure", "guests", "rooms", "preferences", "notes",
        "eligibility", "privacy", "submission_token", "started", "website",
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["preferences"].choices = room_choices(include_none=False)

    def clean(self):
        cleaned = super().clean()
        guests, rooms = cleaned.get("guests"), cleaned.get("rooms")
        if guests and rooms:
            if rooms > guests:
                self.add_error("rooms", "Le camere non possono essere più degli ospiti.")
            elif guests > rooms * 2:
                self.add_error("guests", "Ogni camera ospita al massimo due persone: aumenta il numero di camere.")
        return cleaned
