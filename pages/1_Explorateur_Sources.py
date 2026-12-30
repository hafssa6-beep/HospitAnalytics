import os

import pandas as pd
import streamlit as st

from core.db import list_user_files, save_user_file
from core.io_loader import (
    detect_csv_format,
    get_file_mtime,
    list_excel_sheets,
    list_sqlite_tables,
    load_dataframe,
)
from core.etl import audit_dataframe
from core.ui import require_auth

st.set_page_config(page_title="Explorateur de Sources", page_icon="", layout="wide")
require_auth()

MAX_RECOMMENDED_FILE_SIZE = 50 * 1024 * 1024


def reset_pipeline_state() -> None:
    """Efface les données et indicateurs dérivés de la source précédente."""
    st.session_state.raw_df = None
    st.session_state.raw_audit = None
    st.session_state.raw_audit_source = None
    st.session_state.clean_df = None
    st.session_state.kpi_mapping = None
    st.session_state.pop("kpi_dataset_fp", None)
    st.session_state.pop("etl_transformation_log", None)
    st.session_state.pop("etl_overwrite_pending", None)


def activate_source(path: str, filename: str, file_ext: str) -> None:
    reset_pipeline_state()
    st.session_state.active_file_path = path
    st.session_state.active_file_name = filename
    st.session_state.active_file_ext = file_ext
    st.session_state.active_subitem = None


def format_file_size(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} Mo"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} Ko"
    return f"{size_bytes} octets"


current_user = st.session_state.user["username"]
st.title("Exploration des sources de données")

col_left, col_right = st.columns([1, 2], gap="large")

with col_left:
    st.subheader("Sources")
    mode = st.radio("Action :", ["Importer", "Historique"])

    if mode == "Importer":
        uploaded = st.file_uploader(
            "Charger un fichier (.csv, .xlsx, .xls, .db, .sqlite)",
            type=["csv", "xlsx", "xls", "db", "sqlite"],
        )
        if uploaded is not None:
            ext = uploaded.name.rsplit(".", 1)[-1].lower()
            st.caption(f"Fichier : **{uploaded.name}** · {format_file_size(uploaded.size)}")
            if uploaded.size > MAX_RECOMMENDED_FILE_SIZE:
                st.warning(
                    "Ce fichier dépasse la taille recommandée de 50 Mo. "
                    "Son import et son aperçu peuvent être lents."
                )
            if st.button("Enregistrer et activer ce fichier", use_container_width=True):
                path = save_user_file(current_user, uploaded.name, uploaded.getvalue(), ext)
                activate_source(path, uploaded.name, ext)
                st.success(f"`{uploaded.name}` mémorisé pour `{current_user}`.")
    else:
        df_hist = list_user_files(current_user)
        if df_hist.empty:
            st.warning("Aucune source mémorisée pour ce compte.")
        else:
            choix = st.selectbox(
                "Sélectionner une source :",
                df_hist["nom_fichier"].tolist(),
            )
            selected = df_hist[df_hist["nom_fichier"] == choix].iloc[0]
            st.caption(
                f"Type : **{str(selected['type_fichier']).upper()}** · "
                f"Import : {selected['date_import']}"
            )
            if st.button("Charger la source sélectionnée", use_container_width=True):
                activate_source(
                    selected["chemin_fichier"],
                    selected["nom_fichier"],
                    selected["type_fichier"],
                )

with col_right:
    file_path = st.session_state.active_file_path
    file_ext = st.session_state.active_file_ext
    file_name = st.session_state.active_file_name

    if not file_path:
        st.info("Importez ou sélectionnez une source à gauche pour explorer sa structure.")
        st.stop()
    if not os.path.isfile(file_path):
        if file_ext in ("db", "sqlite"):
            st.error(
                f"La base SQLite référencée « {file_name} » est introuvable sur le disque. "
                "Réimportez-la ou choisissez une autre source dans l’historique."
            )
        else:
            st.error(
                f"Le fichier référencé « {file_name} » est introuvable sur le disque. "
                "Réimportez-le ou choisissez une autre source dans l’historique."
            )
        st.stop()

    st.subheader(f"Source active : {file_name}")
    mtime = get_file_mtime(file_path)
    file_size = os.path.getsize(file_path)
    metadata = st.columns(3)
    with metadata[0]:
        with st.container(border=True):
            st.caption("Type de fichier")
            st.write(f"**{file_ext.upper()}**")
    with metadata[1]:
        with st.container(border=True):
            st.caption("Taille")
            st.write(f"**{format_file_size(file_size)}**")
    encoding = "Non applicable"
    delimiter = None
    if file_ext == "csv":
        try:
            encoding, delimiter = detect_csv_format(file_path, mtime)
        except OSError as exc:
            st.error(f"Impossible de lire les métadonnées du CSV : {exc}")
            st.stop()
    with metadata[2]:
        with st.container(border=True):
            st.caption("Encodage")
            st.write(f"**{encoding}**")
    if delimiter is not None:
        delimiter_label = {"\t": "tabulation", ",": "virgule", ";": "point-virgule"}[delimiter]
        st.caption(f"Séparateur CSV détecté : **{delimiter_label}**")
    if file_size > MAX_RECOMMENDED_FILE_SIZE:
        st.warning(
            "Ce fichier dépasse la taille recommandée de 50 Mo. "
            "Son chargement et son analyse peuvent être lents."
        )

    subitem = None

    if file_ext in ("db", "sqlite"):
        tables = list_sqlite_tables(file_path, mtime)
        if tables:
            subitem = st.selectbox("Table SQLite :", tables)
        else:
            st.warning("Aucune table détectée dans cette base.")
            st.stop()
    elif file_ext in ("xlsx", "xls"):
        sheets = list_excel_sheets(file_path, mtime)
        subitem = st.selectbox("Feuille Excel :", sheets) if len(sheets) > 1 else sheets[0]

    df, err = load_dataframe(file_path, file_ext, mtime, subitem)
    if err:
        st.error(err)
        st.stop()

    raw_source_key = (file_path, file_ext, mtime, subitem)
    if st.session_state.get("raw_audit_source") != raw_source_key:
        st.session_state.raw_audit = audit_dataframe(df)
        st.session_state.raw_audit_source = raw_source_key

    st.session_state.raw_df = df
    st.session_state.active_subitem = subitem

    m1, m2, m3 = st.columns(3)
    m1.metric("Enregistrements (lignes)", df.shape[0])
    m2.metric("Attributs (colonnes)", df.shape[1])
    m3.metric("Doublons exacts", int(df.duplicated().sum()))

    st.markdown("#### Aperçu des données brutes")
    st.dataframe(df.head(500), use_container_width=True)

    with st.expander("Structure et schéma des colonnes"):
        schema_df = pd.DataFrame({
            "Colonne": df.columns,
            "Type de données": df.dtypes.astype(str).values,
            "Non-nuls": df.notna().sum().values,
            "Manquants": df.isna().sum().values,
        })
        st.dataframe(schema_df, use_container_width=True, hide_index=True)