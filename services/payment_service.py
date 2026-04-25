"""Business logic for payment operations."""
from sqlalchemy.orm import Session
from typing import Optional, List
from decimal import Decimal
from uuid import UUID
import logging

from models.database import Payment, Refund
from models.schemas import ChargeRequest, PaymentResponse, RefundRequest, RefundResponse
from services.stripe_service import StripeService
from services.events import EventPublisher

logger = logging.getLogger(__name__)


class PaymentService:
    """Service for payment business logic."""

    def __init__(self, db: Session, event_publisher: Optional[EventPublisher] = None):
        """
        Initialize payment service.

        Args:
            db: Database session
            event_publisher: Event publisher for RabbitMQ (optional)
        """
        self.db = db
        self.event_publisher = event_publisher
        self.stripe_service = StripeService()

    async def process_charge(self, charge_request: ChargeRequest) -> PaymentResponse:
        """
        Process a payment charge through Stripe.

        Args:
            charge_request: Payment charge details

        Returns:
            Payment response with details

        Raises:
            Exception: If payment processing fails
        """
        logger.info(f"Processing charge for order {charge_request.order_id}")

        # Create Stripe PaymentIntent
        try:
            payment_intent = await self.stripe_service.create_payment_intent(
                amount=charge_request.amount,
                currency=charge_request.currency,
                payment_method_id=charge_request.payment_method_id,
                metadata={
                    "order_id": str(charge_request.order_id),
                    "user_id": str(charge_request.user_id)
                }
            )
        except Exception as e:
            logger.error(f"Stripe payment failed: {e}")

            # Create failed payment record
            payment = Payment(
                order_id=charge_request.order_id,
                user_id=charge_request.user_id,
                stripe_payment_intent_id=f"failed_{charge_request.order_id}",
                amount=charge_request.amount,
                currency=charge_request.currency,
                status="failed",
                failure_reason=str(e)
            )
            self.db.add(payment)
            self.db.commit()
            self.db.refresh(payment)

            # Publish payment failed event
            if self.event_publisher:
                await self.event_publisher.publish_payment_failed(
                    payment_id=payment.id,
                    order_id=payment.order_id,
                    reason=str(e)
                )

            raise Exception(f"Payment failed: {e}")

        # Determine status from Stripe response
        status = "succeeded" if payment_intent.status == "succeeded" else "pending"

        # Store payment record with enhanced database connection handling
        try:
            payment = Payment(
                order_id=charge_request.order_id,
                user_id=charge_request.user_id,
                stripe_payment_intent_id=payment_intent.id,
                amount=charge_request.amount,
                currency=charge_request.currency,
                status=status,
                failure_reason=None
            )
            self.db.add(payment)
            self.db.commit()
            self.db.refresh(payment)
        except Exception as db_error:
            logger.error(f"Database operation failed during payment storage: {db_error}")

            # Enhanced error handling for connection pool issues
            error_str = str(db_error).lower()
            if any(keyword in error_str for keyword in ["connection pool", "timeout", "circuit breaker"]):
                logger.critical(
                    f"Payment {payment_intent.id} succeeded in Stripe but could not be stored. "
                    f"Error: {db_error}. Manual reconciliation may be required."
                )
                # In production, this would trigger an alert for manual reconciliation
                raise Exception(
                    f"Payment succeeded in Stripe but database storage failed. "
                    f"Order ID: {charge_request.order_id}. Please contact support."
                )

            raise Exception(f"Payment processing incomplete due to database error: {db_error}")

        logger.info(f"Payment {payment.id} created with status {status}")

        # Publish payment succeeded event
        if status == "succeeded" and self.event_publisher:
            await self.event_publisher.publish_payment_succeeded(
                payment_id=payment.id,
                order_id=payment.order_id,
                amount=float(payment.amount)
            )

        return PaymentResponse.model_validate(payment)

    def get_payment(self, payment_id: UUID) -> Optional[PaymentResponse]:
        """
        Retrieve payment by ID.

        Args:
            payment_id: Payment UUID

        Returns:
            Payment response or None if not found
        """
        payment = self.db.query(Payment).filter(Payment.id == payment_id).first()
        if payment:
            return PaymentResponse.model_validate(payment)
        return None

    def get_payment_by_order(self, order_id: UUID) -> Optional[PaymentResponse]:
        """
        Retrieve payment by order ID.

        Args:
            order_id: Order UUID

        Returns:
            Payment response or None if not found
        """
        payment = self.db.query(Payment).filter(Payment.order_id == order_id).first()
        if payment:
            return PaymentResponse.model_validate(payment)
        return None

    async def process_refund(
        self,
        payment_id: UUID,
        refund_request: RefundRequest
    ) -> RefundResponse:
        """
        Process a payment reversal.

        Args:
            payment_id: Payment UUID to reverse (from transaction_ref in request)
            refund_request: Reversal details

        Returns:
            Refund response

        Raises:
            ValueError: If payment not found or already refunded
            Exception: If reversal processing fails
        """
        # Get payment from transaction_ref
        payment = self.db.query(Payment).filter(Payment.id == payment_id).first()
        if not payment:
            raise ValueError(f"Payment {payment_id} not found")

        if payment.status == "refunded":
            raise ValueError("Payment already refunded")

        if payment.status != "succeeded":
            raise ValueError(f"Cannot refund payment with status {payment.status}")

        # Determine refund amount from cents
        if refund_request.reversal_amount_cents:
            from decimal import Decimal
            refund_amount = Decimal(refund_request.reversal_amount_cents) / 100
        else:
            refund_amount = payment.amount

        logger.info(f"Processing payment reversal for {payment_id}, amount={refund_amount}")

        # Create Stripe refund
        try:
            stripe_refund = await self.stripe_service.create_refund(
                payment_intent_id=payment.stripe_payment_intent_id,
                amount=refund_amount,
                reason=refund_request.reversal_notes
            )
        except Exception as e:
            logger.error(f"Stripe reversal failed: {e}")
            raise Exception(f"Payment reversal failed: {e}")

        # Store refund record
        refund = Refund(
            payment_id=payment_id,
            stripe_refund_id=stripe_refund.id,
            amount=refund_amount,
            reason=refund_request.reversal_notes,
            status="succeeded" if stripe_refund.status == "succeeded" else "pending"
        )
        self.db.add(refund)

        # Update payment status
        payment.status = "refunded"
        self.db.commit()
        self.db.refresh(refund)

        logger.info(f"Payment reversal {refund.id} created successfully")

        # Publish payment refunded event
        if self.event_publisher:
            await self.event_publisher.publish_payment_refunded(
                payment_id=payment.id,
                order_id=payment.order_id,
                amount=float(refund_amount)
            )

        return RefundResponse.model_validate(refund)

    def get_refunds(self, payment_id: UUID) -> List[RefundResponse]:
        """
        Get all refunds for a payment.

        Args:
            payment_id: Payment UUID

        Returns:
            List of refund responses
        """
        refunds = self.db.query(Refund).filter(Refund.payment_id == payment_id).all()
        return [RefundResponse.model_validate(r) for r in refunds]
