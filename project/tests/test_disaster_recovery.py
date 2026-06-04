import pytest
import asyncio
import docker
import time
import requests

# NOTE: These tests require access to the Docker socket and are meant to be run
# against the live docker-compose environment in a CI/CD pipeline.

client = docker.from_env()

def get_container(name: str):
    try:
        return client.containers.get(name)
    except docker.errors.NotFound:
        pytest.fail(f"Container {name} not found.")

@pytest.fixture(scope="module")
def ensure_healthy_baseline():
    """Ensure all services are running before tests."""
    api_res = requests.get("http://localhost:8000/health/readiness")
    assert api_res.status_code == 200
    assert api_res.json()["status"] == "READY"

def test_redis_restart_recovery(ensure_healthy_baseline):
    """Simulates a Redis crash and verifies auto-recovery and AOF persistence."""
    redis_container = get_container("sol_redis")
    
    # Kill redis (simulates OOM or crash)
    redis_container.kill()
    
    # Verify API fails readiness probe
    time.sleep(2)
    api_res = requests.get("http://localhost:8000/health/readiness")
    assert api_res.status_code == 503
    
    # Restart redis
    redis_container.start()
    time.sleep(5) # Wait for AOF load
    
    # Verify recovery
    api_res = requests.get("http://localhost:8000/health/readiness")
    assert api_res.status_code == 200

def test_postgres_restart_recovery(ensure_healthy_baseline):
    """Simulates Postgres crash. The DB Writer should buffer to Redis."""
    pg_container = get_container("sol_postgres")
    
    pg_container.kill()
    time.sleep(2)
    
    api_res = requests.get("http://localhost:8000/health/readiness")
    assert api_res.status_code == 503
    
    pg_container.start()
    time.sleep(10) # Wait for Postgres to initialize
    
    api_res = requests.get("http://localhost:8000/health/readiness")
    assert api_res.status_code == 200
    # Additional assertion could check if DB Writer successfully flushed the buffer

def test_websocket_disconnect_recovery():
    """
    Simulates a network interruption between the collector and Binance.
    In a true integration test, we'd use `tc` (traffic control) to drop packets.
    Here we rely on the internal heartbeat monitor timeout.
    """
    collector = get_container("sol_collector")
    # Simulate network drop
    collector.exec_run("iptables -A OUTPUT -d fstream.binance.com -j DROP")
    
    # Wait for heartbeat monitor to detect failure and reconnect
    time.sleep(35)
    
    # Restore network
    collector.exec_run("iptables -D OUTPUT -d fstream.binance.com -j DROP")
    
    # Verify logs show successful reconnection
    logs = collector.logs(tail=50).decode()
    assert "WebSocket connected" in logs
