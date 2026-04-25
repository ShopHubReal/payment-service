"""Database configuration and session management."""
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import TimeoutError as SQLTimeoutError
from typing import Generator
import logging
import time
from datetime import datetime, timedelta

from config import settings

logger = logging.getLogger(__name__)


class ConnectionPoolCircuitBreaker:
    """Circuit breaker for database connection pool to prevent cascade failures."""

    def __init__(self, failure_threshold=8, recovery_timeout=45):
        """
        Initialize circuit breaker with production-tuned parameters.

        Args:
            failure_threshold: Number of consecutive failures before opening circuit
            recovery_timeout: Time in seconds before attempting to close circuit
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN

    def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        if self.state == "OPEN":
            if self._should_attempt_reset():
                self.state = "HALF_OPEN"
                logger.info("Circuit breaker: Attempting to close circuit (HALF_OPEN)")
            else:
                raise Exception("Circuit breaker OPEN: Database connection pool unavailable")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure(e)
            raise

    def _should_attempt_reset(self):
        """Check if enough time has passed to attempt closing the circuit."""
        if not self.last_failure_time:
            return False
        return datetime.now() - self.last_failure_time > timedelta(seconds=self.recovery_timeout)

    def _on_success(self):
        """Reset circuit breaker on successful operation."""
        self.failure_count = 0
        self.state = "CLOSED"
        logger.info("Circuit breaker: Reset to CLOSED state")

    def _on_failure(self, error):
        """Handle failure and potentially open circuit."""
        self.failure_count += 1
        self.last_failure_time = datetime.now()

        if "pool" in str(error).lower() or "connection" in str(error).lower():
            logger.warning(f"Circuit breaker: Database failure #{self.failure_count}: {error}")

            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                logger.error(f"Circuit breaker: OPENED after {self.failure_count} failures")


# Global circuit breaker instance
_pool_circuit_breaker = ConnectionPoolCircuitBreaker()


def validate_pool_configuration():
    """
    Validate database connection pool configuration.

    Raises:
        ValueError: If pool configuration is invalid or potentially dangerous
    """
    pool_size = settings.DB_POOL_SIZE
    max_overflow = settings.DB_MAX_OVERFLOW
    pool_timeout = settings.DB_POOL_TIMEOUT
    pool_recycle = settings.DB_POOL_RECYCLE

    # Validate pool size ranges - updated limits after INC-fc21b4051f38
    if pool_size < 2:
        raise ValueError(f"DB_POOL_SIZE ({pool_size}) must be at least 2 for production stability")
    if pool_size > 10:
        raise ValueError(f"DB_POOL_SIZE ({pool_size}) exceeds maximum allowed value of 10 (production safety limit)")

    if max_overflow < 0:
        raise ValueError(f"DB_MAX_OVERFLOW ({max_overflow}) cannot be negative")
    if max_overflow > 15:
        raise ValueError(f"DB_MAX_OVERFLOW ({max_overflow}) exceeds maximum allowed value of 15 (production safety limit)")

    # Validate timeout settings - adjusted for better performance
    if pool_timeout < 5:
        raise ValueError(f"DB_POOL_TIMEOUT ({pool_timeout}) is too low, minimum 5 seconds recommended")
    if pool_timeout > 60:
        logger.warning(f"DB_POOL_TIMEOUT ({pool_timeout}) is high and may cause slow response times")

    # Validate recycle settings
    if pool_recycle < 300:
        logger.warning(f"DB_POOL_RECYCLE ({pool_recycle}) is low and may cause frequent reconnections")
    if pool_recycle > 7200:
        logger.warning(f"DB_POOL_RECYCLE ({pool_recycle}) is high and may cause stale connections")

    total_connections = pool_size + max_overflow
    if total_connections > 25:
        raise ValueError(f"Total possible connections ({total_connections}) exceeds production maximum of 25 (INC-fc21b4051f38 safety limit)")

    logger.info(f"Pool configuration validated: size={pool_size}, overflow={max_overflow}, "
               f"timeout={pool_timeout}s, recycle={pool_recycle}s")


# Validate pool configuration on module import
validate_pool_configuration()

# Create SQLAlchemy engine with balanced production connection pool settings
# Configuration restored to stable values after INC-fc21b4051f38 connection pool exhaustion incident
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=settings.DB_POOL_PRE_PING,  # Configurable connection health checks
    pool_size=settings.DB_POOL_SIZE,          # Configurable pool size
    max_overflow=settings.DB_MAX_OVERFLOW,    # Configurable max overflow
    pool_timeout=settings.DB_POOL_TIMEOUT,    # Configurable timeout for connection acquisition
    pool_recycle=settings.DB_POOL_RECYCLE,    # Configurable connection recycling interval
    echo=settings.DEBUG
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create base class for models
Base = declarative_base()


def log_pool_status() -> None:
    """Log connection pool status for monitoring."""
    pool = engine.pool
    total_possible = pool.size() + pool.overflow()
    utilization = pool.checkedout() / max(total_possible, 1) if total_possible > 0 else 0

    logger.info(f"Connection Pool Status - Size: {pool.size()}, "
                f"Checked out: {pool.checkedout()}, "
                f"Overflow: {pool.overflow()}, "
                f"Checked in: {pool.checkedin()}, "
                f"Utilization: {utilization:.1%}")

    # Alert if utilization is high
    if utilization > 0.75:
        logger.warning(f"High pool utilization detected: {utilization:.1%}")


def perform_connection_health_check() -> bool:
    """
    Perform a health check on the database connection pool.

    Returns:
        bool: True if health check passes, False otherwise
    """
    try:
        with engine.connect() as conn:
            conn.execute("SELECT 1")
            logger.debug("Connection pool health check passed")
            return True
    except Exception as e:
        logger.error(f"Connection pool health check failed: {e}")
        return False


def get_circuit_breaker_status() -> dict:
    """
    Get current circuit breaker status for monitoring.

    Returns:
        dict: Circuit breaker status information
    """
    return {
        "state": _pool_circuit_breaker.state,
        "failure_count": _pool_circuit_breaker.failure_count,
        "last_failure_time": _pool_circuit_breaker.last_failure_time.isoformat() if _pool_circuit_breaker.last_failure_time else None,
        "failure_threshold": _pool_circuit_breaker.failure_threshold,
        "recovery_timeout": _pool_circuit_breaker.recovery_timeout
    }


def _create_db_session():
    """Internal function to create database session."""
    log_pool_status()
    return SessionLocal()


def get_db() -> Generator[Session, None, None]:
    """
    Dependency that provides a database session with pool exhaustion handling and circuit breaker protection.

    Yields:
        Database session that will be automatically closed.

    Raises:
        Exception: If database connection fails, pool is exhausted, or circuit breaker is open.
    """
    db = None
    try:
        # Use circuit breaker to protect against cascade failures
        db = _pool_circuit_breaker.call(_create_db_session)
        yield db
    except SQLTimeoutError as e:
        logger.error(f"Database connection pool exhausted: {e}")
        log_pool_status()
        if db:
            db.rollback()
        raise Exception("Database connection pool exhausted. Please try again later.")
    except Exception as e:
        if "Circuit breaker OPEN" in str(e):
            logger.error("Database access denied by circuit breaker - service temporarily unavailable")
            raise Exception("Database temporarily unavailable. Please try again later.")

        logger.error(f"Database session error: {e}")
        if db:
            db.rollback()
        raise
    finally:
        if db:
            db.close()
            logger.debug("Database session closed successfully")


def init_db() -> None:
    """Initialize database by creating all tables."""
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables created successfully")
    except Exception as e:
        logger.error(f"Failed to create database tables: {e}")
        raise
