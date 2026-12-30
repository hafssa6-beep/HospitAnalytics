import streamlit as st

from core.etl import apply_etl_pipeline, audit_dataframe
from core.ui import require_auth

st.set_page_config(page_title="ETL & Nettoyage", page_icon="", layout="wide")
require_auth()

st.title(" Pipeline ETL & Qualité des Données")

if st.session_state.raw_df is None:
    st.warning("Aucun dataset chargé. Rendez-vous d'abord sur **Explorateur de Sources**.")
    st.stop()

raw_df = st.session_state.raw_df
audit = audit_dataframe(raw_df)

st.subheader("1. Audit qualité initial")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Lignes", audit["rows"])
c2.metric("Colonnes", audit["cols"])
c3.metric("Valeurs manquantes", f"{audit['total_missing']} ({audit['pct_missing']}%)")
c4.metric("Doublons", audit["duplicates"])

with st.expander("Détail par colonne", expanded=False):
    st.dataframe(audit["missing_by_col"], use_container_width=True, hide_index=True)

st.markdown("---")
st.subheader("2. Paramètres du pipeline ETL")

col1, col2 = st.columns(2)
with col1:
    drop_dups = st.checkbox("Supprimer les doublons exacts", value=True)
    trim_str = st.checkbox("Supprimer les espaces superflus (texte)", value=True)
    date_cols = st.multiselect(
        "Colonnes à normaliser en date (datetime) :",
        options=list(raw_df.columns),
        default=[c for c in raw_df.columns if "date" in c.lower()],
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

if st.button("Exécuter le nettoyage ETL", type="primary", use_container_width=True):
    clean_df = apply_etl_pipeline(
        raw_df,
        drop_duplicates=drop_dups,
        numeric_strategy=num_strat,
        text_strategy=txt_strat,
        date_columns=date_cols,
        trim_strings=trim_str,
    )
    st.session_state.clean_df = clean_df
    st.success(f"Pipeline exécuté : {len(raw_df)} lignes -> {len(clean_df)} lignes propres.")

if st.session_state.clean_df is not None:
    clean_df = st.session_state.clean_df
    clean_audit = audit_dataframe(clean_df)

    st.markdown("---")
    st.subheader("3. Résultat après nettoyage")
    r1, r2, r3 = st.columns(3)
    r1.metric("Lignes conservées", clean_audit["rows"], delta=clean_audit["rows"] - audit["rows"])
    r2.metric("Valeurs manquantes", clean_audit["total_missing"], delta=clean_audit["total_missing"] - audit["total_missing"])
    r3.metric("Doublons restants", clean_audit["duplicates"])

    st.dataframe(clean_df.head(300), use_container_width=True)

    csv_bytes = clean_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Télécharger le dataset nettoyé (CSV)",
        data=csv_bytes,
        file_name=f"clean_{st.session_state.active_file_name or 'dataset'}.csv",
        mime="text/csv",
        use_container_width=True,
    )