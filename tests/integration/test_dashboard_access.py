"""Login wall and role-based pages in the running dashboard."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from retail_bi.auth import Role, UserStore

pytestmark = pytest.mark.integration
APP = str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py")
PASSWORD = "correct-horse-9"


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> UserStore:
    monkeypatch.setenv("ATLAS_WAREHOUSE_DIR", str(tmp_path / "empty"))
    monkeypatch.setenv("RETAIL_BI__PATHS__AUTH", str(tmp_path / "auth"))
    monkeypatch.setenv("RETAIL_BI__PATHS__IMPORTS", str(tmp_path / "imports"))
    monkeypatch.delenv("ATLAS_ADMIN_USER", raising=False)
    return UserStore(tmp_path / "auth" / "users.db")


def _run(username: str | None = None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    if username:
        at.session_state["auth_user"] = username
        at.session_state["auth_seen"] = 4_000_000_000.0
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_first_run_asks_for_an_administrator(store: UserStore) -> None:
    at = _run()
    assert not at.metric and [b.label for b in at.button] == ["Créer le compte"]


def test_nothing_is_shown_before_login_then_login_works(store: UserStore) -> None:
    store.create_first_admin("boss", PASSWORD)
    at = _run()
    assert not at.metric and not at.sidebar.selectbox
    at.text_input[0].set_value("boss")
    at.text_input[1].set_value(PASSWORD)
    at.button[0].click().run()
    assert not at.exception and len(at.metric) == 8


def test_viewer_sees_the_dashboard_and_new_accounts_must_change_password(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    store.create(admin, "view", "Voir", Role.VIEWER, PASSWORD)
    assert not _run("view").metric  # provisional password
    store.change_password("view", PASSWORD, "my-own-password")
    assert len(_run("view").metric) == 8


def test_disabled_account_is_signed_out(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    store.create(admin, "view", "Voir", Role.VIEWER, PASSWORD)
    store.update(admin, "view", Role.VIEWER, False)
    assert not _run("view").metric


def _page(role: str, page: str, folder: str, dashboard: str) -> None:
    import sys
    from pathlib import Path

    sys.path.insert(0, dashboard)
    from views import imports, users

    from retail_bi.auth import Role, User, UserStore
    from retail_bi.config import load_config

    cfg = load_config(overrides={"paths": {"auth": folder, "imports": folder + "/imports"}})
    store = UserStore(Path(folder) / "users.db")
    if store.is_empty():
        store.create_first_admin("boss", "correct-horse-9")
    admin = store.get("boss")
    assert admin is not None
    user = admin if role == "superadmin" else User("x", "X", Role(role))
    if page == "users":
        users.render(store, user)
    else:
        imports.render(cfg, store, user)


@pytest.mark.parametrize(("role", "page", "allowed"), [
    ("superadmin", "users", True), ("data_manager", "users", False), ("viewer", "users", False),
    ("superadmin", "imports", True), ("data_manager", "imports", True), ("viewer", "imports", False),
])
def test_management_pages_check_the_role(tmp_path: Path, role: str, page: str, allowed: bool) -> None:
    dashboard = str(Path(APP).parent)
    at = AppTest.from_function(_page, args=(role, page, str(tmp_path), dashboard), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert bool(at.error) is not allowed
