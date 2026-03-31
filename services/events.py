"""RabbitMQ event publisher for payment events."""
import pika
import json
from typing import Any, Dict
from uuid import UUID
import logging

from config import settings

logger = logging.getLogger(__name__)


class EventPublisher:
    """Publisher for payment-related events to RabbitMQ."""

    def __init__(self):
        """Initialize RabbitMQ connection."""
        self.connection = None
        self.channel = None
        self.exchange = settings.RABBITMQ_EXCHANGE
        self._connect()

    def _connect(self) -> None:
        """Establish connection to RabbitMQ."""
        try:
            parameters = pika.URLParameters(settings.RABBITMQ_URL)
            self.connection = pika.BlockingConnection(parameters)
            self.channel = self.connection.channel()

            # Declare exchange
            self.channel.exchange_declare(
                exchange=self.exchange,
                exchange_type="topic",
                durable=True
            )

            logger.info(f"Connected to RabbitMQ: {settings.RABBITMQ_URL}")
        except Exception as e:
            logger.error(f"Failed to connect to RabbitMQ: {e}")
            self.connection = None
            self.channel = None

    def _publish(self, routing_key: str, message: Dict[str, Any]) -> None:
        """
        Publish a message to RabbitMQ.

        Args:
            routing_key: Routing key for the message
            message: Message payload (will be JSON-encoded)
        """
        if not self.channel:
            logger.warning("RabbitMQ channel not available, skipping event publish")
            return

        try:
            self.channel.basic_publish(
                exchange=self.exchange,
                routing_key=routing_key,
                body=json.dumps(message, default=str),
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Make message persistent
                    content_type="application/json"
                )
            )
            logger.info(f"Published event: {routing_key}")
        except Exception as e:
            logger.error(f"Failed to publish event {routing_key}: {e}")
            # Try to reconnect
            self._connect()

    async def publish_payment_succeeded(
        self,
        payment_id: UUID,
        order_id: UUID,
        amount: float
    ) -> None:
        """
        Publish payment.succeeded event.

        Args:
            payment_id: Payment UUID
            order_id: Order UUID
            amount: Payment amount
        """
        message = {
            "event": "payment.succeeded",
            "payment_id": str(payment_id),
            "order_id": str(order_id),
            "amount": amount
        }
        self._publish("payment.succeeded", message)

    async def publish_payment_failed(
        self,
        payment_id: UUID,
        order_id: UUID,
        reason: str
    ) -> None:
        """
        Publish payment.failed event.

        Args:
            payment_id: Payment UUID
            order_id: Order UUID
            reason: Failure reason
        """
        message = {
            "event": "payment.failed",
            "payment_id": str(payment_id),
            "order_id": str(order_id),
            "reason": reason
        }
        self._publish("payment.failed", message)

    async def publish_payment_refunded(
        self,
        payment_id: UUID,
        order_id: UUID,
        amount: float
    ) -> None:
        """
        Publish payment.refunded event.

        Args:
            payment_id: Payment UUID
            order_id: Order UUID
            amount: Refund amount
        """
        message = {
            "event": "payment.refunded",
            "payment_id": str(payment_id),
            "order_id": str(order_id),
            "amount": amount
        }
        self._publish("payment.refunded", message)

    def close(self) -> None:
        """Close RabbitMQ connection."""
        if self.connection and not self.connection.is_closed:
            try:
                self.connection.close()
                logger.info("RabbitMQ connection closed")
            except Exception as e:
                logger.error(f"Error closing RabbitMQ connection: {e}")
