from __future__ import annotations

from pathlib import Path

import pytest

from retail_bi.auth import AuthError, Permission, Role, UserStore

PASSWORD = "correct-horse-9"


@pytest.fixture
def store(tmp_path: Path) -> UserStore:
    return UserStore(tmp_path / "users.db")


def test_first_admin_only_once_and_password_is_not_stored(store: UserStore) -> None:
    admin = store.create_first_admin("Boss", PASSWORD)
    assert admin.username == "boss" and admin.role is Role.SUPERADMIN
    assert PASSWORD.encode() not in store.path.read_bytes()
    with pytest.raises(AuthError):
        store.create_first_admin("other", PASSWORD)


def test_roles_grant_only_their_permissions(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    manager = store.create(admin, "data", "Data", Role.DATA_MANAGER, PASSWORD)
    viewer = store.create(admin, "view", "View", Role.VIEWER, PASSWORD)
    assert all(admin.can(p) for p in Permission)
    assert manager.can(Permission.IMPORT) and not manager.can(Permission.MANAGE_USERS)
    assert viewer.can(Permission.VIEW) and not viewer.can(Permission.IMPORT)
    assert manager.must_change and viewer.must_change
    for actor in (manager, viewer):
        with pytest.raises(AuthError):
            store.create(actor, "intrus", "X", Role.SUPERADMIN, PASSWORD)


def test_last_super_administrator_cannot_be_removed(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    with pytest.raises(AuthError):
        store.update(admin, "boss", Role.VIEWER, True)
    with pytest.raises(AuthError):
        store.update(admin, "boss", Role.SUPERADMIN, False)
    with pytest.raises(AuthError):
        store.delete(admin, "boss")


def test_demoted_administrator_loses_rights_at_once(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    second = store.create(admin, "second", "S", Role.SUPERADMIN, PASSWORD)
    store.update(admin, "second", Role.VIEWER, True)
    with pytest.raises(AuthError):
        store.users(second)  # the old object still says superadmin


def test_wrong_passwords_lock_the_account(store: UserStore) -> None:
    store.create_first_admin("boss", PASSWORD)
    assert store.authenticate("boss", PASSWORD).username == "boss"
    for _ in range(5):
        with pytest.raises(AuthError, match="incorrect"):
            store.authenticate("boss", "wrong-password")
    with pytest.raises(AuthError, match="bloqué"):
        store.authenticate("boss", PASSWORD)
    store.recover("boss", "another-password-1")
    assert store.authenticate("boss", "another-password-1")


def test_disabled_account_and_short_password_are_refused(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    with pytest.raises(AuthError):
        store.create(admin, "view", "V", Role.VIEWER, "short")
    store.create(admin, "view", "V", Role.VIEWER, PASSWORD)
    store.update(admin, "view", Role.VIEWER, False)
    with pytest.raises(AuthError):
        store.authenticate("view", PASSWORD)


def test_password_change_clears_the_forced_change(store: UserStore) -> None:
    admin = store.create_first_admin("boss", PASSWORD)
    store.create(admin, "view", "V", Role.VIEWER, PASSWORD)
    store.change_password("view", PASSWORD, "my-own-password")
    assert not store.authenticate("view", "my-own-password").must_change
