"""Every e-mail PI 360 sends goes through ``send``: one branded HTML layout with a plain-text
twin, so mail clients that block HTML (and screen readers) still get the whole message and the
link. Callers pass words, not markup; everything is escaped by the template."""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

BRAND = "CAP-YEI Placement Intelligence 360"


def _text(*, greeting, paragraphs, button, link, note, footer) -> str:
    parts = [greeting, *paragraphs]
    if link:
        parts.append(f"{button}:\n{link}")
    if note:
        parts.append(note)
    parts.append(f"--\n{footer}")
    return "\n\n".join(p for p in parts if p)


def send(*, to, subject, greeting="Hello,", paragraphs=(), button="", link="", note="",
         footer="") -> int:  # fmt: skip
    """Send one message to one address. ``paragraphs`` are plain sentences; ``button``/``link``
    make the call to action; ``note`` is the small print under it (expiry, "ignore this if...")."""
    footer = footer or f"{BRAND}. You received this because of an action on your account."
    context = {
        "subject": subject, "greeting": greeting, "paragraphs": list(paragraphs),
        "button": button, "link": link, "note": note, "footer": footer, "brand": BRAND,
        "site": settings.FRONTEND_URL.rstrip("/"),
    }  # fmt: skip
    msg = EmailMultiAlternatives(
        subject=subject,
        body=_text(
            greeting=greeting,
            paragraphs=paragraphs,
            button=button,
            link=link,
            note=note,
            footer=footer,
        ),  # fmt: skip
        to=[to],
    )
    msg.attach_alternative(render_to_string("email/base.html", context), "text/html")
    return msg.send()
