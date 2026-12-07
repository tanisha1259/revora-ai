from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.api.deps import get_current_user, get_tenant_db
from app.api.routes import auth as auth_routes
from app.api.routes import organizations as organization_routes
from app.core.config import Settings
from app.main import app
from app.modules.auth.jwt import (
    AuthConfigurationError,
    AuthenticatedUser,
    TokenVerificationError,
    verify_supabase_jwt,
)
from app.modules.auth.schemas import OrganizationSummary
from app.modules.tenancy.service import OrganizationNotFoundError

USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
ISSUER = "https://example.supabase.co/auth/v1"
SECRET = "test-jwt-secret-with-enough-entropy-for-hs256"


def _settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "supabase_jwt_secret": SECRET,
        "supabase_jwt_issuer": ISSUER,
        "supabase_jwt_audience": "authenticated",
    }
    values.update(overrides)
    return Settings(**values)


def _token(settings: Settings, **claims) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(USER_ID),
        "email": "manager@example.com",
        "aud": settings.supabase_jwt_audience,
        "iss": settings.resolved_supabase_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "user_metadata": {"full_name": "Revenue Manager"},
    }
    payload.update(claims)
    return jwt.encode(payload, settings.get_supabase_jwt_secret(), algorithm="HS256")


def _authenticated_user() -> AuthenticatedUser:
    return AuthenticatedUser(
        id=USER_ID,
        email="manager@example.com",
        full_name="Revenue Manager",
    )


class FakeTenantSession:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1


@pytest.fixture
def authenticated_client(client):
    app.dependency_overrides[get_current_user] = _authenticated_user
    app.dependency_overrides[get_tenant_db] = FakeTenantSession
    yield client
    app.dependency_overrides.clear()


def test_supabase_hs256_token_is_verified():
    settings = _settings()

    user = verify_supabase_jwt(_token(settings), settings)

    assert user.id == USER_ID
    assert user.email == "manager@example.com"
    assert user.full_name == "Revenue Manager"


def test_expired_token_is_rejected():
    settings = _settings()
    token = _token(settings, exp=datetime.now(UTC) - timedelta(seconds=60))

    with pytest.raises(TokenVerificationError):
        verify_supabase_jwt(token, settings)


def test_wrong_audience_is_rejected():
    settings = _settings()
    token = _token(settings, aud="service_role")

    with pytest.raises(TokenVerificationError):
        verify_supabase_jwt(token, settings)


def test_wrong_issuer_is_rejected():
    settings = _settings()
    token = _token(settings, iss="https://evil.example/auth/v1")

    with pytest.raises(TokenVerificationError):
        verify_supabase_jwt(token, settings)


def test_missing_subject_is_rejected():
    settings = _settings()
    token = _token(settings, sub="not-a-uuid")

    with pytest.raises(TokenVerificationError):
        verify_supabase_jwt(token, settings)


def test_symmetric_token_without_secret_fails_closed():
    settings = _settings(supabase_jwt_secret=None)
    token = _token(_settings())

    with pytest.raises(AuthConfigurationError):
        verify_supabase_jwt(token, settings)


def test_asymmetric_token_uses_jwks(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class FakeJWKSClient:
        def get_signing_key_from_jwt(self, _: str):
            return SimpleNamespace(key=private_key.public_key())

    monkeypatch.setattr("app.modules.auth.jwt._jwks_client", lambda _: FakeJWKSClient())

    settings = _settings(supabase_jwt_secret=None, supabase_url="https://example.supabase.co")
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(USER_ID),
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    assert verify_supabase_jwt(token, settings).id == USER_ID


def test_me_requires_authentication(client):
    response = client.get("/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_me_returns_verified_user_and_profile(authenticated_client, monkeypatch):
    monkeypatch.setattr(
        auth_routes.service,
        "ensure_profile",
        lambda session, user: SimpleNamespace(
            id=user.id,
            full_name="Revenue Manager",
            avatar_url=None,
        ),
    )
    monkeypatch.setattr(auth_routes.service, "list_organizations", lambda session, uid: [])

    response = authenticated_client.get("/me")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["id"] == str(USER_ID)
    assert body["profile"]["full_name"] == "Revenue Manager"
    assert body["organizations"] == []


def test_create_organization_uses_verified_identity(authenticated_client, monkeypatch):
    captured: dict[str, object] = {}

    def fake_create(session, profile_id, name):
        captured["profile_id"] = profile_id
        captured["name"] = name
        return OrganizationSummary(
            id=uuid.uuid4(),
            name=name,
            role="owner",
            created_at=datetime.now(UTC),
        )

    monkeypatch.setattr(organization_routes.service, "ensure_profile", lambda session, user: None)
    monkeypatch.setattr(organization_routes.service, "create_organization", fake_create)

    response = authenticated_client.post(
        "/organizations",
        json={"name": "Harbor Hotel Group"},
    )

    assert response.status_code == 201
    assert captured == {"profile_id": USER_ID, "name": "Harbor Hotel Group"}
    assert response.json()["role"] == "owner"


def test_create_organization_rejects_blank_name(authenticated_client):
    response = authenticated_client.post("/organizations", json={"name": "   "})

    assert response.status_code == 422


def test_create_organization_rejects_client_supplied_identity(authenticated_client):
    response = authenticated_client.post(
        "/organizations",
        json={"name": "Harbor Hotel Group", "profile_id": str(uuid.uuid4()), "role": "owner"},
    )

    assert response.status_code == 422


def test_cross_tenant_membership_listing_returns_404(authenticated_client, monkeypatch):
    def fail(*args):
        raise OrganizationNotFoundError("Organization not found.")

    monkeypatch.setattr(organization_routes.service, "list_members", fail)

    response = authenticated_client.get(f"/organizations/{uuid.uuid4()}/memberships")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "organization_not_found"
