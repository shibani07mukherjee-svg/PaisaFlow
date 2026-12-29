"""Appwrite email/password authentication over its public Account REST API.

Only the session secret is retained in Streamlit's server-side session state.
This module never logs credentials, session values, or response bodies.
"""

import os
import uuid

import requests


class AppwriteConfigurationError(RuntimeError):
    pass


class AppwriteRequestError(RuntimeError):
    pass


def validate_registration(display_name, email, password, confirmation):
    if not str(display_name).strip() or not str(email).strip():
        raise ValueError("Enter your name and email address.")
    if len(password) < 10:
        raise ValueError("Use a password with at least 10 characters.")
    if password != confirmation:
        raise ValueError("The passwords do not match.")


class AppwriteAuth:
    def __init__(self, endpoint=None, project_id=None, session_secret=None, http=None):
        endpoint = endpoint or os.getenv("APPWRITE_ENDPOINT") or _streamlit_secret("APPWRITE_ENDPOINT", "endpoint")
        project_id = project_id or os.getenv("APPWRITE_PROJECT_ID") or _streamlit_secret("APPWRITE_PROJECT_ID", "project_id")
        if not endpoint or not project_id:
            raise AppwriteConfigurationError("Configure APPWRITE_ENDPOINT and APPWRITE_PROJECT_ID to use Appwrite accounts.")
        self.endpoint = endpoint.rstrip("/")
        self.project_id = str(project_id)
        self.session_secret = session_secret
        self.http = http or requests.Session()

    @property
    def _session_cookie_name(self):
        return f"a_session_{self.project_id}"

    def _request(self, method, path, *, json=None, authenticated=True):
        headers = {"X-Appwrite-Project": self.project_id}
        cookies = None
        if authenticated and self.session_secret:
            cookies = {self._session_cookie_name: self.session_secret}
        try:
            response = self.http.request(
                method, f"{self.endpoint}{path}", headers=headers, cookies=cookies,
                json=json, timeout=15,
            )
        except requests.RequestException as error:
            raise AppwriteRequestError("Appwrite could not be reached. Try again shortly.") from error
        if not 200 <= response.status_code < 300:
            raise AppwriteRequestError("Appwrite rejected the request. Check the details and try again.")
        if response.content:
            try:
                return response.json(), response
            except ValueError:
                raise AppwriteRequestError("Appwrite returned an unreadable response.") from None
        return {}, response

    def sign_up(self, email, password, display_name):
        result, _ = self._request("POST", "/account", authenticated=False, json={
            "userId": uuid.uuid4().hex,
            "email": email.strip().lower(),
            "password": password,
            "name": display_name.strip(),
        })
        return _public_user(result)

    def sign_in(self, email, password):
        result, response = self._request("POST", "/account/sessions/email", authenticated=False, json={
            "email": email.strip().lower(), "password": password,
        })
        secret = response.cookies.get(self._session_cookie_name)
        if not secret:
            # Some compatible Appwrite gateways include the secret in the session JSON.
            secret = result.get("secret")
        if not secret:
            raise AppwriteRequestError("Appwrite did not return a usable session. Please try again.")
        self.session_secret = secret
        user = self.get_account()
        return user

    def get_account(self):
        result, _ = self._request("GET", "/account")
        return _public_user(result)

    def create_jwt(self):
        result, _ = self._request("POST", "/account/jwts", json={})
        token = result.get("jwt")
        if not token:
            raise AppwriteRequestError("Appwrite did not return a temporary user token.")
        return token

    def update_name(self, display_name):
        name = str(display_name).strip()
        if not name:
            raise ValueError("Enter a display name.")
        result, _ = self._request("PATCH", "/account/name", json={"name": name})
        return _public_user(result)

    def sign_out(self):
        if self.session_secret:
            self._request("DELETE", "/account/sessions/current")
        self.session_secret = None


def _public_user(payload):
    if not payload or not payload.get("$id"):
        raise AppwriteRequestError("Appwrite did not return an account identity.")
    return {"id": str(payload["$id"]), "email": payload.get("email", ""),
            "display_name": payload.get("name", "")}


def _streamlit_secret(top_level_key, nested_key):
    try:
        import streamlit as st
        return st.secrets.get(top_level_key) or st.secrets.get("appwrite", {}).get(nested_key)
    except Exception:
        return None
