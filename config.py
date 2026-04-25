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

    # Database Connection Pool Settings (restored to stable production configuration)
    # Reverted to proven stable settings after INC-fc21b4051f38 pool exhaustion incident
    # Previous ultra-conservative settings caused performance bottlenecks
    DB_POOL_SIZE: int = min(int(os.getenv("DB_POOL_SIZE", "5")), 10)  # Balanced pool size for production traffic
    DB_MAX_OVERFLOW: int = min(int(os.getenv("DB_MAX_OVERFLOW", "8")), 15)  # Adequate overflow for peak loads
    DB_POOL_TIMEOUT: int = int(os.getenv("DB_POOL_TIMEOUT", "20"))  # Reduced timeout for faster failure detection
    DB_POOL_RECYCLE: int = int(os.getenv("DB_POOL_RECYCLE", "3600"))  # Standard recycling interval (1 hour)
    DB_POOL_PRE_PING: bool = os.getenv("DB_POOL_PRE_PING", "true").lower() == "true"  # Enable connection health checks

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
