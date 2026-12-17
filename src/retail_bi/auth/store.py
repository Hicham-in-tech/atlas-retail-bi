"""Accounts in a local SQLite file: scrypt password hashes, three roles, lockout and audit log.

Every management method takes the acting user and checks the permission here, so a page bug cannot
give a role more rights than it has.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from retail_bi.errors import RetailBIError

MIN_PASSWORD = 10
MAX_FAILURES = 5
LOCK_FOR = timedelta(minutes=5)
_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY, full_name TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT, created_at TEXT NOT NULL, last_login TEXT);
CREATE TABLE IF NOT EXISTS audit (at TEXT NOT NULL, username TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
"""


class AuthError(RetailBIError):
    """Refused account operation; the message is meant to be shown to the user (French)."""


class Role(StrEnum):
    SUPERADMIN = "superadmin"
    DATA_MANAGER = "data_manager"
    VIEWER = "viewer"


ROLE_LABELS = {Role.SUPERADMIN: "Super administrateur", Role.DATA_MANAGER: "Responsable des données",
               Role.VIEWER: "Consultation"}


class Permission(StrEnum):
    VIEW = "view"
    IMPORT = "import"
    MANAGE_USERS = "manage_users"


_GRANTS: dict[Role, frozenset[Permission]] = {Role.SUPERADMIN: frozenset(Permission),
           Role.DATA_MANAGER: frozenset({Permission.VIEW, Permission.IMPORT}),
           Role.VIEWER: frozenset({Permission.VIEW})}


@dataclass(frozen=True, slots=True)
class User:
    username: str
    full_name: str
    role: Role
    active: bool = True
    must_change: bool = False
    last_login: str | None = None

    def can(self, permission: Permission) -> bool:
        return self.active and permission in _GRANTS[self.role]


def _hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return f"{salt.hex()}${digest.hex()}"


def _matches(password: str, stored: str) -> bool:
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(_hash(password, bytes.fromhex(salt)), stored)


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"Le mot de passe doit contenir au moins {MIN_PASSWORD} caractères.")


def _user(row: sqlite3.Row) -> User:
    return User(row["username"], row["full_name"], Role(row["role"]), bool(row["active"]), bool(row["must_change"]),
                row["last_login"])


def _now() -> datetime:
    return datetime.now(UTC)


class UserStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:  # one transaction per block
                yield db
        finally:
            db.close()

    # -- audit ---------------------------------------------------------------------------------
    def log(self, username: str, action: str, detail: str = "") -> None:
        with self._db() as db:
            db.execute("INSERT INTO audit VALUES (?, ?, ?, ?)", (_now().isoformat(), username, action, detail))

    def audit_entries(self, actor: User, limit: int = 200) -> list[dict[str, str]]:
        self._require(actor)
        with self._db() as db:
            rows = db.execute("SELECT * FROM audit ORDER BY at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    # -- accounts ------------------------------------------------------------------------------
    def is_empty(self) -> bool:
        with self._db() as db:
            return int(db.execute("SELECT COUNT(*) FROM users").fetchone()[0]) == 0

    def get(self, username: str) -> User | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return _user(row) if row else None

    def _insert(self, username: str, full_name: str, role: Role, password: str, must_change: bool) -> User:
        username = username.strip().lower()
        if not _USERNAME.match(username):
            raise AuthError("Identifiant : 3 à 32 caractères (lettres, chiffres, point, tiret).")
        _check_password(password)
        try:
            with self._db() as db:
                db.execute("INSERT INTO users (username, full_name, role, password_hash, must_change, created_at) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (username, full_name.strip() or username, role.value, _hash(password), int(must_change),
                            _now().isoformat()))
        except sqlite3.IntegrityError as exc:
            raise AuthError(f"L'identifiant « {username} » existe déjà.") from exc
        return User(username, full_name.strip() or username, role, True, must_change)

    def create_first_admin(self, username: str, password: str, full_name: str = "") -> User:
        """Only possible while no account exists."""
        if not self.is_empty():
            raise AuthError("Un compte existe déjà.")
        user = self._insert(username, full_name, Role.SUPERADMIN, password, must_change=False)
        with self._db() as db:
            db.execute("UPDATE users SET last_login = ? WHERE username = ?", (_now().isoformat(), user.username))
        self.log(user.username, "premier_administrateur")
        return user

    def recover(self, username: str, password: str) -> User:
        """Create or restore a super administrator. For the server shell only, never called by a page."""
        username = username.strip().lower()
        existing = self.get(username)
        if existing is None:
            user = self._insert(username, username, Role.SUPERADMIN, password, must_change=False)
        else:
            _check_password(password)
            with self._db() as db:
                db.execute("UPDATE users SET password_hash = ?, role = ?, active = 1, failures = 0, "
                           "locked_until = NULL, must_change = 0 WHERE username = ?",
                           (_hash(password), Role.SUPERADMIN.value, username))
            user = User(username, existing.full_name, Role.SUPERADMIN)
        self.log(username, "compte_restaure_en_console")
        return user

    def create(self, actor: User,username: str, full_name: str, role: Role, password: str) -> User:
        self._require(actor)
        user = self._insert(username, full_name, role, password, must_change=True)
        self.log(actor.username, "compte_cree", f"{user.username} ({role.value})")
        return user

    def users(self, actor: User) -> list[User]:
        self._require(actor)
        with self._db() as db:
            return [_user(row) for row in db.execute("SELECT * FROM users ORDER BY username").fetchall()]

    def update(self, actor: User, username: str, role: Role, active: bool) -> None:
        self._require(actor)
        self._keep_one_admin(username, keeps_admin=active and role is Role.SUPERADMIN)
        with self._db() as db:
            db.execute("UPDATE users SET role = ?, active = ?, failures = 0, locked_until = NULL WHERE username = ?",
                       (role.value, int(active), username))
        self.log(actor.username, "compte_modifie", f"{username}: {role.value}, {'actif' if active else 'désactivé'}")

    def reset_password(self, actor: User, username: str, password: str) -> None:
        self._require(actor)
        _check_password(password)
        with self._db() as db:
            db.execute("UPDATE users SET password_hash = ?, must_change = 1, failures = 0, locked_until = NULL "
                       "WHERE username = ?", (_hash(password), username))
        self.log(actor.username, "mot_de_passe_reinitialise", username)

    def delete(self, actor: User, username: str) -> None:
        self._require(actor)
        if username == actor.username:
            raise AuthError("Vous ne pouvez pas supprimer votre propre compte.")
        self._keep_one_admin(username, keeps_admin=False)
        with self._db() as db:
            db.execute("DELETE FROM users WHERE username = ?", (username,))
        self.log(actor.username, "compte_supprime", username)

    def change_password(self, username: str, current: str, new: str) -> None:
        with self._db() as db:
            row = db.execute("SELECT password_hash FROM users WHERE username = ?", (username,)).fetchone()
        if row is None or not _matches(current, row["password_hash"]):
            raise AuthError("Mot de passe actuel incorrect.")
        _check_password(new)
        if new == current:
            raise AuthError("Choisissez un mot de passe différent de l'actuel.")
        with self._db() as db:
            db.execute("UPDATE users SET password_hash = ?, must_change = 0 WHERE username = ?", (_hash(new), username))
        self.log(username, "mot_de_passe_change")

    def authenticate(self, username: str, password: str) -> User:
        """Return the user, or raise. Five wrong passwords lock the account for five minutes."""
        username = username.strip().lower()
        refused = AuthError("Identifiant ou mot de passe incorrect.")
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            _hash(password)  # same work as for a real account
            raise refused
        if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > _now():
            raise AuthError("Compte bloqué après plusieurs essais. Réessayez dans quelques minutes.")
        if not _matches(password, row["password_hash"]) or not row["active"]:
            failures = row["failures"] + 1
            locked = (_now() + LOCK_FOR).isoformat() if failures >= MAX_FAILURES else None
            with self._db() as db:
                db.execute("UPDATE users SET failures = ?, locked_until = ? WHERE username = ?",
                           (0 if locked else failures, locked, username))
            self.log(username, "connexion_refusee")
            raise refused
        with self._db() as db:
            db.execute("UPDATE users SET failures = 0, locked_until = NULL, last_login = ? WHERE username = ?",
                       (_now().isoformat(), username))
        self.log(username, "connexion")
        return _user(row)

    # -- guards --------------------------------------------------------------------------------
    def _require(self, actor: User) -> None:
        fresh = self.get(actor.username)  # the role may have changed since the session started
        if fresh is None or not fresh.can(Permission.MANAGE_USERS):
            raise AuthError("Action réservée au super administrateur.")

    def _keep_one_admin(self, username: str, keeps_admin: bool) -> None:
        if keeps_admin:
            return
        with self._db() as db:
            others = db.execute("SELECT COUNT(*) FROM users WHERE role = ? AND active = 1 AND username != ?",
                                (Role.SUPERADMIN.value, username)).fetchone()[0]
        if not others:
            raise AuthError("Il doit rester au moins un super administrateur actif.")
