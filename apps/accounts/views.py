import qrcode
import qrcode.image.svg
from django.contrib import messages
from django.contrib.auth import get_user_model, login as auth_login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_POST
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice
from wagtail.admin.views.account import LoginView

from apps.core import ratelimit
from apps.core.audit import audit
from apps.mailqueue.models import OutboundEmail
from apps.mailqueue.services import enqueue

from . import services, twofactor
from .forms import AcceptInvitationForm, CodeForm, InvitationForm, RecoveryForm, ResetTwoFactorForm
from .models import Invitation, RecoveryCodeDevice, SecuritySettings


def _safe_next(request, default=None):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return default or reverse("wagtailadmin_home")


# --- Accesso con limite di tentativi ---------------------------------------------------------


@method_decorator(sensitive_post_parameters("password"), name="dispatch")
class RateLimitedLoginView(LoginView):
    template_name = "accounts/login.html"

    def _ident(self):
        username = (self.request.POST.get("username") or "").strip().lower()
        return f"{ratelimit.client_ip(self.request)}|{username}"

    def post(self, request, *args, **kwargs):
        from django.conf import settings

        self._blocked = ratelimit.is_limited("login", self._ident(), settings.LOGIN_RATE_LIMIT) or ratelimit.is_limited(
            "login-ip", ratelimit.client_ip(request), (settings.LOGIN_RATE_LIMIT[0] * 4, settings.LOGIN_RATE_LIMIT[1])
        )
        if self._blocked:
            form = self.get_form()
            form.is_valid()
            form.errors.clear()
            form.add_error(None, "Troppi tentativi non riusciti. Per sicurezza l'accesso è sospeso per 15 minuti.")
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        if self.request.method == "POST":
            ratelimit.hit("login", self._ident())
            ratelimit.hit("login-ip", ratelimit.client_ip(self.request))
        return super().form_invalid(form)

    def form_valid(self, form):
        ratelimit.reset("login", self._ident())
        return super().form_valid(form)


# --- Verifica in due passaggi ----------------------------------------------------------------


def _otp_limited(request) -> bool:
    from django.conf import settings

    return ratelimit.is_limited("otp", str(request.user.pk), settings.OTP_RATE_LIMIT)


@login_required(login_url="/gestionale/login/")
@sensitive_post_parameters("code")
def verify(request):
    device = twofactor.confirmed_totp(request.user)
    if device is None:
        return redirect(f"{reverse('twofactor_setup')}?next={_safe_next(request)}")
    if request.user.is_verified():
        return redirect(_safe_next(request))
    form = CodeForm(request.POST or None)
    if request.method == "POST":
        if _otp_limited(request):
            form.add_error(None, "Troppi codici errati. Attendi 15 minuti oppure usa un codice di recupero.")
        elif form.is_valid() and not device.verify_is_allowed()[0]:
            form.add_error("code", "Attendi qualche secondo prima di riprovare.")
        elif form.is_valid():
            if device.verify_token(form.cleaned_data["code"]):
                otp_login(request, device)
                ratelimit.reset("otp", str(request.user.pk))
                return redirect(_safe_next(request))
            ratelimit.hit("otp", str(request.user.pk))
            form.add_error("code", "Codice non valido o scaduto. Controlla l'ora del telefono e riprova.")
    return render(request, "accounts/twofactor_verify.html", {"form": form, "next": _safe_next(request)})


@login_required(login_url="/gestionale/login/")
@sensitive_post_parameters("code")
def recovery(request):
    device = twofactor.recovery_device(request.user)
    form = RecoveryForm(request.POST or None)
    if request.method == "POST":
        if _otp_limited(request):
            form.add_error(None, "Troppi codici errati. Attendi 15 minuti o contatta l'amministratore.")
        elif form.is_valid():
            if device is not None and device.verify_token(form.cleaned_data["code"]):
                otp_login(request, device)
                ratelimit.reset("otp", str(request.user.pk))
                audit(request.user, "benedettine.2fa.codice_recupero_usato", request.user, {"rimasti": device.remaining()})
                messages.warning(
                    request,
                    f"Accesso con codice di recupero. Codici rimasti: {device.remaining()}. "
                    "Se hai perso il telefono, configura di nuovo l'app autenticatrice.",
                )
                return redirect(reverse("twofactor_manage"))
            ratelimit.hit("otp", str(request.user.pk))
            form.add_error("code", "Codice di recupero non valido o già usato.")
    return render(request, "accounts/twofactor_recovery.html", {"form": form, "next": _safe_next(request)})


def _qr_svg(uri: str) -> str:
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    return image.to_string(encoding="unicode")


@login_required(login_url="/gestionale/login/")
@sensitive_post_parameters("code")
@sensitive_variables("device", "codes")
def setup(request):
    if twofactor.has_2fa(request.user) and not request.user.is_verified():
        return redirect(f"{reverse('twofactor_verify')}?next={_safe_next(request)}")
    if twofactor.has_2fa(request.user):
        messages.info(request, "La verifica in due passaggi è già attiva su questo account.")
        return redirect(reverse("twofactor_manage"))
    device = TOTPDevice.objects.filter(user=request.user, confirmed=False).order_by("-pk").first()
    if device is None:
        device = TOTPDevice.objects.create(user=request.user, name="App autenticatrice", confirmed=False)
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if _otp_limited(request):
            form.add_error(None, "Troppi codici errati. Attendi 15 minuti.")
        elif not device.verify_is_allowed()[0]:
            form.add_error("code", "Attendi qualche secondo prima di riprovare.")
        elif device.verify_token(form.cleaned_data["code"]):
            with transaction.atomic():
                device.confirmed = True
                device.save()
                TOTPDevice.objects.filter(user=request.user, confirmed=False).delete()
                RecoveryCodeDevice.objects.filter(user=request.user).delete()
                rec = RecoveryCodeDevice.objects.create(user=request.user, name="Codici di recupero", confirmed=True)
                codes = rec.regenerate()
            otp_login(request, device)
            audit(request.user, "benedettine.2fa.attivata", request.user, {})
            return render(request, "accounts/twofactor_codes.html", {"codes": codes, "next": _safe_next(request), "first_time": True})
        else:
            ratelimit.hit("otp", str(request.user.pk))
            form.add_error("code", "Il codice non corrisponde. Verifica di aver scansionato il QR più recente e riprova.")
    import base64

    secret_b32 = base64.b32encode(device.bin_key).decode().rstrip("=")
    return render(
        request,
        "accounts/twofactor_setup.html",
        {
            "form": form,
            "qr_svg": _qr_svg(device.config_url),
            "secret_b32": " ".join(secret_b32[i : i + 4] for i in range(0, len(secret_b32), 4)),
            "next": _safe_next(request),
            "enforced": twofactor.enforcement_active(),
        },
    )


@login_required(login_url="/gestionale/login/")
def manage(request):
    device = twofactor.recovery_device(request.user)
    return render(
        request,
        "accounts/twofactor_manage.html",
        {
            "account_status": twofactor.account_status_label(request.user),
            "global_status": twofactor.global_status_label(),
            "active": twofactor.has_2fa(request.user),
            "remaining": device.remaining() if device else 0,
            "enforced": twofactor.enforcement_active(),
            "header_title": "Verifica in due passaggi",
        },
    )


@login_required(login_url="/gestionale/login/")
@require_POST
@sensitive_post_parameters("code")
def regenerate_codes(request):
    form = CodeForm(request.POST)
    device = twofactor.confirmed_totp(request.user)
    if device and form.is_valid() and device.verify_token(form.cleaned_data["code"]):
        rec = twofactor.recovery_device(request.user) or RecoveryCodeDevice.objects.create(
            user=request.user, name="Codici di recupero", confirmed=True
        )
        codes = rec.regenerate()
        audit(request.user, "benedettine.2fa.codici_rigenerati", request.user, {})
        return render(request, "accounts/twofactor_codes.html", {"codes": codes, "next": reverse("twofactor_manage")})
    messages.error(request, "Codice dell'app non valido: i codici di recupero non sono stati rigenerati.")
    return redirect("twofactor_manage")


@login_required(login_url="/gestionale/login/")
@require_POST
@sensitive_post_parameters("code")
def disable(request):
    if twofactor.enforcement_active():
        messages.error(request, "La 2FA è obbligatoria per il personale: non si può disattivare.")
        return redirect("twofactor_manage")
    form = CodeForm(request.POST)
    device = twofactor.confirmed_totp(request.user)
    if device and form.is_valid() and device.verify_token(form.cleaned_data["code"]):
        twofactor.remove_all_devices(request.user)
        audit(request.user, "benedettine.2fa.disattivata", request.user, {})
        messages.success(request, "Verifica in due passaggi disattivata su questo account.")
    else:
        messages.error(request, "Codice dell'app non valido: la 2FA resta attiva.")
    return redirect("twofactor_manage")


# --- Amministrazione accessi -----------------------------------------------------------------


def _require(request, perm):
    if not request.user.has_perm(perm):
        raise PermissionDenied


def security_overview(request):
    _require(request, "accounts.manage_staff")
    users = get_user_model().objects.filter(is_active=True).order_by("last_name", "first_name", "email")
    rows = [
        {
            "user": user,
            "status": twofactor.account_status_label(user),
            "active": twofactor.has_2fa(user),
            "groups": ", ".join(g.name for g in user.groups.all()),
        }
        for user in users
    ]
    return render(
        request,
        "accounts/security_overview.html",
        {
            "rows": rows,
            "global_status": twofactor.global_status_label(),
            "enforced": twofactor.enforcement_active(),
            "header_title": "Sicurezza degli account",
            "can_reset": request.user.has_perm("accounts.reset_2fa"),
            "settings_url": reverse("wagtailsettings:edit", args=["accounts", "securitysettings"]),
        },
    )


def reset_2fa(request, user_id):
    _require(request, "accounts.reset_2fa")
    target = get_object_or_404(get_user_model(), pk=user_id)
    if target == request.user:
        messages.error(request, "Non puoi reimpostare la tua 2FA: usa un codice di recupero o chiedi a un altro amministratore.")
        return redirect("security_overview")
    form = ResetTwoFactorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            twofactor.remove_all_devices(target)
            audit(target, "benedettine.2fa.reimpostata", request.user, {"motivo": form.cleaned_data["reason"]})
            enqueue(
                kind=OutboundEmail.Kind.SECURITY,
                to=target.email,
                subject="La verifica in due passaggi del tuo account è stata reimpostata",
                body_text=(
                    f"Ciao {target.first_name},\n\nun amministratore del gestionale del Residence Le Benedettine ha "
                    "reimpostato la verifica in due passaggi del tuo account. Al prossimo accesso ti verrà chiesto "
                    "di configurarla di nuovo.\n\nSe non hai richiesto tu questa operazione, contatta subito "
                    "l'amministratore.\n"
                ),
            )
        messages.success(request, f"2FA reimpostata per {target.get_full_name() or target.email}. L'operazione è nel registro attività.")
        return redirect("security_overview")
    return render(request, "accounts/reset_2fa.html", {"form": form, "target": target, "header_title": "Reimposta 2FA"})


def invitation_list(request):
    _require(request, "accounts.manage_staff")
    return render(
        request,
        "accounts/invitation_list.html",
        {"invitations": Invitation.objects.select_related("created_by")[:200], "header_title": "Inviti"},
    )


def invitation_create(request):
    _require(request, "accounts.manage_staff")
    form = InvitationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            invitation, _token = services.create_invitation(created_by=request.user, **form.cleaned_data)
        except services.InvitationError as exc:
            form.add_error("email", str(exc))
        else:
            messages.success(request, f"Invito inviato a {invitation.email}. Il collegamento scade tra {services.INVITATION_DAYS} giorni.")
            return redirect("invitation_list")
    return render(request, "accounts/invitation_form.html", {"form": form, "header_title": "Nuovo invito"})


@require_POST
def invitation_revoke(request, pk):
    _require(request, "accounts.manage_staff")
    invitation = get_object_or_404(Invitation, pk=pk)
    services.revoke_invitation(invitation, request.user)
    messages.success(request, "Invito revocato.")
    return redirect("invitation_list")


@sensitive_post_parameters("password1", "password2")
def accept_invitation(request, token):
    invitation = services.find_invitation(token)
    if invitation is None or not invitation.is_usable:
        return render(request, "accounts/invitation_invalid.html", status=410 if invitation else 404)
    stub = get_user_model()(username=invitation.email, email=invitation.email, first_name=invitation.first_name, last_name=invitation.last_name)
    form = AcceptInvitationForm(request.POST or None, user_stub=stub)
    if request.method == "POST" and form.is_valid():
        try:
            user = services.accept_invitation(invitation, form.cleaned_data["password1"])
        except services.InvitationError as exc:
            form.add_error(None, str(exc))
        else:
            auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Account attivato. Configura ora la verifica in due passaggi.")
            return redirect("twofactor_setup")
    return render(request, "accounts/invitation_accept.html", {"form": form, "invitation": invitation})


def users_add_redirect(request):
    messages.info(request, "Il personale entra solo su invito nominativo.")
    return redirect("invitation_create")


def security_settings_changed(user, value):
    audit(SecuritySettings.load(), "benedettine.2fa.obbligo", user, {"obbligatoria": value})


def _bootstrap_available() -> bool:
    from django.conf import settings

    return bool(settings.BOOTSTRAP_CODE) and not get_user_model().objects.exists()


@sensitive_post_parameters("code", "password1", "password2")
def bootstrap_admin(request):
    """Primo amministratore senza invito: solo con il codice monouso e finché non esiste alcun account."""
    import hmac

    from django.conf import settings
    from django.http import Http404

    from .forms import BootstrapAdminForm
    from .models import Role

    if not _bootstrap_available():
        raise Http404
    ip = ratelimit.client_ip(request)
    form = BootstrapAdminForm(request.POST or None)
    if request.method == "POST":
        if ratelimit.is_limited("bootstrap", ip, (5, 15 * 60)):
            form.is_valid()
            form.add_error(None, "Troppi tentativi. Riprova tra 15 minuti.")
        elif form.is_valid():
            if not hmac.compare_digest(form.cleaned_data["code"], settings.BOOTSTRAP_CODE):
                ratelimit.hit("bootstrap", ip)
                form.add_error("code", "Codice non valido.")
            else:
                with transaction.atomic():
                    User = get_user_model()
                    if User.objects.select_for_update().exists():
                        raise Http404
                    email = form.cleaned_data["email"].strip().lower()
                    user = User.objects.create_user(
                        username=email, email=email, password=form.cleaned_data["password1"],
                        first_name=form.cleaned_data["first_name"], last_name=form.cleaned_data["last_name"],
                    )
                    services.apply_role(user, Role.ADMIN, can_send_newsletter=True)
                    audit(user, "benedettine.utenti.primo_amministratore", user, {})
                auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                messages.success(request, "Account amministratore creato. Configura ora la verifica in due passaggi.")
                return redirect("twofactor_setup")
    return render(request, "accounts/bootstrap_admin.html", {"form": form})
