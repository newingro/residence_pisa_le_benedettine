from django import forms


class SubscribeForm(forms.Form):
    email = forms.EmailField(
        label="La tua email",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        error_messages={"required": "Inserisci la tua email.", "invalid": "Inserisci un indirizzo email valido."},
    )
    consent = forms.BooleanField(error_messages={"required": "Per iscriverti seleziona la casella di consenso."})
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
                              label="Lasciare vuoto questo campo")

    def __init__(self, *args, consent_label="", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].label = consent_label

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Richiesta non valida.")
        return ""
