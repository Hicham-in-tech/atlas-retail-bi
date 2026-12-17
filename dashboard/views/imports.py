"""Data import page: add rows from files, an API or forms, check them, publish, undo."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from components import ui

from retail_bi.auth import Permission, User, UserStore
from retail_bi.config import AppConfig
from retail_bi.contracts import SOURCE_FILES, SOURCES, Category, Segment, Status
from retail_bi.errors import RetailBIError
from retail_bi.ingest import readers, service, sources

SOURCE_LABELS = {"sales": "Ventes", "products": "Produits", "customers": "Clients", "stores": "Magasins"}
MODE_LABELS = {service.APPEND: "Ajouter / mettre à jour", service.REPLACE: "Remplacer toute la source"}


@st.cache_data(show_spinner=False, max_entries=8)
def _read_base(folder: str, name: str, stamp: float) -> pd.DataFrame:
    return service.read_source(Path(folder), name)


def _existing(cfg: AppConfig, name: str) -> pd.DataFrame:
    """Current rows of a source plus the ones waiting in the batch."""
    folder = service.base_dir(cfg)
    path = folder / SOURCE_FILES[name]
    frames = [_read_base(str(folder), name, path.stat().st_mtime)] if path.is_file() else []
    if name in st.session_state.get("imp_batch", {}):
        frames.append(st.session_state["imp_batch"][name].frame)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=list(SOURCES[name].columns))


def _add(name: str, frame: pd.DataFrame, mode: str) -> None:
    batch = st.session_state.setdefault("imp_batch", {})
    if name in batch:
        frame = pd.concat([batch[name].frame, frame], ignore_index=True)
    batch[name] = service.Batch(frame, mode)
    st.session_state.pop("imp_check", None)
    st.session_state["imp_round"] = st.session_state.get("imp_round", 0) + 1  # empties the upload widgets
    st.session_state["_flash"] = f"Ajouté au lot : {SOURCE_LABELS[name]}."
    st.rerun()


def _map_and_add(name: str, frame: pd.DataFrame, key: str) -> None:
    """Column mapping, preview and the button that puts the table in the batch."""
    schema = SOURCES[name]
    guess = readers.suggest_mapping(list(frame.columns), schema)
    st.markdown("**Correspondance des colonnes**")
    cells = st.columns(min(len(schema.columns), 4))
    mapping = {}
    for index, target in enumerate(schema.columns):
        options = list(frame.columns)
        mapping[target] = cells[index % len(cells)].selectbox(
            target, options, index=options.index(guess[target]) if guess[target] else None,
            placeholder="Choisir une colonne", key=f"{key}_{name}_{target}")
    mode = st.radio("Mode", list(MODE_LABELS), format_func=MODE_LABELS.__getitem__, horizontal=True,
                    key=f"{key}_mode")
    st.caption(f"{ui.fr_int(len(frame))} lignes lues. Aperçu :")
    st.dataframe(frame.head(5), hide_index=True, width="stretch")
    if st.button("Ajouter au lot", type="primary", key=f"{key}_add", disabled=not all(mapping.values())):
        _add(name, readers.apply_mapping(frame, schema, mapping), mode)


def _file_tab() -> None:
    name = st.selectbox("Type de données", list(SOURCE_LABELS), format_func=SOURCE_LABELS.__getitem__, key="file_source")
    template = ",".join(SOURCES[name].columns) + "\n"
    st.download_button("Télécharger le modèle CSV", template.encode("utf-8"), file_name=f"modele_{name}.csv",
                       mime="text/csv")
    uploaded = st.file_uploader("Fichier CSV, Excel, SQLite ou JSON (50 Mo maximum)", type=list(readers.EXTENSIONS),
                                key=f"upload_{st.session_state.get('imp_round', 0)}")
    if uploaded is None:
        return
    try:
        data = uploaded.getvalue()
        tables = readers.list_tables(data, uploaded.name)
        table = st.selectbox("Feuille ou table", tables) if tables else None
        frame = readers.read_table(data, uploaded.name, table)
    except RetailBIError as exc:
        st.error(str(exc))
        return
    _map_and_add(name, frame, "file")


def _api_tab(allow_private: bool) -> None:
    name = st.selectbox("Type de données", list(SOURCE_LABELS), format_func=SOURCE_LABELS.__getitem__, key="api_source")
    url = st.text_input("Adresse de l'API (réponse JSON ou CSV)", placeholder="https://exemple.com/api/ventes")
    token = st.text_input("Jeton d'accès (facultatif, non enregistré)", type="password")
    if st.button("Charger depuis l'API", disabled=not url):
        try:
            with st.spinner("Appel de l'API…"):
                st.session_state["imp_api"] = readers.fetch_api(url.strip(), token, allow_private)
        except RetailBIError as exc:
            st.session_state.pop("imp_api", None)
            st.error(str(exc))
    if "imp_api" in st.session_state:
        _map_and_add(name, st.session_state["imp_api"], "api")


def _pick(label: str, table: pd.DataFrame, key: str, name: str) -> str | None:
    labels = dict(zip(table[key].str.strip(), table[name].str.strip(), strict=False))
    return st.selectbox(label, sorted(labels), format_func=lambda i: f"{i} · {labels[i]}", key=f"pick_{key}")


def _manual_tab(cfg: AppConfig) -> None:
    name = st.radio("Que voulez-vous saisir ?", list(SOURCE_LABELS), format_func=SOURCE_LABELS.__getitem__,
                    horizontal=True, key="manual_source")
    key = SOURCES[name].primary_key
    existing = _existing(cfg, name)
    prefix = {"sales": "L", "products": "P", "customers": "C", "stores": "S"}[name]
    new_id = service.next_id(prefix, existing[key])
    row: dict[str, str] = {}
    try:
        with st.form(f"manual_{name}", clear_on_submit=True):
            st.caption(f"Nouvel identifiant : {new_id}")
            if name == "products":
                row = {"product_name": st.text_input("Nom du produit"),
                       "category": st.selectbox("Catégorie", [c.value for c in Category], format_func=ui.fr_category),
                       "unit_cost_mad": f"{st.number_input('Coût unitaire (MAD)', 0.01, 100000.0, 100.0, 10.0):.2f}"}
            elif name == "customers":
                row = {"customer_name": st.text_input("Nom du client"),
                       "segment": st.selectbox("Segment", [s.value for s in Segment], format_func=ui.fr_segment),
                       "city": st.text_input("Ville")}
            elif name == "stores":
                row = {"store_name": st.text_input("Nom du magasin"), "city": st.text_input("Ville"),
                       "region": st.text_input("Région")}
            else:
                start, end = service.current_period(cfg)
                left, right = st.columns(2)
                with left:
                    product = _pick("Produit", _existing(cfg, "products"), "product_id", "product_name")
                    customer = _pick("Client", _existing(cfg, "customers"), "customer_id", "customer_name")
                    store = _pick("Magasin", _existing(cfg, "stores"), "store_id", "store_name")
                with right:
                    day = st.date_input("Date de vente", value=end, format="DD/MM/YYYY")
                    quantity = st.number_input("Quantité", 1, 1000, 1)
                    price = st.number_input("Prix unitaire (MAD)", 0.01, 100000.0, 100.0, 10.0)
                    discount = st.number_input("Remise (%)", 0, 100, 0)
                    status = st.selectbox("Statut", [s.value for s in Status],
                                          format_func={"completed": "Terminée", "cancelled": "Annulée"}.__getitem__)
                st.caption(f"Période acceptée : {start:%d/%m/%Y} au {end:%d/%m/%Y} (modifiable à l'étape 2).")
                row = {"order_id": service.next_id("O", existing["order_id"]), "order_date": day.isoformat(),
                       "product_id": product or "", "customer_id": customer or "", "store_id": store or "",
                       "quantity": str(quantity), "unit_price_mad": f"{price:.2f}",
                       "discount_rate": f"{discount / 100:.2f}", "status": status}
            submitted = st.form_submit_button("Ajouter au lot", type="primary")
    except RetailBIError as exc:
        st.error(str(exc))
        return
    if submitted:
        if not all(str(v).strip() for v in row.values()):
            st.error("Tous les champs sont obligatoires.")
            return
        frame = pd.DataFrame([{key: new_id, **row}])[list(SOURCES[name].columns)]
        _add(name, frame, st.session_state.get("imp_batch", {}).get(name, service.Batch(frame)).mode)


def _batch_and_publish(cfg: AppConfig, store: UserStore, user: User) -> None:
    batch: dict[str, service.Batch] = st.session_state.get("imp_batch", {})
    st.subheader("2 · Lot à vérifier")
    if not batch:
        st.info("Le lot est vide : ajoutez des données à l'étape 1.")
        return
    for name, item in list(batch.items()):
        text, button = st.columns([5, 1])
        text.markdown(f"**{SOURCE_LABELS[name]}** — {ui.fr_int(len(item.frame))} ligne(s) · {MODE_LABELS[item.mode]}")
        if button.button("Retirer", key=f"drop_{name}", width="stretch"):
            del batch[name]
            st.session_state.pop("imp_check", None)
            st.rerun()

    start, end = service.current_period(cfg)
    left, right = st.columns(2)
    start = left.date_input("Ventes acceptées à partir du", value=start, format="DD/MM/YYYY")
    end = right.date_input("jusqu'au", value=end, format="DD/MM/YYYY")
    if st.button("Vérifier le lot", type="primary"):
        try:
            with st.spinner("Contrôles qualité en cours…"):
                st.session_state["imp_check"] = service.check(cfg, batch, (start, end), user.username), (start, end)
        except RetailBIError as exc:
            st.error(str(exc))
    if "imp_check" not in st.session_state:
        return
    result, checked_period = st.session_state["imp_check"]
    if checked_period != (start, end):
        st.info("La période a changé : vérifiez à nouveau.")
        return

    st.subheader("3 · Résultat de la vérification")
    a, b, c = st.columns(3)
    a.metric("Lignes reçues", ui.fr_int(sum(result.received.values())))
    b.metric("Lignes reçues rejetées", ui.fr_int(len(result.rejected)))
    c.metric("Ventes acceptées (total)", ui.fr_int(result.counts.get("accepted", 0)))
    if len(result.rejected):
        shown = result.rejected.assign(source=result.rejected["source"].map(SOURCE_LABELS),
                                       reason_code=result.rejected["reason_code"].map(lambda r: ui.REASONS_FR.get(r, r)))
        st.dataframe(shown.rename(columns={"source": "Source", "id": "Identifiant", "reason_code": "Motif"}),
                     hide_index=True, width="stretch")
    if not result.ok:
        st.error(f"Publication impossible. Les données actuelles restent en place. Détail : {result.error}")
        return
    accept = True
    if len(result.rejected):
        accept = st.checkbox("Publier quand même : les lignes rejetées seront mises en quarantaine.")
    else:
        st.success("Toutes les lignes reçues passent les contrôles.")
    if st.button("Publier dans le tableau de bord", type="primary", disabled=not accept):
        try:
            with st.spinner("Publication…"):
                snapshot = service.publish(cfg, result.version)
        except RetailBIError as exc:
            st.error(str(exc))
            return
        summary = ", ".join(f"{SOURCE_LABELS[n]} {count}" for n, count in result.received.items())
        store.log(user.username, "import_publie", f"{summary} → {snapshot}")
        st.session_state.pop("imp_batch", None)
        st.session_state.pop("imp_check", None)
        st.session_state["_flash"] = "Données publiées : le tableau de bord est à jour."
        st.rerun()


def _history(cfg: AppConfig, store: UserStore, user: User) -> None:
    with st.expander("Historique des imports"):
        past = service.history(cfg)
        if not past:
            st.caption("Aucun import publié.")
            return
        active = sources.active_version(cfg)
        st.dataframe(pd.DataFrame([{
            "Date": datetime.fromisoformat(m["at"]).astimezone().strftime("%d/%m/%Y %H:%M"), "Par": m["user"],
            "Contenu": ", ".join(f"{SOURCE_LABELS[n]} : {s['rows']}" for n, s in m["summary"].items()),
            "En service": "✓" if m["version"] == active else ""} for m in past]), hide_index=True, width="stretch")
        if active is None:
            return
        sure = st.checkbox("Je veux revenir à l'état précédant le dernier import")
        if st.button("Annuler le dernier import", disabled=not sure):
            try:
                with st.spinner("Retour à la version précédente…"):
                    snapshot = service.undo_last(cfg)
            except RetailBIError as exc:
                st.error(str(exc))
                return
            store.log(user.username, "import_annule", snapshot)
            st.session_state["_flash"] = "Dernier import annulé."
            st.rerun()


def render(cfg: AppConfig, store: UserStore, user: User) -> None:
    st.title("Importer des données")
    if not user.can(Permission.IMPORT):
        st.error("Accès réservé aux responsables des données.")
        return
    version = sources.active_version(cfg)
    meta = sources.read_meta(cfg, version) if version else None
    st.markdown(f'<span class="atlas-badge">En service : '
                f'{"données importées" if meta else "données de démonstration"}</span>', unsafe_allow_html=True)
    st.caption("Rien ne change dans le tableau de bord tant que vous n'avez pas publié.")

    st.subheader("1 · Ajouter des données")
    files, api, manual = st.tabs(["Fichier", "API", "Saisie manuelle"])
    with files:
        _file_tab()
    with api:
        _api_tab(allow_private=not cfg.dashboard.public_mode)
    with manual:
        _manual_tab(cfg)
    _batch_and_publish(cfg, store, user)
    _history(cfg, store, user)
