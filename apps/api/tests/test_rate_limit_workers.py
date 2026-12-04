"""Process-local rate limits. Two limiter instances model two API workers."""
from fastapi.testclient import TestClient

from app.main import app
from app.rate_limit import ProcessLocalLimiter, reset_rate_limit_state


def test_separate_instances_do_not_share_a_budget():
    first = ProcessLocalLimiter()
    second = ProcessLocalLimiter()
    assert first.allow('caller', now=1.0, window=60, limit=1) is True
    assert first.allow('caller', now=1.0, window=60, limit=1) is False
    assert second.allow('caller', now=1.0, window=60, limit=1) is True


def test_one_instance_expires_stamps_outside_the_window():
    limiter = ProcessLocalLimiter()
    assert limiter.allow('caller', now=10.0, window=60, limit=2) is True
    assert limiter.allow('caller', now=11.0, window=60, limit=2) is True
    assert limiter.allow('caller', now=12.0, window=60, limit=2) is False
    assert limiter.allow('caller', now=70.0, window=60, limit=2) is True


def test_invalid_window_fails_closed(monkeypatch):
    monkeypatch.setenv('OYDP_RATE_LIMIT', '1')
    monkeypatch.setenv('OYDP_RATE_LIMIT_WINDOW_SECONDS', '0')
    reset_rate_limit_state()
    client = TestClient(app)
    response = client.post(
        '/v1/properties',
        headers={'Authorization': 'Bearer synthetic-rate-limit-token'},
        json={'label': 'A', 'jurisdiction': 'KA'},
    )
    assert response.status_code == 503
    assert response.json()['detail'] == 'Invalid rate limit configuration'
    reset_rate_limit_state()
