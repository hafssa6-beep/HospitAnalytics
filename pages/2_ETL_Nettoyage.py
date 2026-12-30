import re

import streamlit as st
import pandas as pd

from core.etl import apply_etl_pipeline, audit_dataframe
from core.ui import require_auth

st.set_page_config(page_title="ETL & Nettoyage", page_icon="", layout="wide")
require_auth()

st.title("Pipeline ETL & qualité des données")

if st.session_state.raw_df is None:
    st.warning("Aucun dataset chargé. Rendez-vous d'abord sur **Explorateur de Sources**.")
    st.stop()

raw_df = st.session_state.raw_df
if st.session_state.get("raw_audit") is None:
    st.session_state.raw_audit = audit_dataframe(raw_df)
audit = st.session_state.raw_audit


def default_date_columns(columns: pd.Index) -> list:
    """Sélectionne les noms de colonnes explicitement liés à des dates."""
    date_tokens = {"date", "datetime", "timestamp", "birth"}
    identifier_tokens = {
        "id", "identifier", "identifiant", "postcode", "postal", "zip",
        "phone", "telephone", "tel", "number",
    }
    selected = []
    for column in columns:
        name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(column))
        tokens = set(re.findall(r"[a-z0-9]+", name.lower()))
        if tokens.intersection(date_tokens) and not tokens.intersection(identifier_tokens):
            selected.append(column)
    return selected

st.subheader("1. Audit avant")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Lignes", audit["rows"])
c2.metric("Colonnes", audit["cols"])
c3.metric("Valeurs manquantes", f"{audit['total_missing']} ({audit['pct_missing']}%)")
c4.metric("Doublons", audit["duplicates"])

with st.expander("Détail par colonne", expanded=False):
    missing_by_col = audit["missing_by_col"].sort_values("% Manquant", ascending=False)
    st.dataframe(missing_by_col, use_container_width=True, hide_index=True)

st.markdown("---")
st.subheader("2. Paramètres ETL")

col1, col2 = st.columns(2)
with col1:
    drop_dups = st.checkbox("Supprimer les doublons exacts", value=True)
    trim_str = st.checkbox("Supprimer les espaces superflus (texte)", value=True)
    date_cols = st.multiselect(
        "Colonnes à normaliser en date (datetime) :",
        options=list(raw_df.columns),
        default=default_date_columns(raw_df.columns),
    )

with col2:
    num_strat = st.selectbox(
        "Imputation valeurs manquantes (numériques) :",
        ["Médiane", "Moyenne", "Zéro", "Supprimer les lignes", "Ne rien faire"],
    )
    txt_strat = st.selectbox(
        "Imputation valeurs manquantes (textuelles) :",
        ["Inconnu", "Mode", "Supprimer les lignes", "Ne rien faire"],
    )


def execute_pipeline() -> None:
    transformation_log = []
    clean_df = apply_etl_pipeline(
        raw_df,
        drop_duplicates=drop_dups,
        numeric_strategy=num_strat,
        text_strategy=txt_strat,
        date_columns=date_cols,
        trim_strings=trim_str,
        transformation_log=transformation_log,
    )
    st.session_state.clean_df = clean_df
    st.session_state.etl_transformation_log = transformation_log
    st.session_state.pop("etl_overwrite_pending", None)
    st.success(f"Pipeline exécuté : {len(raw_df)} lignes -> {len(clean_df)} lignes propres.")

if st.session_state.clean_df is None:
    st.session_state.etl_transformation_log = []
    if st.button("Exécuter le nettoyage ETL", type="primary", use_container_width=True):
        execute_pipeline()
elif st.session_state.get("etl_overwrite_pending", False):
    st.warning("Un nettoyage existe déjà. Confirmez son remplacement pour lancer le nouveau pipeline.")
    confirm_col, cancel_col = st.columns(2)
    with confirm_col:
        if st.button("Confirmer le remplacement", type="primary", use_container_width=True):
            execute_pipeline()
    with cancel_col:
        if st.button("Annuler", use_container_width=True):
            st.session_state.etl_overwrite_pending = False
            st.rerun()
else:
    st.warning("Un nettoyage existe déjà. Il ne sera pas écrasé sans confirmation.")
    if st.button("Préparer le remplacement du nettoyage", use_container_width=True):
        st.session_state.etl_overwrite_pending = True
        st.rerun()

if st.session_state.clean_df is not None:
    clean_df = st.session_state.clean_df
    clean_audit = audit_dataframe(clean_df)

    st.markdown("---")
    st.subheader("3. Bilan après")
    r1, r2, r3 = st.columns(3)
    r1.metric(
        "Lignes conservées",
        clean_audit["rows"],
        delta=clean_audit["rows"] - audit["rows"],
        delta_color="off",
    )
    r2.metric(
        "Valeurs manquantes",
        clean_audit["total_missing"],
        delta=clean_audit["total_missing"] - audit["total_missing"],
        delta_color="inverse",
    )
    r3.metric(
        "Doublons restants",
        clean_audit["duplicates"],
        delta=clean_audit["duplicates"] - audit["duplicates"],
        delta_color="inverse",
    )

    st.dataframe(clean_df.head(300), use_container_width=True)

    st.markdown("#### Journal des transformations")
    transformation_log = st.session_state.get("etl_transformation_log", [])
    if transformation_log:
        skipped_dates = [
            item["Détail"]
            for item in transformation_log
            if item["Transformation"] == "Conversion de date ignorée"
        ]
        for detail in skipped_dates:
            st.warning(f"Conversion de date ignorée : {detail}")
        st.dataframe(pd.DataFrame(transformation_log), use_container_width=True, hide_index=True)
    else:
        st.info("Aucune transformation n’a été consignée pour ce nettoyage.")

    include_bom = st.checkbox("Ajouter le BOM UTF-8 (recommandé pour Excel)")
    csv_encoding = "utf-8-sig" if include_bom else "utf-8"
    csv_bytes = clean_df.to_csv(index=False).encode(csv_encoding)
    st.download_button(
        "Télécharger le dataset nettoyé (CSV)",
        data=csv_bytes,
        file_name=f"clean_{st.session_state.active_file_name or 'dataset'}.csv",
        mime="text/csv",
        use_container_width=True,
    )