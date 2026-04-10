"""Pydantic schemas for request/response validation."""
from pydantic import BaseModel, Field, UUID4
from typing import Optional, List
from decimal import Decimal
from datetime import datetime
from uuid import UUID


class ChargeRequest(BaseModel):
    """Request to charge a payment."""

    order_id: UUID4
    user_id: UUID4
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    payment_method_id: str = Field(..., min_length=1, description="Stripe payment method ID")

    class Config:
        json_schema_extra = {
            "example": {
                "order_id": "550e8400-e29b-41d4-a716-446655440000",
                "user_id": "660e8400-e29b-41d4-a716-446655440001",
                "amount": "99.99",
                "currency": "USD",
                "payment_method_id": "pm_1234567890abcdef"
            }
        }


class PaymentResponse(BaseModel):
    """Payment details response."""

    id: UUID4
    order_id: UUID4
    user_id: UUID4
    stripe_payment_intent_id: str
    amount: Decimal
    currency: str
    status: str
    failure_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": "770e8400-e29b-41d4-a716-446655440002",
                "order_id": "550e8400-e29b-41d4-a716-446655440000",
                "user_id": "660e8400-e29b-41d4-a716-446655440001",
                "stripe_payment_intent_id": "pi_1234567890abcdef",
                "amount": "99.99",
                "currency": "USD",
                "status": "succeeded",
                "failure_reason": None,
                "created_at": "2026-03-31T10:00:00Z",
                "updated_at": "2026-03-31T10:00:00Z"
            }
        }


class RefundRequest(BaseModel):
    """Request to reverse a payment transaction."""

    transaction_ref: UUID = Field(..., description="UUID of the payment to reverse")
    reversal_amount_cents: Optional[int] = Field(None, gt=0, description="Amount to reverse in cents (None = full reversal)")
    reversal_notes: str = Field(..., min_length=1, max_length=500, description="Notes explaining the reversal")

    class Config:
        json_schema_extra = {
            "example": {
                "transaction_ref": "123e4567-e89b-12d3-a456-426614174000",
                "reversal_amount_cents": 9999,
                "reversal_notes": "Customer requested refund due to product defect"
            }
        }


class RefundResponse(BaseModel):
    """Refund details response."""

    id: UUID4
    payment_id: UUID4
    stripe_refund_id: str
    amount: Decimal
    reason: Optional[str] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": "880e8400-e29b-41d4-a716-446655440003",
                "payment_id": "770e8400-e29b-41d4-a716-446655440002",
                "stripe_refund_id": "re_1234567890abcdef",
                "amount": "99.99",
                "reason": "Customer requested refund",
                "status": "succeeded",
                "created_at": "2026-03-31T11:00:00Z"
            }
        }


class PaymentWithRefunds(PaymentResponse):
    """Payment response including refunds."""

    refunds: List[RefundResponse] = []


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    service: str
    timestamp: datetime
    database: str
    stripe: str

    class Config:
        json_schema_extra = {
            "example": {
                "status": "healthy",
                "service": "payment-service",
                "timestamp": "2026-03-31T10:00:00Z",
                "database": "connected",
                "stripe": "configured"
            }
        }


class ErrorResponse(BaseModel):
    """Error response."""

    error: str
    detail: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "error": "Payment failed",
                "detail": "Insufficient funds"
            }
        }
