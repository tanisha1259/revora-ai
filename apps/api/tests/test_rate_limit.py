from __future__ import annotations

import pytest

from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit, reset_rate_limits


@pytest.fixture(autouse=True)
def clear_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()


def test_limit_allows_budget_then_returns_retry_guidance():
    enforce_rate_limit("integration", "credential-1", 2, 60)
    enforce_rate_limit("integration", "credential-1", 2, 60)

    with pytest.raises(AppError) as error:
        enforce_rate_limit("integration", "credential-1", 2, 60)

    assert error.value.status_code == 429
    assert error.value.code == "rate_limited"
    assert error.value.details["scope"] == "integration"
    assert error.value.details["retry_after_seconds"] >= 1


def test_limits_are_scoped_per_key():
    enforce_rate_limit("agent", "user-1", 1, 60)
    enforce_rate_limit("agent", "user-2", 1, 60)
    with pytest.raises(AppError):
        enforce_rate_limit("agent", "user-1", 1, 60)


def test_non_positive_limits_are_disabled():
    enforce_rate_limit("agent", "user-1", 0, 60)
    enforce_rate_limit("agent", "user-1", 0, 60)
