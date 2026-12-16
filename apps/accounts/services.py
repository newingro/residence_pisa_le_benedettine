"""Inviti nominativi e gestione dei ruoli."""

import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.core.audit import audit
from apps.mailqueue.models import OutboundEmail
from apps.mailqueue.services import enqueue

from .models import GROUP_NAMES, NEWSLETTER_SENDER_GROUP, Invitation, Role, hash_token

INVITATION_DAYS = 3


class InvitationError(Exception):
    pass


def invitation_url(token: str) -> str:
    return settings.SITE_BASE_URL + reverse("accept_invitation", args=[token])


@transaction.atomic
def create_invitation(*, email, first_name, last_name, role, can_send_newsletter=False, created_by=None, send_email=True):
    """Crea l'invito e accoda l'email. Restituisce (invito, token in chiaro).

    Il token in chiaro non viene salvato né scritto nei log: esiste solo nell'email
    (e, per il primo amministratore, a terminale con l'opzione --stampa-link).
    """
    email = email.strip().lower()
    if get_user_model().objects.filter(email__iexact=email).exists():
        raise InvitationError("Esiste già un account con questa email.")
    Invitation.objects.filter(email=email, accepted_at__isnull=True, revoked_at__isnull=True).update(revoked_at=timezone.now())
    token = secrets.token_urlsafe(32)
    invitation = Invitation.objects.create(
        email=email,
        first_name=first_name,
        last_name=last_name,
        role=role,
        can_send_newsletter=can_send_newsletter,
        token_hash=hash_token(token),
        created_by=created_by,
        expires_at=timezone.now() + timedelta(days=INVITATION_DAYS),
    )
    if send_email:
        context = {"invitation": invitation, "link": invitation_url(token), "days": INVITATION_DAYS}
        enqueue(
            kind=OutboundEmail.Kind.INVITATION,
            to=email,
            subject="Invito al gestionale del Residence Le Benedettine",
            body_text=render_to_string("accounts/email/invitation.txt", context),
            idempotency_key=f"invito:{invitation.pk}",
        )
    audit(invitation, "benedettine.utenti.invito", created_by, {"ruolo": role, "newsletter": can_send_newsletter})
    return invitation, token


def find_invitation(token: str):
    return Invitation.objects.filter(token_hash=hash_token(token)).first()


@transaction.atomic
def accept_invitation(invitation: Invitation, password: str):
    invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)
    if not invitation.is_usable:
        raise InvitationError("L'invito non è più valido: chiedine uno nuovo all'amministratore.")
    User = get_user_model()
    if User.objects.filter(email__iexact=invitation.email).exists():
        raise InvitationError("Esiste già un account con questa email.")
    user = User.objects.create_user(
        username=invitation.email,
        email=invitation.email,
        password=password,
        first_name=invitation.first_name,
        last_name=invitation.last_name,
    )
    apply_role(user, invitation.role, invitation.can_send_newsletter)
    invitation.accepted_at = timezone.now()
    invitation.accepted_user = user
    invitation.save(update_fields=["accepted_at", "accepted_user"])
    audit(invitation, "benedettine.utenti.invito_accettato", user, {})
    return user


def apply_role(user, role: str, can_send_newsletter: bool) -> None:
    groups = [Group.objects.get(name=GROUP_NAMES[Role(role)])]
    if role == Role.ADMIN:
        # L'amministratore gestisce anche i contenuti, salvo l'invio newsletter (permesso separato).
        groups.append(Group.objects.get(name=GROUP_NAMES[Role.MANAGER]))
    if can_send_newsletter:
        groups.append(Group.objects.get(name=NEWSLETTER_SENDER_GROUP))
    user.groups.set(groups)


@transaction.atomic
def revoke_invitation(invitation: Invitation, user):
    if invitation.is_usable:
        invitation.revoked_at = timezone.now()
        invitation.save(update_fields=["revoked_at"])
        audit(invitation, "benedettine.utenti.invito_revocato", user, {})
