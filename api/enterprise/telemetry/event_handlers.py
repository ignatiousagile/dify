"""Blinker signal handlers for enterprise telemetry.

Registered at import time via ``@signal.connect`` decorators.
Import must happen during ``ext_enterprise_telemetry.init_app()`` to ensure handlers fire.
"""

from __future__ import annotations

import logging

from enterprise.telemetry.entities import EnterpriseTelemetryCounter, EnterpriseTelemetrySpan
from events.app_event import app_was_created, app_was_deleted, app_was_updated
from events.feedback_event import feedback_was_created

logger = logging.getLogger(__name__)

# Export handlers to mark them as intentionally public (accessed via Blinker decorators)
__all__ = [
    "_handle_app_created",
    "_handle_app_deleted",
    "_handle_app_updated",
    "_handle_feedback_created",
]


@app_was_created.connect
def _handle_app_created(sender: object, **kwargs: object) -> None:
    from extensions.ext_enterprise_telemetry import get_enterprise_exporter

    exporter = get_enterprise_exporter()
    if not exporter:
        return
    exporter.export_span(
        EnterpriseTelemetrySpan.APP_CREATED,
        {
            "dify.app.id": getattr(sender, "id", None),
            "dify.tenant_id": getattr(sender, "tenant_id", None),
            "dify.app.mode": getattr(sender, "mode", None),
        },
    )
    exporter.increment_counter(
        EnterpriseTelemetryCounter.REQUESTS,
        1,
        {
            "type": "app.created",
            "tenant_id": getattr(sender, "tenant_id", ""),
        },
    )


@app_was_deleted.connect
def _handle_app_deleted(sender: object, **kwargs: object) -> None:
    from extensions.ext_enterprise_telemetry import get_enterprise_exporter

    exporter = get_enterprise_exporter()
    if not exporter:
        return
    exporter.export_span(
        EnterpriseTelemetrySpan.APP_DELETED,
        {
            "dify.app.id": getattr(sender, "id", None),
            "dify.tenant_id": getattr(sender, "tenant_id", None),
        },
    )
    exporter.increment_counter(
        EnterpriseTelemetryCounter.REQUESTS,
        1,
        {
            "type": "app.deleted",
            "tenant_id": getattr(sender, "tenant_id", ""),
        },
    )


@app_was_updated.connect
def _handle_app_updated(sender: object, **kwargs: object) -> None:
    from extensions.ext_enterprise_telemetry import get_enterprise_exporter

    exporter = get_enterprise_exporter()
    if not exporter:
        return
    exporter.export_span(
        EnterpriseTelemetrySpan.APP_UPDATED,
        {
            "dify.app.id": getattr(sender, "id", None),
            "dify.tenant_id": getattr(sender, "tenant_id", None),
        },
    )


@feedback_was_created.connect
def _handle_feedback_created(sender: object, **kwargs: object) -> None:
    from extensions.ext_enterprise_telemetry import get_enterprise_exporter

    exporter = get_enterprise_exporter()
    if not exporter:
        return

    include_content = exporter.include_content
    attrs: dict = {
        "dify.message.id": getattr(sender, "message_id", None),
        "dify.tenant_id": kwargs.get("tenant_id"),
        "dify.feedback.rating": getattr(sender, "rating", None),
        "dify.feedback.from_source": getattr(sender, "from_source", None),
    }
    if include_content:
        attrs["dify.feedback.content"] = getattr(sender, "content", None)

    exporter.export_span(EnterpriseTelemetrySpan.FEEDBACK_CREATED, attrs)
    exporter.increment_counter(
        EnterpriseTelemetryCounter.FEEDBACK,
        1,
        {
            "tenant_id": str(kwargs.get("tenant_id", "")),
            "app_id": str(getattr(sender, "app_id", "")),
            "rating": str(getattr(sender, "rating", "")),
        },
    )
