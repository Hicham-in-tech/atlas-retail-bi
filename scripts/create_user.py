"""Create (or recover) a super administrator from the server shell.

Usage: ``python scripts/create_user.py <username>`` — the password is asked, or read from
``ATLAS_ADMIN_PASSWORD``.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from retail_bi.auth import AuthError, UserStore
from retail_bi.config import load_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crée ou restaure un super administrateur.")
    parser.add_argument("username")
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args(argv)
    password = os.environ.get("ATLAS_ADMIN_PASSWORD") or getpass.getpass("Mot de passe : ")
    try:
        user = UserStore(load_config(args.config).path("auth") / "users.db").recover(args.username, password)
    except AuthError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"OK : {user.username} est super administrateur.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
