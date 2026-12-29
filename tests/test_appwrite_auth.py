from types import SimpleNamespace

import pytest

from expense_tracker.appwrite_auth import (
    AppwriteAuth,
    AppwriteConfigurationError,
    AppwriteRequestError,
    validate_registration,
)


class FakeHTTP:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


def response(payload, status=200, cookies=None):
    return SimpleNamespace(status_code=status, content=b"{}", cookies=cookies or {}, json=lambda: payload)


def test_registration_normalizes_email_and_never_returns_password():
    http = FakeHTTP([response({"$id": "uid-a", "email": "a@example.com", "name": "A"})])
    auth = AppwriteAuth("https://cloud.example/v1", "project-a", http=http)
    user = auth.sign_up(" A@Example.com ", "very-secret-password", "A")
    body = http.calls[0][2]["json"]
    assert body["email"] == "a@example.com"
    assert body["password"] == "very-secret-password"
    assert user == {"id": "uid-a", "email": "a@example.com", "display_name": "A"}
    assert "password" not in user
    assert "X-Appwrite-Key" not in http.calls[0][2]["headers"]


def test_login_keeps_only_appwrite_session_secret_and_profile_is_user_session_scoped():
    cookie_name = "a_session_project-a"
    http = FakeHTTP([
        response({"$id": "session-id", "secret": ""}, cookies={cookie_name: "session-secret"}),
        response({"$id": "uid-a", "email": "a@example.com", "name": "A"}),
        response({"$id": "uid-a", "email": "a@example.com", "name": "New Name"}),
    ])
    auth = AppwriteAuth("https://cloud.example/v1", "project-a", http=http)
    user = auth.sign_in("A@Example.com", "very-secret-password")
    assert auth.session_secret == "session-secret"
    assert user["id"] == "uid-a"
    auth.update_name("New Name")
    assert http.calls[1][2]["cookies"] == {cookie_name: "session-secret"}
    assert http.calls[2][2]["cookies"] == {cookie_name: "session-secret"}
    assert "very-secret-password" not in repr(http.calls[1:])


def test_missing_configuration_and_registration_validation():
    with pytest.raises(AppwriteConfigurationError):
        AppwriteAuth(endpoint="", project_id="")
    with pytest.raises(ValueError):
        validate_registration("A", "a@example.com", "short", "short")
    with pytest.raises(ValueError):
        validate_registration("A", "a@example.com", "long-password", "different-password")


def test_auth_errors_do_not_include_response_body():
    http = FakeHTTP([response({"message": "sensitive server details"}, status=401)])
    auth = AppwriteAuth("https://cloud.example/v1", "project-a", http=http)
    with pytest.raises(AppwriteRequestError) as error:
        auth.get_account()
    assert "sensitive server details" not in str(error.value)
