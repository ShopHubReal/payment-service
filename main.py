"""Payment Service - FastAPI application for Stripe payment processing."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging
from datetime import datetime

from config import settings
from database import init_db, engine, get_circuit_breaker_status, log_pool_status
from routers import payments, refunds, webhooks
from models.schemas import HealthResponse

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events for startup and shutdown."""
    # Startup
    logger.info(f"Starting {settings.SERVICE_NAME}...")
    try:
        init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise

    yield

    # Shutdown
    logger.info(f"Shutting down {settings.SERVICE_NAME}...")
    try:
        engine.dispose()
        logger.info("Database connections closed")
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")


# Create FastAPI application
app = FastAPI(
    title="Payment Service",
    description="Stripe payment processing service for ShopHub marketplace",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.DEBUG else "An error occurred"
        }
    )


# Health check endpoint
@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["health"],
    summary="Health check",
    description="Check service health and dependencies"
)
async def health_check() -> HealthResponse:
    """
    Health check endpoint.

    Returns service status and dependency health checks.
    """
    # Check database connection
    try:
        engine.connect()
        db_status = "connected"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = "disconnected"

    # Check Stripe configuration
    stripe_status = "configured" if settings.STRIPE_SECRET_KEY != "sk_test_placeholder" else "not_configured"

    overall_status = "healthy" if db_status == "connected" else "unhealthy"

    return HealthResponse(
        status=overall_status,
        service=settings.SERVICE_NAME,
        timestamp=datetime.utcnow(),
        database=db_status,
        stripe=stripe_status
    )


@app.get(
    "/health/circuit-breaker",
    tags=["health"],
    summary="Circuit breaker status",
    description="Check database circuit breaker status and connection pool metrics"
)
async def circuit_breaker_status():
    """
    Circuit breaker and connection pool status endpoint.

    Returns circuit breaker state and connection pool metrics for monitoring.
    """
    try:
        # Get circuit breaker status
        cb_status = get_circuit_breaker_status()

        # Get pool status
        pool = engine.pool
        pool_status = {
            "size": pool.size(),
            "checked_out": pool.checkedout(),
            "overflow": pool.overflow(),
            "checked_in": pool.checkedin(),
            "utilization": pool.checkedout() / max(pool.size() + pool.overflow(), 1)
        }

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "circuit_breaker": cb_status,
            "connection_pool": pool_status,
            "pool_config": {
                "pool_size": settings.DB_POOL_SIZE,
                "max_overflow": settings.DB_MAX_OVERFLOW,
                "pool_timeout": settings.DB_POOL_TIMEOUT,
                "pool_recycle": settings.DB_POOL_RECYCLE
            }
        }
    except Exception as e:
        logger.error(f"Error getting circuit breaker status: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "error": "Unable to retrieve circuit breaker status",
                "detail": str(e) if settings.DEBUG else "Status check failed"
            }
        )


# Include routers
app.include_router(
    payments.router,
    prefix="/api/payments",
    tags=["payments"]
)

app.include_router(
    refunds.router,
    prefix="/api/payments",
    tags=["refunds"]
)

app.include_router(
    webhooks.router,
    prefix="/api/payments",
    tags=["webhooks"]
)


# Root endpoint
@app.get("/", tags=["root"])
async def root():
    """Root endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower()
    )
