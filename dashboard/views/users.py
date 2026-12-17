"""User management (super administrator only). Permissions are enforced again by ``UserStore``."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from retail_bi.auth import MIN_PASSWORD, ROLE_LABELS, AuthError, Permission, Role, User, UserStore

_ACTIONS = {
    "connexion": "Connexion", "connexion_refusee": "Connexion refusée", "compte_cree": "Compte créé",
    "compte_modifie": "Compte modifié", "compte_supprime": "Compte supprimé",
    "mot_de_passe_reinitialise": "Mot de passe réinitialisé", "mot_de_passe_change": "Mot de passe changé",
    "premier_administrateur": "Premier administrateur", "compte_restaure_en_console": "Compte restauré (console)",
    "import_publie": "Import publié", "import_annule": "Import annulé",
}


def _when(iso: str | None) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%d/%m/%Y %H:%M") if iso else "—"


def _done(message: str) -> None:
    st.session_state["_flash"] = message
    st.rerun()


def render(store: UserStore, actor: User) -> None:
    st.title("Utilisateurs et accès")
    if not actor.can(Permission.MANAGE_USERS):
        st.error("Accès réservé au super administrateur.")
        return
    users = store.users(actor)
    st.dataframe(pd.DataFrame([{"Identifiant": u.username, "Nom": u.full_name, "Rôle": ROLE_LABELS[u.role],
                                "Statut": "Actif" if u.active else "Désactivé",
                                "Dernière connexion": _when(u.last_login)} for u in users]),
                 hide_index=True, width="stretch")

    create, manage, journal = st.tabs(["Créer un compte", "Gérer un compte", "Journal d'activité"])
    with create, st.form("create_user", clear_on_submit=True):
        full_name = st.text_input("Nom complet")
        username = st.text_input("Identifiant")
        role = st.selectbox("Rôle", list(Role), index=2, format_func=ROLE_LABELS.__getitem__)
        password = st.text_input(f"Mot de passe provisoire (au moins {MIN_PASSWORD} caractères)", type="password")
        st.caption("La personne devra le changer à sa première connexion.")
        if st.form_submit_button("Créer le compte", type="primary"):
            try:
                created = store.create(actor, username, full_name, role, password)
                _done(f"Compte « {created.username} » créé.")
            except AuthError as exc:
                st.error(str(exc))

    with manage:
        names = [u.username for u in users]
        chosen = st.selectbox("Compte", names, key="manage_user")
        target = next((u for u in users if u.username == chosen), None)
        if target is not None:
            left, right = st.columns(2)
            with left, st.form(f"edit_{target.username}"):
                role = st.selectbox("Rôle", list(Role), index=list(Role).index(target.role),
                                    format_func=ROLE_LABELS.__getitem__)
                active = st.checkbox("Compte actif", value=target.active)
                if st.form_submit_button("Enregistrer"):
                    try:
                        store.update(actor, target.username, role, active)
                        _done("Compte mis à jour.")
                    except AuthError as exc:
                        st.error(str(exc))
            with right, st.form(f"reset_{target.username}", clear_on_submit=True):
                password = st.text_input("Nouveau mot de passe provisoire", type="password")
                if st.form_submit_button("Réinitialiser le mot de passe"):
                    try:
                        store.reset_password(actor, target.username, password)
                        _done("Mot de passe réinitialisé.")
                    except AuthError as exc:
                        st.error(str(exc))
            if target.username != actor.username:
                sure = st.checkbox(f"Je confirme la suppression de « {target.username} »", key=f"sure_{target.username}")
                if st.button("Supprimer le compte", disabled=not sure):
                    try:
                        store.delete(actor, target.username)
                        _done("Compte supprimé.")
                    except AuthError as exc:
                        st.error(str(exc))

    with journal:
        st.dataframe(pd.DataFrame([{"Date": _when(e["at"]), "Utilisateur": e["username"],
                                    "Action": _ACTIONS.get(e["action"], e["action"]), "Détail": e["detail"]}
                                   for e in store.audit_entries(actor)]), hide_index=True, width="stretch")
