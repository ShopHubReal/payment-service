"""Stripe API integration service."""
import stripe
from typing import Dict, Any, Optional
from decimal import Decimal
import logging

from config import settings

logger = logging.getLogger(__name__)

# Configure Stripe
stripe.api_key = settings.STRIPE_SECRET_KEY


class StripeService:
    """Wrapper for Stripe SDK operations."""

    @staticmethod
    async def create_payment_intent(
        amount: Decimal,
        currency: str,
        payment_method_id: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> stripe.PaymentIntent:
        """
        Create and confirm a Stripe PaymentIntent.

        Args:
            amount: Payment amount in the currency's smallest unit (e.g., cents)
            currency: Three-letter currency code (e.g., "USD")
            payment_method_id: Stripe payment method ID
            metadata: Additional metadata to attach to the payment

        Returns:
            Confirmed Stripe PaymentIntent object

        Raises:
            stripe.error.StripeError: If payment fails
        """
        try:
            # Convert Decimal to cents (integer)
            amount_cents = int(amount * 100)

            logger.info(
                f"Creating PaymentIntent: amount={amount_cents} {currency}, "
                f"payment_method={payment_method_id}"
            )

            # Create payment intent
            payment_intent = stripe.PaymentIntent.create(
                amount=amount_cents,
                currency=currency.lower(),
                payment_method=payment_method_id,
                confirm=True,
                metadata=metadata or {},
                automatic_payment_methods={
                    "enabled": True,
                    "allow_redirects": "never"
                }
            )

            logger.info(f"PaymentIntent created: {payment_intent.id}, status={payment_intent.status}")
            return payment_intent

        except stripe.error.CardError as e:
            # Card was declined
            logger.error(f"Card declined: {e.user_message}")
            raise
        except stripe.error.InvalidRequestError as e:
            # Invalid parameters
            logger.error(f"Invalid request to Stripe: {e}")
            raise
        except stripe.error.AuthenticationError as e:
            # Authentication failed
            logger.error(f"Stripe authentication failed: {e}")
            raise
        except stripe.error.APIConnectionError as e:
            # Network error
            logger.error(f"Network error communicating with Stripe: {e}")
            raise
        except stripe.error.StripeError as e:
            # Generic Stripe error
            logger.error(f"Stripe error: {e}")
            raise
        except Exception as e:
            # Something else went wrong
            logger.error(f"Unexpected error creating payment intent: {e}")
            raise

    @staticmethod
    async def create_refund(
        payment_intent_id: str,
        amount: Optional[Decimal] = None,
        reason: Optional[str] = None
    ) -> stripe.Refund:
        """
        Create a refund for a payment.

        Args:
            payment_intent_id: Stripe PaymentIntent ID to refund
            amount: Amount to refund (None = full refund)
            reason: Reason for refund

        Returns:
            Stripe Refund object

        Raises:
            stripe.error.StripeError: If refund fails
        """
        try:
            refund_params = {
                "payment_intent": payment_intent_id,
            }

            if amount is not None:
                # Convert Decimal to cents
                refund_params["amount"] = int(amount * 100)

            if reason:
                refund_params["metadata"] = {"reason": reason}

            logger.info(f"Creating refund for PaymentIntent: {payment_intent_id}, amount={amount}")

            refund = stripe.Refund.create(**refund_params)

            logger.info(f"Refund created: {refund.id}, status={refund.status}")
            return refund

        except stripe.error.InvalidRequestError as e:
            logger.error(f"Invalid refund request: {e}")
            raise
        except stripe.error.StripeError as e:
            logger.error(f"Stripe refund error: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error creating refund: {e}")
            raise

    @staticmethod
    async def retrieve_payment_intent(payment_intent_id: str) -> stripe.PaymentIntent:
        """
        Retrieve a PaymentIntent from Stripe.

        Args:
            payment_intent_id: Stripe PaymentIntent ID

        Returns:
            Stripe PaymentIntent object
        """
        try:
            return stripe.PaymentIntent.retrieve(payment_intent_id)
        except stripe.error.StripeError as e:
            logger.error(f"Error retrieving PaymentIntent {payment_intent_id}: {e}")
            raise

    @staticmethod
    def construct_webhook_event(
        payload: bytes,
        signature: str,
        webhook_secret: str
    ) -> stripe.Event:
        """
        Verify and construct a Stripe webhook event.

        Args:
            payload: Raw request body
            signature: Stripe signature header
            webhook_secret: Webhook signing secret

        Returns:
            Verified Stripe Event object

        Raises:
            stripe.error.SignatureVerificationError: If signature is invalid
        """
        try:
            event = stripe.Webhook.construct_event(
                payload, signature, webhook_secret
            )
            return event
        except ValueError as e:
            logger.error(f"Invalid webhook payload: {e}")
            raise
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid webhook signature: {e}")
            raise
