#!/usr/bin/env python3
"""
Connection Pool Monitoring Script

This script monitors the database connection pool status and can be used
for alerting when the pool is approaching exhaustion.

Usage:
    python monitor_pool.py [--alert-threshold 0.8] [--interval 60]

Environment Variables:
    DB_POOL_ALERT_THRESHOLD: Pool utilization threshold for alerts (default: 0.8)
    DB_POOL_MONITOR_INTERVAL: Monitoring interval in seconds (default: 60)
"""

import time
import logging
import argparse
import os
from database import engine, get_circuit_breaker_status

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def check_pool_status():
    """
    Check connection pool status and return metrics.

    Returns:
        dict: Pool metrics including utilization percentage
    """
    try:
        pool = engine.pool
        size = pool.size()
        checked_out = pool.checkedout()
        overflow = pool.overflow()
        checked_in = pool.checkedin()

        # Calculate utilization (checked_out / total_possible_connections)
        total_possible = size + overflow
        utilization = checked_out / max(total_possible, 1) if total_possible > 0 else 0

        metrics = {
            'pool_size': size,
            'checked_out': checked_out,
            'overflow': overflow,
            'checked_in': checked_in,
            'total_possible': total_possible,
            'utilization': utilization
        }

        return metrics
    except Exception as e:
        logger.error(f"Error checking pool status: {e}")
        return None


def log_pool_metrics(metrics):
    """Log pool metrics in a structured format."""
    if metrics:
        logger.info(
            f"Pool Status - "
            f"Size: {metrics['pool_size']}, "
            f"Checked Out: {metrics['checked_out']}, "
            f"Overflow: {metrics['overflow']}, "
            f"Checked In: {metrics['checked_in']}, "
            f"Utilization: {metrics['utilization']:.1%}"
        )

        # Also log circuit breaker status
        try:
            cb_status = get_circuit_breaker_status()
            logger.info(
                f"Circuit Breaker - "
                f"State: {cb_status['state']}, "
                f"Failures: {cb_status['failure_count']}/{cb_status['failure_threshold']}"
            )
        except Exception as e:
            logger.warning(f"Unable to get circuit breaker status: {e}")


def should_alert(metrics, threshold):
    """Determine if we should send an alert based on pool utilization and circuit breaker status."""
    if not metrics:
        return True, "Unable to check pool status"

    # Check circuit breaker status first
    try:
        cb_status = get_circuit_breaker_status()
        if cb_status['state'] == 'OPEN':
            return True, f"Circuit breaker OPEN - Database connections unavailable"
        elif cb_status['state'] == 'HALF_OPEN':
            return True, f"Circuit breaker HALF_OPEN - Database recovery in progress"
        elif cb_status['failure_count'] >= cb_status['failure_threshold'] * 0.8:
            return True, f"Circuit breaker approaching threshold: {cb_status['failure_count']}/{cb_status['failure_threshold']} failures"
    except Exception as e:
        return True, f"Unable to check circuit breaker status: {e}"

    # Check pool utilization
    if metrics['utilization'] >= threshold:
        return True, f"Pool utilization high: {metrics['utilization']:.1%}"

    return False, None


def main():
    parser = argparse.ArgumentParser(description='Monitor database connection pool')
    parser.add_argument(
        '--alert-threshold',
        type=float,
        default=float(os.getenv('DB_POOL_ALERT_THRESHOLD', '0.8')),
        help='Pool utilization threshold for alerts (default: 0.8)'
    )
    parser.add_argument(
        '--interval',
        type=int,
        default=int(os.getenv('DB_POOL_MONITOR_INTERVAL', '60')),
        help='Monitoring interval in seconds (default: 60)'
    )

    args = parser.parse_args()

    logger.info(f"Starting pool monitoring with {args.alert_threshold:.1%} alert threshold")
    logger.info(f"Monitoring interval: {args.interval} seconds")

    while True:
        try:
            metrics = check_pool_status()
            log_pool_metrics(metrics)

            should_alert_flag, alert_message = should_alert(metrics, args.alert_threshold)
            if should_alert_flag:
                logger.warning(f"POOL ALERT: {alert_message}")
                # Here you would integrate with your alerting system
                # Examples: send to Slack, PagerDuty, CloudWatch, etc.

        except KeyboardInterrupt:
            logger.info("Monitoring stopped by user")
            break
        except Exception as e:
            logger.error(f"Monitoring error: {e}")

        time.sleep(args.interval)


if __name__ == "__main__":
    main()