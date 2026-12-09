"""Registry adaptor pengiriman. Tambah channel baru cukup di sini."""

from __future__ import annotations

from .base import BaseSender, SenderError

DEFAULT_SENDER = "slack_webhook"


def _registry() -> dict[str, type[BaseSender]]:
    from .slack_user import SlackUserSender
    from .slack_webhook import SlackWebhookSender
    from .whatsapp import WhatsAppSender

    return {
        SlackWebhookSender.name: SlackWebhookSender,
        SlackUserSender.name: SlackUserSender,
        WhatsAppSender.name: WhatsAppSender,
    }


def available_senders() -> list[str]:
    return sorted(_registry())


def get_sender(name: str | None) -> BaseSender:
    key = (name or DEFAULT_SENDER).strip().lower()
    registry = _registry()
    if key not in registry:
        raise SenderError(
            f"Sender '{key}' tidak dikenal. Pilihan: {', '.join(sorted(registry))}"
        )
    return registry[key]()


__all__ = ["BaseSender", "SenderError", "DEFAULT_SENDER", "available_senders", "get_sender"]
