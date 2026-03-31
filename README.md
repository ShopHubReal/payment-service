# Payment Service

FastAPI microservice for processing payments via Stripe for the ShopHub marketplace platform.

## Overview

The Payment Service handles all payment processing operations for ShopHub, including:
- Processing payment charges through Stripe
- Managing payment records and status
- Processing refunds (full and partial)
- Handling Stripe webhook events
- Publishing payment events to RabbitMQ

## Architecture

**Tech Stack:**
- **Framework**: FastAPI 0.109
- **Database**: PostgreSQL (payments_db)
- **Payment Gateway**: Stripe SDK
- **Message Queue**: RabbitMQ (pika)
- **HTTP Client**: httpx
- **Python**: 3.11+

**Port**: 8005

## Features

### Payment Processing
- Create and confirm Stripe PaymentIntents
- Store payment records with transaction history
- Track payment status (pending, succeeded, failed, refunded)
- Handle payment failures with detailed error logging

### Refunds
- Full and partial refund support
- Refund tracking and history
- Stripe refund API integration

### Webhooks
- Stripe webhook event handling
- Signature verification for security
- Asynchronous payment status updates

### Event Publishing
- Publish payment.succeeded events
- Publish payment.failed events
- Publish payment.refunded events
- RabbitMQ topic exchange integration

## Database Schema

### payments table
```sql
CREATE TABLE payments (
    id UUID PRIMARY KEY,
    order_id UUID NOT NULL,
    user_id UUID NOT NULL,
    stripe_payment_intent_id VARCHAR(255) UNIQUE NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    status VARCHAR(20) DEFAULT 'pending',
    failure_reason TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
```

### refunds table
```sql
CREATE TABLE refunds (
    id UUID PRIMARY KEY,
    payment_id UUID REFERENCES payments(id),
    stripe_refund_id VARCHAR(255) UNIQUE NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    reason TEXT,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW()
);
```

## API Endpoints

### Payments
- `POST /api/payments/charge` - Process a payment
- `GET /api/payments/{payment_id}` - Get payment details
- `GET /api/payments/order/{order_id}` - Get payment by order ID

### Refunds
- `POST /api/payments/{payment_id}/refund` - Issue a refund (admin)
- `GET /api/payments/{payment_id}/refunds` - List refunds for a payment

### Webhooks
- `POST /api/payments/webhook/stripe` - Stripe webhook handler

### Health
- `GET /health` - Service health check

## Configuration

### Environment Variables

```bash
# Service
SERVICE_NAME=payment-service
SERVICE_PORT=8005
DEBUG=false
LOG_LEVEL=INFO

# Database
DATABASE_URL=postgresql://user:pass@host:5432/payments_db

# Stripe
STRIPE_SECRET_KEY=sk_test_... (or sk_live_... for production)
STRIPE_WEBHOOK_SECRET=whsec_... (for webhook signature verification)

# RabbitMQ
RABBITMQ_URL=amqp://user:pass@host:5672/
RABBITMQ_EXCHANGE=payments

# Auth Service
AUTH_SERVICE_URL=http://auth-service:8006
```

### .env file
Create a `.env` file in the root directory:
```bash
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/payments_db
STRIPE_SECRET_KEY=sk_test_your_key_here
STRIPE_WEBHOOK_SECRET=whsec_your_webhook_secret
RABBITMQ_URL=amqp://guest:guest@localhost:5672/
```

## Installation

### Local Development

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up environment variables (create .env file)

3. Initialize database:
```bash
# The application will create tables automatically on startup
python main.py
```

4. Run the service:
```bash
# Development mode with auto-reload
uvicorn main:app --reload --port 8005

# Or run directly
python main.py
```

### Docker

Build and run with Docker:
```bash
# Build image
docker build -t payment-service:latest .

# Run container
docker run -d \
  --name payment-service \
  -p 8005:8005 \
  -e DATABASE_URL=postgresql://... \
  -e STRIPE_SECRET_KEY=sk_test_... \
  -e RABBITMQ_URL=amqp://... \
  payment-service:latest
```

### Docker Compose

```yaml
version: '3.8'

services:
  payment-service:
    build: .
    ports:
      - "8005:8005"
    environment:
      DATABASE_URL: postgresql://postgres:postgres@db:5432/payments_db
      STRIPE_SECRET_KEY: sk_test_your_key
      RABBITMQ_URL: amqp://rabbitmq:5672/
    depends_on:
      - db
      - rabbitmq

  db:
    image: postgres:15
    environment:
      POSTGRES_DB: payments_db
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    volumes:
      - payment_db_data:/var/lib/postgresql/data

  rabbitmq:
    image: rabbitmq:3-management
    ports:
      - "5672:5672"
      - "15672:15672"

volumes:
  payment_db_data:
```

## Usage Examples

### Process a Payment

```bash
curl -X POST http://localhost:8005/api/payments/charge \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "550e8400-e29b-41d4-a716-446655440000",
    "user_id": "660e8400-e29b-41d4-a716-446655440001",
    "amount": "99.99",
    "currency": "USD",
    "payment_method_id": "pm_card_visa"
  }'
```

### Get Payment Details

```bash
curl http://localhost:8005/api/payments/770e8400-e29b-41d4-a716-446655440002
```

### Issue a Refund

```bash
curl -X POST http://localhost:8005/api/payments/770e8400-e29b-41d4-a716-446655440002/refund \
  -H "Content-Type: application/json" \
  -d '{
    "amount": "99.99",
    "reason": "Customer requested refund"
  }'
```

## Stripe Configuration

### Test Mode
Use Stripe test mode for development:
- Test API keys start with `sk_test_`
- Use test card numbers (e.g., 4242 4242 4242 4242)
- Webhook endpoint: Use Stripe CLI or ngrok for local testing

### Webhook Setup
1. Go to Stripe Dashboard > Developers > Webhooks
2. Add endpoint: `https://your-domain.com/api/payments/webhook/stripe`
3. Select events: `payment_intent.succeeded`, `payment_intent.payment_failed`, `charge.refunded`
4. Copy webhook signing secret to `STRIPE_WEBHOOK_SECRET` env var

### Local Webhook Testing
Use Stripe CLI:
```bash
stripe listen --forward-to localhost:8005/api/payments/webhook/stripe
```

## Event Publishing

The service publishes the following events to RabbitMQ:

### payment.succeeded
Published when a payment is successfully processed.
```json
{
  "event": "payment.succeeded",
  "payment_id": "uuid",
  "order_id": "uuid",
  "amount": 99.99
}
```

### payment.failed
Published when a payment fails.
```json
{
  "event": "payment.failed",
  "payment_id": "uuid",
  "order_id": "uuid",
  "reason": "Insufficient funds"
}
```

### payment.refunded
Published when a refund is processed.
```json
{
  "event": "payment.refunded",
  "payment_id": "uuid",
  "order_id": "uuid",
  "amount": 99.99
}
```

## Error Handling

The service implements comprehensive error handling:
- Stripe API errors are caught and logged with details
- Database errors trigger rollback and return appropriate HTTP status
- Payment failures are recorded in the database
- Failed event publishing is logged but doesn't block operations

## Security

- **Stripe Keys**: Never commit API keys to version control
- **Webhook Verification**: All webhooks are verified using Stripe signatures
- **Environment Variables**: All sensitive configuration via env vars
- **Input Validation**: Pydantic models validate all inputs
- **SQL Injection**: SQLAlchemy ORM prevents SQL injection
- **PCI Compliance**: No card data stored, only Stripe token references

## Testing

### Unit Tests
```bash
pytest tests/test_services.py
```

### Integration Tests
```bash
pytest tests/test_routes.py
```

### Manual Testing with Swagger UI
Open http://localhost:8005/docs for interactive API documentation

## Monitoring

### Health Check
```bash
curl http://localhost:8005/health
```

Expected response:
```json
{
  "status": "healthy",
  "service": "payment-service",
  "timestamp": "2026-03-31T10:00:00Z",
  "database": "connected",
  "stripe": "configured"
}
```

### Logging
All operations are logged with appropriate levels:
- INFO: Normal operations, payment processing
- WARNING: Non-critical issues, event publish failures
- ERROR: Critical failures, Stripe errors, database errors

## Dependencies

Key dependencies:
- **FastAPI**: Web framework
- **SQLAlchemy**: ORM for database operations
- **Stripe**: Payment processing SDK
- **pika**: RabbitMQ client
- **httpx**: Async HTTP client
- **Pydantic**: Data validation

## Contributing

1. Follow existing code structure and patterns
2. Add type hints to all functions
3. Write docstrings for all public methods
4. Add tests for new features
5. Update README for significant changes

## License

Proprietary - ShopHub Internal Use Only

## Support

For issues or questions:
- Engineering Team: engineering@shophub.com
- On-call: #payments-alerts Slack channel
