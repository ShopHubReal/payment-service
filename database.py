"""Database configuration and session management."""
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import TimeoutError as SQLTimeoutError
from typing import Generator
import logging
import time

from config import settings

logger = logging.getLogger(__name__)

# Create SQLAlchemy engine with configurable connection pool settings
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=settings.DB_POOL_SIZE,         # Configurable pool size
    max_overflow=settings.DB_MAX_OVERFLOW,   # Configurable max overflow
    pool_timeout=settings.DB_POOL_TIMEOUT,   # Configurable timeout for connection acquisition
    pool_recycle=settings.DB_POOL_RECYCLE,   # Configurable connection recycling interval
    echo=settings.DEBUG
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create base class for models
Base = declarative_base()


def log_pool_status() -> None:
    """Log connection pool status for monitoring."""
    pool = engine.pool
    logger.info(f"Connection Pool Status - Size: {pool.size()}, "
                f"Checked out: {pool.checkedout()}, "
                f"Overflow: {pool.overflow()}, "
                f"Checked in: {pool.checkedin()}")


def get_db() -> Generator[Session, None, None]:
    """
    Dependency that provides a database session with pool exhaustion handling.

    Yields:
        Database session that will be automatically closed.

    Raises:
        Exception: If database connection fails or pool is exhausted.
    """
    db = None
    try:
        # Log pool status before attempting to get session
        log_pool_status()

        db = SessionLocal()
        yield db
    except SQLTimeoutError as e:
        logger.error(f"Database connection pool exhausted: {e}")
        log_pool_status()
        if db:
            db.rollback()
        raise Exception("Database connection pool exhausted. Please try again later.")
    except Exception as e:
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
