"""Stripe webhook handler for payment events."""
from fastapi import APIRouter, Request, HTTPException, status, Depends
from sqlalchemy.orm import Session
import stripe
import logging

from config import settings
from database import get_db
from models.database import Payment
from services.stripe_service import StripeService
from services.events import EventPublisher

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/webhook/stripe",
    status_code=status.HTTP_200_OK,
    summary="Stripe webhook handler",
    description="Handle Stripe webhook events for payment updates"
)
async def stripe_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Handle Stripe webhook events.

    This endpoint receives webhook events from Stripe to handle asynchronous
    payment status updates (e.g., payment succeeded, payment failed, etc.).

    Stripe will send a signature in the Stripe-Signature header that we use
    to verify the webhook authenticity.
    """
    if not settings.STRIPE_WEBHOOK_SECRET:
        logger.warning("STRIPE_WEBHOOK_SECRET not configured, webhook verification disabled")
        return {"status": "webhook secret not configured"}

    # Get raw request body
    payload = await request.body()
    signature = request.headers.get("stripe-signature")

    if not signature:
        logger.error("Missing Stripe signature header")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Stripe signature"
        )

    # Verify webhook signature
    try:
        event = StripeService.construct_webhook_event(
            payload=payload,
            signature=signature,
            webhook_secret=settings.STRIPE_WEBHOOK_SECRET
        )
    except ValueError as e:
        logger.error(f"Invalid webhook payload: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payload"
        )
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid webhook signature: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid signature"
        )

    logger.info(f"Received Stripe webhook event: {event.type}")

    # Handle different event types
    try:
        if event.type == "payment_intent.succeeded":
            await handle_payment_succeeded(event, db)
        elif event.type == "payment_intent.payment_failed":
            await handle_payment_failed(event, db)
        elif event.type == "charge.refunded":
            await handle_charge_refunded(event, db)
        else:
            logger.info(f"Unhandled event type: {event.type}")
    except Exception as e:
        logger.error(f"Error handling webhook event {event.type}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing webhook: {e}"
        )

    return {"status": "success"}


async def handle_payment_succeeded(event: stripe.Event, db: Session) -> None:
    """Handle payment_intent.succeeded event."""
    payment_intent = event.data.object

    logger.info(f"Payment succeeded: {payment_intent.id}")

    # Find payment in database
    payment = db.query(Payment).filter(
        Payment.stripe_payment_intent_id == payment_intent.id
    ).first()

    if payment:
        payment.status = "succeeded"
        db.commit()

        # Publish event
        try:
            event_publisher = EventPublisher()
            await event_publisher.publish_payment_succeeded(
                payment_id=payment.id,
                order_id=payment.order_id,
                amount=float(payment.amount)
            )
            event_publisher.close()
        except Exception as e:
            logger.error(f"Failed to publish payment.succeeded event: {e}")
    else:
        logger.warning(f"Payment not found for PaymentIntent: {payment_intent.id}")


async def handle_payment_failed(event: stripe.Event, db: Session) -> None:
    """Handle payment_intent.payment_failed event."""
    payment_intent = event.data.object

    logger.info(f"Payment failed: {payment_intent.id}")

    # Find payment in database
    payment = db.query(Payment).filter(
        Payment.stripe_payment_intent_id == payment_intent.id
    ).first()

    if payment:
        payment.status = "failed"
        payment.failure_reason = payment_intent.last_payment_error.get("message", "Unknown error")
        db.commit()

        # Publish event
        try:
            event_publisher = EventPublisher()
            await event_publisher.publish_payment_failed(
                payment_id=payment.id,
                order_id=payment.order_id,
                reason=payment.failure_reason
            )
            event_publisher.close()
        except Exception as e:
            logger.error(f"Failed to publish payment.failed event: {e}")
    else:
        logger.warning(f"Payment not found for PaymentIntent: {payment_intent.id}")


async def handle_charge_refunded(event: stripe.Event, db: Session) -> None:
    """Handle charge.refunded event."""
    charge = event.data.object
    payment_intent_id = charge.payment_intent

    logger.info(f"Charge refunded for PaymentIntent: {payment_intent_id}")

    # Find payment in database
    payment = db.query(Payment).filter(
        Payment.stripe_payment_intent_id == payment_intent_id
    ).first()

    if payment and payment.status != "refunded":
        payment.status = "refunded"
        db.commit()

        # Note: Refund record should already exist from the refund endpoint
        # This webhook confirms the refund was processed by Stripe
        logger.info(f"Payment {payment.id} marked as refunded")
    else:
        if not payment:
            logger.warning(f"Payment not found for PaymentIntent: {payment_intent_id}")
