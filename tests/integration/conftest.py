"""Shared isolation for active API integration tests."""

import pytest

from app.rate_limit import reset_rate_limit_state


@pytest.fixture(autouse=True)
def isolate_rate_limit_buckets():
    # TestClient uses one client address across tests, including tests with different tenant fixtures.
    reset_rate_limit_state()
    yield
    reset_rate_limit_state()
