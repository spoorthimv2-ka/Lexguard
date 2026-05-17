"""
RabbitMQ publisher module using aio-pika.

Provides ``declare_queue`` and ``publish_message`` for pushing
document processing jobs onto the ``lexguard_documents`` queue.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

import aio_pika
from aio_pika import DeliveryMode, Message

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_connection: Optional[aio_pika.abc.AbstractRobustConnection] = None
_channel: Optional[aio_pika.abc.AbstractChannel] = None


async def _get_connection() -> aio_pika.abc.AbstractRobustConnection:
    """Return a cached robust AMQP connection, creating one if needed.

    Returns:
        An aio-pika robust connection to RabbitMQ.

    Raises:
        ConnectionError: If RabbitMQ is unreachable.
    """
    global _connection
    if _connection is None or _connection.is_closed:
        try:
            _connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
            logger.info("Connected to RabbitMQ at %s", settings.RABBITMQ_URL)
        except Exception as exc:
            logger.error("Failed to connect to RabbitMQ: %s", exc)
            raise ConnectionError(f"RabbitMQ connection failed: {exc}") from exc
    return _connection


async def _get_channel() -> aio_pika.abc.AbstractChannel:
    """Return a cached AMQP channel, creating one if needed.

    Returns:
        An aio-pika channel.
    """
    global _channel
    if _channel is None or _channel.is_closed:
        conn = await _get_connection()
        _channel = await conn.channel()
        await _channel.set_qos(prefetch_count=10)
        logger.info("Opened RabbitMQ channel")
    return _channel


async def declare_queue(queue_name: Optional[str] = None) -> aio_pika.abc.AbstractQueue:
    """Declare (create if absent) a durable queue on RabbitMQ.

    Args:
        queue_name: Name of the queue; defaults to ``RABBITMQ_QUEUE`` setting.

    Returns:
        The declared aio-pika queue object.
    """
    if queue_name is None:
        queue_name = settings.RABBITMQ_QUEUE

    channel = await _get_channel()
    queue = await channel.declare_queue(queue_name, durable=True)
    logger.info("Declared queue '%s' (durable=True)", queue_name)
    return queue


async def publish_message(
    body: Dict[str, Any],
    queue_name: Optional[str] = None,
    priority: int = 0,
) -> None:
    """Publish a JSON message to the specified RabbitMQ queue.

    The message is sent with persistent delivery mode so it
    survives broker restarts.

    Args:
        body: Dictionary payload to serialise as JSON.
        queue_name: Target queue; defaults to ``RABBITMQ_QUEUE`` setting.
        priority: AMQP message priority (0-9).

    Raises:
        ConnectionError: If publishing fails.
    """
    if queue_name is None:
        queue_name = settings.RABBITMQ_QUEUE

    try:
        channel = await _get_channel()

        await channel.declare_queue(queue_name, durable=True)

        message = Message(
            body=json.dumps(body).encode("utf-8"),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            priority=priority,
        )

        await channel.default_exchange.publish(
            message,
            routing_key=queue_name,
        )
        logger.info("Published message to queue '%s': %s", queue_name, body)
    except Exception as exc:
        logger.error("Failed to publish message to '%s': %s", queue_name, exc)
        raise ConnectionError(f"RabbitMQ publish failed: {exc}") from exc


async def close_rabbitmq() -> None:
    """Gracefully close the RabbitMQ connection and channel.

    Safe to call multiple times; no-ops if already closed.
    """
    global _connection, _channel
    try:
        if _channel and not _channel.is_closed:
            await _channel.close()
            _channel = None
        if _connection and not _connection.is_closed:
            await _connection.close()
            _connection = None
        logger.info("RabbitMQ connection closed")
    except Exception as exc:
        logger.warning("Error closing RabbitMQ: %s", exc)
