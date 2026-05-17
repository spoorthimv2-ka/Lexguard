"""
Celery application factory for LexGuard document processing.

Configured with RabbitMQ as the message broker and Redis as
the result backend. Start the worker via:

    celery -A app.workers.celery_app worker --loglevel=info
"""

from __future__ import annotations

from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "lexguard_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_hijack_root_logger=False,
    task_default_queue=settings.RABBITMQ_QUEUE,
    task_routes={
        "app.workers.tasks.process_document": {"queue": settings.RABBITMQ_QUEUE},
        "app.workers.tasks.run_inference": {"queue": settings.RABBITMQ_QUEUE},
    },
)

celery_app.autodiscover_tasks(["app.workers", "app.workers.inference"])
