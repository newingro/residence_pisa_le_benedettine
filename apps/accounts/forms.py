from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth import get_user_model

from .models import Role


class CodeForm(forms.Form):
    code = forms.CharField(
        label="Codice a 6 cifre dell'app autenticatrice",
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "pattern": "[0-9]*"}),
        error_messages={"min_length": "Il codice ha 6 cifre.", "max_length": "Il codice ha 6 cifre.",
                        "required": "Inserisci il codice."},
    )

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit():
            raise forms.ValidationError("Il codice contiene solo cifre.")
        return code


class RecoveryForm(forms.Form):
    code = forms.CharField(
        label="Codice di recupero",
        max_length=20,
        widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
        help_text="Formato XXXX-XXXX-XXXX. Ogni codice si usa una sola volta.",
        error_messages={"required": "Inserisci un codice di recupero."},
    )


class ResetTwoFactorForm(forms.Form):
    reason = forms.CharField(
        label="Motivo della reimpostazione",
        max_length=255,
        help_text="Es. «Telefono smarrito, identità verificata di persona il 12/01». Resta nel registro attività.",
    )
    confirm = forms.BooleanField(label="Ho verificato l'identità della persona con un canale indipendente")


class InvitationForm(forms.Form):
    first_name = forms.CharField(label="Nome", max_length=150)
    last_name = forms.CharField(label="Cognome", max_length=150)
    email = forms.EmailField(label="Email nominativa", help_text="Account personale: niente caselle condivise.")
    role = forms.ChoiceField(label="Ruolo", choices=Role.choices, widget=forms.RadioSelect)
    can_send_newsletter = forms.BooleanField(label="Può inviare campagne newsletter", required=False)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Esiste già un account con questa email.")
        return email


class AcceptInvitationForm(forms.Form):
    password1 = forms.CharField(label="Scegli una password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                                help_text="Almeno 12 caratteri, non solo numeri, diversa da nome ed email.")
    password2 = forms.CharField(label="Ripeti la password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, *args, user_stub=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_stub = user_stub

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Le due password non coincidono.")
        if p1:
            try:
                password_validation.validate_password(p1, self.user_stub)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned


class BootstrapAdminForm(AcceptInvitationForm):
    code = forms.CharField(
        label="Codice di primo accesso",
        widget=forms.PasswordInput(attrs={"autocomplete": "off"}),
        help_text="Fornito da chi ha installato l'anteprima. Vale solo finché non esiste nessun account.",
    )
    first_name = forms.CharField(label="Nome", max_length=150)
    last_name = forms.CharField(label="Cognome", max_length=150)
    email = forms.EmailField(label="Email nominativa")

    field_order = ["code", "first_name", "last_name", "email", "password1", "password2"]

    def clean(self):
        from django.contrib.auth import get_user_model

        data = self.data
        self.user_stub = get_user_model()(
            username=data.get("email", ""), email=data.get("email", ""),
            first_name=data.get("first_name", ""), last_name=data.get("last_name", ""),
        )
        return super().clean()
