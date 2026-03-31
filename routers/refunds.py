"""Refund endpoints for processing payment refunds."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID
import logging

from database import get_db
from models.schemas import RefundRequest, RefundResponse, ErrorResponse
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
    "/{payment_id}/refund",
    response_model=RefundResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        500: {"model": ErrorResponse}
    },
    summary="Refund a payment",
    description="Process a full or partial refund for a payment (admin only)"
)
async def refund_payment(
    payment_id: UUID,
    refund_request: RefundRequest,
    payment_service: PaymentService = Depends(get_payment_service)
) -> RefundResponse:
    """
    Process a refund for a payment.

    - **payment_id**: UUID of the payment to refund
    - **amount**: Amount to refund (optional, defaults to full refund)
    - **reason**: Reason for the refund

    Returns the created refund with Stripe refund ID and status.
    """
    try:
        refund = await payment_service.process_refund(payment_id, refund_request)
        logger.info(f"Refund processed successfully: {refund.id}")
        return refund
    except ValueError as e:
        logger.error(f"Invalid refund request: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Refund processing failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get(
    "/{payment_id}/refunds",
    response_model=List[RefundResponse],
    summary="List refunds for a payment",
    description="Get all refunds associated with a payment"
)
def get_refunds(
    payment_id: UUID,
    payment_service: PaymentService = Depends(get_payment_service)
) -> List[RefundResponse]:
    """
    List all refunds for a payment.

    - **payment_id**: UUID of the payment

    Returns a list of all refunds associated with the payment.
    """
    refunds = payment_service.get_refunds(payment_id)
    return refunds
