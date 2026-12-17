# Accounts, roles and data import

## Roles

| Role | Dashboard and exports | Import data | Manage accounts and journal |
|---|:---:|:---:|:---:|
| Super administrateur (`superadmin`) | ✓ | ✓ | ✓ |
| Responsable des données (`data_manager`) | ✓ | ✓ | — |
| Consultation (`viewer`) | ✓ | — | — |

Permissions are checked twice: the menu only shows allowed pages, and every account operation is
checked again in `retail_bi/auth/store.py`.

## First account

- **On your computer:** open the app. With no account yet, it asks you to create the super administrator.
- **On a server** (`public_mode = true`): set `ATLAS_ADMIN_USER` and `ATLAS_ADMIN_PASSWORD`, or run
  `python scripts/create_user.py <username>`. The setup form is disabled so that a visitor cannot claim the app.
- **Lost administrator password:** `python scripts/create_user.py <username>` from the server shell.

Other accounts are created in **Gestion → Utilisateurs**. They get a provisional password that must be
changed at first login.

## Security

- Passwords: at least 10 characters, stored as salted scrypt hashes in `data/auth/users.db` (never in Git).
- Five wrong passwords lock the account for five minutes. A session ends after 8 hours of inactivity, on
  page reload, or as soon as the account is disabled.
- A journal records logins, account changes, imports and cancellations.
- `auth_enabled = false` in `[dashboard]` removes the login (local demos and tests only).
- **Limits:** there is no HTTPS, two-factor authentication or password recovery by e-mail. On the internet,
  put the app behind an HTTPS reverse proxy.

## Importing data (Gestion → Importer des données)

1. **Add** rows to the batch: a file (CSV, Excel, SQLite, JSON; 50 MB), an API address (JSON or CSV, optional
   bearer token) or the manual forms. Columns are matched automatically, French names included, and can be
   corrected by hand. Choose *add / update* (same identifier = update) or *replace the whole source*.
2. **Check:** the batch goes through the same extraction, transformation and quality gate as the normal
   pipeline. Rejected rows are listed with their reason. The dashboard is not changed.
3. **Publish:** allowed only if the quality gate passes.

**Undo:** *Historique des imports → Annuler le dernier import* republishes the previous version. The last five
versions are kept in `data/imports/`.

Once an import is published, the command line, Prefect and `bootstrap.py` use the imported data too (no
stores API needed). `--dataset clean|dirty|corrupt` still forces the demo data.

The expected columns and value rules are in [06-data-contracts-and-quality.md](06-data-contracts-and-quality.md);
a CSV template for each source can be downloaded on the import page.

On a shared server (`public_mode = true`) the API import refuses private network addresses.
