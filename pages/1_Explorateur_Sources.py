import os

import pandas as pd
import streamlit as st

from core.db import list_user_files, save_user_file
from core.io_loader import (
    get_file_mtime,
    list_excel_sheets,
    list_sqlite_tables,
    load_dataframe,
)
from core.ui import require_auth

st.set_page_config(page_title="Explorateur de Sources", page_icon="", layout="wide")
require_auth()

current_user = st.session_state.user["username"]
st.title(" Exploration de Sources de Données")

col_left, col_right = st.columns([1, 2])

with col_left:
    mode = st.radio("Action :", ["Importer une nouvelle source", "Sources mémorisées"])

    if mode == "Importer une nouvelle source":
        uploaded = st.file_uploader(
            "Charger un fichier (.csv, .xlsx, .xls, .db, .sqlite)",
            type=["csv", "xlsx", "xls", "db", "sqlite"],
        )
        if uploaded is not None:
            ext = uploaded.name.rsplit(".", 1)[-1].lower()
            if st.button("Enregistrer et activer ce fichier", use_container_width=True):
                path = save_user_file(current_user, uploaded.name, uploaded.getvalue(), ext)
                st.session_state.active_file_path = path
                st.session_state.active_file_name = uploaded.name
                st.session_state.active_file_ext = ext
                st.session_state.active_subitem = None
                st.session_state.clean_df = None
                st.success(f"`{uploaded.name}` mémorisé pour `{current_user}`.")
    else:
        df_hist = list_user_files(current_user)
        if df_hist.empty:
            st.warning("Aucune source mémorisée pour ce compte.")
        else:
            st.dataframe(
                df_hist[["nom_fichier", "type_fichier", "date_import"]],
                use_container_width=True,
                hide_index=True,
            )
            choix = st.selectbox("Sélectionner une source :", df_hist["nom_fichier"].tolist())
            if st.button("Charger la source sélectionnée", use_container_width=True):
                row = df_hist[df_hist["nom_fichier"] == choix].iloc[0]
                st.session_state.active_file_path = row["chemin_fichier"]
                st.session_state.active_file_name = row["nom_fichier"]
                st.session_state.active_file_ext = row["type_fichier"]
                st.session_state.active_subitem = None
                st.session_state.clean_df = None

with col_right:
    file_path = st.session_state.active_file_path
    file_ext = st.session_state.active_file_ext
    file_name = st.session_state.active_file_name

    if not file_path or not os.path.exists(file_path):
        st.info("Importez ou sélectionnez une source à gauche pour explorer sa structure.")
        st.stop()

    st.subheader(f"Source active : `{file_name}`")
    mtime = get_file_mtime(file_path)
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