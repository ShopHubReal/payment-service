"""Payment endpoints for charge and retrieval operations."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID
import logging

from database import get_db
from models.schemas import ChargeRequest, PaymentResponse, ErrorResponse
from services.payment_service import PaymentService
from services.events import EventPublisher

logger = logging.getLogger(__name__)

router = APIRouter()


def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    """Dependency to get payment service instance."""
    try:
        event_publisher = EventPublisher()
    except Exception as e:
        logger.warning(f"Could not initialize event publisher: {e}")
        event_publisher = None

    return PaymentService(db=db, event_publisher=event_publisher)


@router.post(
    "/charge",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        500: {"model": ErrorResponse}
    },
    summary="Process a payment",
    description="Create and confirm a payment through Stripe"
)
async def charge_payment(
    charge_request: ChargeRequest,
    payment_service: PaymentService = Depends(get_payment_service)
) -> PaymentResponse:
    """
    Process a payment charge.

    - **order_id**: UUID of the order being paid for
    - **user_id**: UUID of the user making the payment
    - **amount**: Payment amount (decimal with 2 places)
    - **currency**: Three-letter currency code (e.g., USD)
    - **payment_method_id**: Stripe payment method ID

    Returns the created payment with Stripe PaymentIntent ID and status.
    """
    try:
        payment = await payment_service.process_charge(charge_request)
        logger.info(f"Payment charged successfully: {payment.id}")
        return payment
    except Exception as e:
        logger.error(f"Payment charge failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get payment by ID",
    description="Retrieve payment details by payment ID"
)
def get_payment(
    payment_id: UUID,
    payment_service: PaymentService = Depends(get_payment_service)
) -> PaymentResponse:
    """
    Retrieve payment details by ID.

    - **payment_id**: UUID of the payment to retrieve

    Returns payment details including status, amount, and Stripe information.
    """
    payment = payment_service.get_payment(payment_id)
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Payment {payment_id} not found"
        )
    return payment


@router.get(
    "/order/{order_id}",
    response_model=PaymentResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get payment by order ID",
    description="Retrieve payment details by order ID"
)
def get_payment_by_order(
    order_id: UUID,
    payment_service: PaymentService = Depends(get_payment_service)
) -> PaymentResponse:
    """
    Retrieve payment details by order ID.

    - **order_id**: UUID of the order

    Returns payment details for the specified order.
    """
    payment = payment_service.get_payment_by_order(order_id)
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Payment for order {order_id} not found"
        )
    return payment
