from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from .services import confirm_subscription, subscriber_from_unsubscribe_token, unsubscribe


def confirm(request, token):
    subscriber = confirm_subscription(token)
    return render(request, "newsletter/confirm_result.html", {"ok": subscriber is not None}, status=200 if subscriber else 400)


@csrf_exempt  # Il token personale autorizza l'azione; serve anche al «one-click» dei client di posta (RFC 8058).
def unsubscribe_view(request, token):
    subscriber = subscriber_from_unsubscribe_token(token)
    if subscriber is None:
        return render(request, "newsletter/unsubscribe.html", {"invalid": True}, status=400)
    done = False
    if request.method == "POST":
        unsubscribe(subscriber, source="link nell'email" if request.POST.get("List-Unsubscribe") != "One-Click" else "one-click del client di posta")
        done = True
    return render(request, "newsletter/unsubscribe.html", {"done": done, "email": subscriber.email})
