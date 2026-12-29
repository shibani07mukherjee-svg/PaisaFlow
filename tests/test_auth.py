from types import SimpleNamespace

import pytest

from expense_tracker import auth_service


class FakeAuth:
    def __init__(self):
        self.signup_payload = None

    def sign_up(self, payload):
        self.signup_payload = payload
        return SimpleNamespace(user=SimpleNamespace(id="user-a", email=payload["email"],
                               user_metadata=payload["options"]["data"]), session=None)

    def sign_in_with_password(self, credentials):
        assert credentials["password"] == "secret-password"
        return SimpleNamespace(user=SimpleNamespace(id="user-a", email=credentials["email"], user_metadata={}),
                               session=SimpleNamespace(access_token="token-a", refresh_token="refresh-a"))


class FakeClient:
    def __init__(self):
        self.auth = FakeAuth()


def test_registration_validation():
    auth_service.validate_registration("Kai", "kai@example.com", "long-password", "long-password")
    for args in (("", "kai@example.com", "long-password", "long-password"),
                 ("Kai", "kai@example.com", "short", "short"),
                 ("Kai", "kai@example.com", "long-password", "different-password")):
        with pytest.raises(ValueError):
            auth_service.validate_registration(*args)


def test_signup_sends_password_only_to_supabase_auth():
    client = FakeClient()
    user, session = auth_service.sign_up(client, " KAI@example.com ", "secret-password", "Kai")
    assert user["id"] == "user-a"
    assert user["email"] == "kai@example.com"
    assert session is None
    assert client.auth.signup_payload["password"] == "secret-password"
    assert "password" not in user


def test_login_returns_a_session_without_persisting_password():
    client = FakeClient()
    user, session = auth_service.sign_in(client, "Kai@example.com", "secret-password")
    assert user["id"] == "user-a"
    assert session.access_token == "token-a"
    assert not hasattr(session, "password")


def test_session_tokens_are_cleared_on_logout():
    state = {"access_token": "access", "refresh_token": "refresh", "authenticated_user": {"id": "a"}}
    auth_service.clear_session(state)
    assert state == {}


def test_config_error_does_not_require_sdk(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    with pytest.raises(auth_service.AuthConfigurationError):
        auth_service.create_supabase_client()
