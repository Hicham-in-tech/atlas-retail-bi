"""Login, first-run setup, forced password change and the signed-in block of the sidebar."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path

import streamlit as st

from retail_bi.auth import MIN_PASSWORD, ROLE_LABELS, AuthError, Role, User, UserStore
from retail_bi.config import AppConfig

IDLE_SECONDS = 8 * 3600
#: Every address of the app shows the gate while signed out (a reload keeps the page you asked for).
PATHS = ("overview", "products", "stores", "customers", "quality", "exports", "import", "users", "account")
BRAND = Path(__file__).resolve().parents[2] / "assets" / "brand"
#: Used when the login is switched off in the configuration (tests, local demos).
LOCAL_USER = User("local", "Mode local", Role.SUPERADMIN)


def store_for(cfg: AppConfig) -> UserStore:
    return UserStore(cfg.path("auth") / "users.db")


def sign_out() -> None:
    st.session_state.clear()


def _sign_in(user: User) -> None:
    st.session_state["auth_user"] = user.username
    st.session_state["auth_seen"] = time.time()


def _session_user(store: UserStore) -> User | None:
    """Re-read the account on every run, so a disabled or demoted user loses access at once."""
    username = st.session_state.get("auth_user")
    if not username:
        return None
    if time.time() - st.session_state.get("auth_seen", 0) > IDLE_SECONDS:
        sign_out()
        return None
    user = store.get(username)
    if user is None or not user.active:
        sign_out()
        return None
    st.session_state["auth_seen"] = time.time()
    return user


def _bootstrap_from_env(store: UserStore) -> None:
    name, password = os.environ.get("ATLAS_ADMIN_USER"), os.environ.get("ATLAS_ADMIN_PASSWORD")
    if name and password and store.is_empty():
        try:
            store.create_first_admin(name, password)
        except AuthError as exc:
            st.error(f"ATLAS_ADMIN_USER / ATLAS_ADMIN_PASSWORD refusés : {exc}")


def _card() -> st.delta_generator.DeltaGenerator:
    st.markdown('<style>[data-testid="stSidebar"]{display:none}</style>', unsafe_allow_html=True)
    column = st.columns([1, 1.1, 1])[1]
    column.image(str(BRAND / "logo.png"), width=260)
    return column


def _setup_screen(store: UserStore) -> None:
    with _card():
        st.subheader("Créer le premier administrateur")
        st.caption("Aucun compte n'existe encore. Ce compte pourra créer les autres.")
        with st.form("setup"):
            full_name = st.text_input("Nom complet")
            username = st.text_input("Identifiant", autocomplete="username")
            password = st.text_input(f"Mot de passe (au moins {MIN_PASSWORD} caractères)", type="password",
                                     autocomplete="new-password")
            again = st.text_input("Confirmer le mot de passe", type="password", autocomplete="new-password")
            if st.form_submit_button("Créer le compte", type="primary", width="stretch"):
                try:
                    if password != again:
                        raise AuthError("Les deux mots de passe diffèrent.")
                    _sign_in(store.create_first_admin(username, password, full_name))
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))


def _login_screen(store: UserStore) -> None:
    with _card():
        st.subheader("Connexion")
        with st.form("login"):
            username = st.text_input("Identifiant", autocomplete="username")
            password = st.text_input("Mot de passe", type="password", autocomplete="current-password")
            if st.form_submit_button("Se connecter", type="primary", width="stretch"):
                try:
                    _sign_in(store.authenticate(username, password))
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))
        st.caption("Accès réservé. Demandez un compte à votre administrateur.")


def _no_account_screen() -> None:
    _card().warning("Aucun compte. Définissez ATLAS_ADMIN_USER et ATLAS_ADMIN_PASSWORD, "
                    "ou lancez : python scripts/create_user.py <identifiant>")


def _change_screen(store: UserStore, user: User) -> None:
    with _card():
        st.subheader("Choisissez votre mot de passe")
        st.caption("Le mot de passe reçu est provisoire.")
        password_form(store, user)
        st.button("Se déconnecter", on_click=sign_out)


def password_form(store: UserStore, user: User) -> None:
    with st.form("change_password", clear_on_submit=True):
        current = st.text_input("Mot de passe actuel", type="password", autocomplete="current-password")
        new = st.text_input(f"Nouveau mot de passe (au moins {MIN_PASSWORD} caractères)", type="password",
                            autocomplete="new-password")
        again = st.text_input("Confirmer", type="password", autocomplete="new-password")
        if st.form_submit_button("Changer le mot de passe", type="primary"):
            try:
                if new != again:
                    raise AuthError("Les deux mots de passe diffèrent.")
                store.change_password(user.username, current, new)
                st.session_state["_flash"] = "Mot de passe changé."
                st.rerun()
            except AuthError as exc:
                st.error(str(exc))


def _gate(screen: Callable[[], None]) -> None:
    """Show ``screen`` alone (no menu, whatever the address) and end the run."""
    pages = [st.Page(screen, title="Connexion", default=True)]
    pages += [st.Page(screen, title="Connexion", url_path=path) for path in PATHS]
    st.navigation(pages, position="hidden").run()
    st.stop()


def require_user(cfg: AppConfig) -> User:
    """Return the signed-in user, or render the login screens and stop the run."""
    if not cfg.dashboard.auth_enabled:
        return LOCAL_USER
    store = store_for(cfg)
    _bootstrap_from_env(store)
    user = _session_user(store)
    if user is None:
        if not store.is_empty():
            _gate(lambda: _login_screen(store))
        elif cfg.dashboard.public_mode:  # a public server must not let the first visitor claim it
            _gate(_no_account_screen)
        else:
            _gate(lambda: _setup_screen(store))
    elif user.must_change:
        _gate(lambda: _change_screen(store, user))
    assert user is not None  # _gate never returns
    return user


def sidebar_account(user: User) -> None:
    with st.sidebar:
        st.markdown(f"**{user.full_name}**")
        st.caption(ROLE_LABELS[user.role])
        if user is not LOCAL_USER:
            st.button("Se déconnecter", on_click=sign_out, width="stretch")
        st.divider()
