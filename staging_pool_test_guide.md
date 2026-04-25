# Database Connection Pool Staging Test Guide

This guide provides instructions for load testing database connection pool changes in the staging environment before production deployment.

## Prerequisites

- Staging environment with identical database configuration
- Load testing tools (locust, ab, or wrk)
- Monitoring tools for database metrics
- Access to staging logs and metrics

## Test Scenarios

### 1. Baseline Pool Configuration Test

Test current pool settings under normal load:

```bash
# Set baseline pool configuration
export DB_POOL_SIZE=5
export DB_MAX_OVERFLOW=10
export DB_POOL_TIMEOUT=30
export DB_POOL_RECYCLE=3600

# Start monitoring
python monitor_pool.py --interval 10 &

# Run baseline load test (adjust based on expected traffic)
locust -f load_test.py --host=http://staging-payment-service:8005 --users=20 --spawn-rate=2 --run-time=300s
```

### 2. Peak Load Simulation

Test pool exhaustion scenarios:

```bash
# Simulate peak load (adjust users based on production peaks)
locust -f load_test.py --host=http://staging-payment-service:8005 --users=100 --spawn-rate=10 --run-time=600s
```

### 3. Pool Exhaustion Recovery Test

Test circuit breaker and recovery behavior:

```bash
# Temporarily reduce pool size to trigger exhaustion
export DB_POOL_SIZE=2
export DB_MAX_OVERFLOW=3

# Restart service and run load test
locust -f load_test.py --host=http://staging-payment-service:8005 --users=50 --spawn-rate=5 --run-time=300s
```

### 4. Configuration Validation Tests

Test different pool configurations:

```bash
# Test various pool configurations
for POOL_SIZE in 3 5 8 10; do
    for MAX_OVERFLOW in 5 10 15; do
        echo "Testing POOL_SIZE=$POOL_SIZE, MAX_OVERFLOW=$MAX_OVERFLOW"
        export DB_POOL_SIZE=$POOL_SIZE
        export DB_MAX_OVERFLOW=$MAX_OVERFLOW

        # Restart service
        # Run short load test
        locust -f load_test.py --host=http://staging-payment-service:8005 --users=30 --spawn-rate=3 --run-time=120s

        # Collect metrics
        sleep 30
    done
done
```

## Load Test Script Example

Create `load_test.py`:

```python
from locust import HttpUser, task, between
import json
import uuid

class PaymentServiceUser(HttpUser):
    wait_time = between(1, 5)

    def on_start(self):
        # Get auth token or setup headers
        self.headers = {"Content-Type": "application/json"}

    @task(3)
    def process_payment(self):
        payment_data = {
            "order_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
            "amount": 1000,  # $10.00 in cents
            "currency": "usd",
            "payment_method_id": "pm_test_card"
        }

        response = self.client.post(
            "/payments/charge",
            headers=self.headers,
            data=json.dumps(payment_data)
        )

        if response.status_code != 200:
            print(f"Payment failed: {response.status_code} - {response.text}")

    @task(1)
    def get_payment(self):
        # Test read operations
        payment_id = str(uuid.uuid4())  # In real test, use valid IDs
        self.client.get(f"/payments/{payment_id}", headers=self.headers)
```

## Metrics to Monitor

### Database Pool Metrics
- Connection pool size and utilization
- Connection acquisition time
- Pool exhaustion events
- Circuit breaker state transitions

### Service Metrics
- Request latency (p50, p95, p99)
- Error rates by endpoint
- Throughput (requests/second)
- HTTP status code distribution

### System Metrics
- Database CPU and memory usage
- Application memory usage
- Network connections

## Success Criteria

Before promoting to production, ensure:

1. **No Pool Exhaustion**: No connection pool exhaustion under expected peak load
2. **Performance**: 95th percentile response time < 500ms under normal load
3. **Error Rate**: < 0.1% error rate under normal load
4. **Recovery**: Circuit breaker successfully protects service during database issues
5. **Monitoring**: All pool metrics are properly logged and alerts trigger correctly

## Test Commands

```bash
# Start comprehensive staging test
./run_staging_tests.sh

# Monitor pool during test
python monitor_pool.py --alert-threshold 0.7 --interval 5

# Check circuit breaker status
curl http://staging-payment-service:8005/health/circuit-breaker

# Generate load test report
locust --html=report.html
```

## Validation Checklist

- [ ] Pool configuration validated on startup
- [ ] No pool exhaustion under normal load (2x expected traffic)
- [ ] Circuit breaker opens and recovers correctly
- [ ] Monitoring alerts fire at appropriate thresholds
- [ ] Service maintains availability during partial database issues
- [ ] Performance meets SLA requirements
- [ ] All error scenarios handled gracefully
- [ ] Pool metrics are accurately logged
- [ ] Configuration can be adjusted via environment variables
- [ ] Service startup fails with invalid pool configuration

## Post-Test Actions

1. Review all metrics and logs
2. Document optimal pool configuration settings
3. Update production deployment configuration
4. Schedule production deployment during maintenance window
5. Prepare rollback plan if issues occur

## Emergency Procedures

If pool exhaustion occurs in staging:

1. Immediately check pool configuration
2. Review application code for connection leaks
3. Monitor database for long-running queries
4. Consider increasing pool size temporarily
5. Verify circuit breaker is functioning
6. Test recovery procedures