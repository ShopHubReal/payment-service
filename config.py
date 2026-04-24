"""Configuration management for Payment Service."""
import os
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Service
    SERVICE_NAME: str = "payment-service"
    SERVICE_PORT: int = 8005
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/payments_db"
    )

    # Database Connection Pool Settings (ultra-conservative for production stability)
    # Reduced from previous values after INC-6e6288b6dac3 pool exhaustion incident
    DB_POOL_SIZE: int = min(int(os.getenv("DB_POOL_SIZE", "3")), 8)  # Cap at 8 to prevent exhaustion
    DB_MAX_OVERFLOW: int = min(int(os.getenv("DB_MAX_OVERFLOW", "5")), 12)  # Cap at 12 to prevent exhaustion
    DB_POOL_TIMEOUT: int = int(os.getenv("DB_POOL_TIMEOUT", "30"))
    DB_POOL_RECYCLE: int = int(os.getenv("DB_POOL_RECYCLE", "1800"))  # More frequent recycling (30min)

    # Stripe
    STRIPE_SECRET_KEY: str = os.getenv("STRIPE_SECRET_KEY", "sk_test_placeholder")
    STRIPE_WEBHOOK_SECRET: Optional[str] = os.getenv("STRIPE_WEBHOOK_SECRET", None)

    # RabbitMQ
    RABBITMQ_URL: str = os.getenv(
        "RABBITMQ_URL",
        "amqp://guest:guest@localhost:5672/"
    )
    RABBITMQ_EXCHANGE: str = "payments"

    # Auth Service
    AUTH_SERVICE_URL: str = os.getenv(
        "AUTH_SERVICE_URL",
        "http://auth-service:8006"
    )

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    class Config:
        case_sensitive = True
        env_file = ".env"


settings = Settings()
