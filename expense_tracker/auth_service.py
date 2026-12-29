"""Supabase authentication helpers. Passwords are sent only to Supabase Auth."""

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class AuthConfigurationError(RuntimeError):
    """Raised when required public Supabase settings are absent."""


def validate_registration(display_name, email, password, confirmation):
    if not str(display_name).strip() or not str(email).strip():
        raise ValueError("Enter your name and email address.")
    if len(password) < 10:
        raise ValueError("Use a password with at least 10 characters.")
    if password != confirmation:
        raise ValueError("The passwords do not match.")


def create_supabase_client(access_token=None, refresh_token=None):
    url = os.getenv("SUPABASE_URL") or _streamlit_secret("SUPABASE_URL", "url")
    key = (os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
           or _streamlit_secret("SUPABASE_PUBLISHABLE_KEY", "publishable_key"))
    if not url or not key:
        raise AuthConfigurationError(
            "Add SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY to your local secrets configuration."
        )
    try:
        from supabase import create_client
    except ImportError as error:
        raise AuthConfigurationError("Install the project dependencies before starting the app.") from error
    client = create_client(url, key)
    if access_token and refresh_token:
        client.auth.set_session(access_token, refresh_token)
        # Refresh if needed and verify the session with Supabase, rather than trusting
        # a user ID persisted in local UI state.
        user_response = client.auth.get_user()
        user = getattr(user_response, "user", None)
        if user is None:
            raise AuthConfigurationError("Your session has expired. Please sign in again.")
        session = client.auth.get_session()
        if session:
            client.auth.set_session(session.access_token, session.refresh_token)
    return client


def _streamlit_secret(top_level_key, nested_key):
    try:
        import streamlit as st
        return st.secrets.get(top_level_key) or st.secrets.get("supabase", {}).get(nested_key)
    except Exception:
        return None


def user_dict(response):
    user = getattr(response, "user", None)
    if user is None:
        return None
    metadata = getattr(user, "user_metadata", None) or {}
    return {"id": str(user.id), "email": getattr(user, "email", "") or "",
            "display_name": metadata.get("display_name", "")}


def sign_up(client, email, password, display_name):
    response = client.auth.sign_up({
        "email": email.strip().lower(),
        "password": password,
        "options": {"data": {"display_name": display_name.strip()}},
    })
    session = getattr(response, "session", None)
    return user_dict(response), session


def sign_in(client, email, password):
    response = client.auth.sign_in_with_password({"email": email.strip().lower(), "password": password})
    session = getattr(response, "session", None)
    return user_dict(response), session


def sign_out(client):
    client.auth.sign_out()


def save_session(state, session):
    """Keep bearer tokens only in the current Streamlit session state."""
    state["access_token"] = session.access_token
    state["refresh_token"] = session.refresh_token


def clear_session(state):
    for key in ("access_token", "refresh_token", "authenticated_user"):
        state.pop(key, None)
