from io import BytesIO

import pandas as pd
import streamlit as st

from core.etl import audit_dataframe
from core.kpi import compute_kpi_summary, enrich_with_dms_and_year, suggest_mapping
from core.ui import require_auth

st.set_page_config(page_title="Export & Reporting", page_icon="", layout="wide")
require_auth()

st.title("Export & Reporting d'Interprétation")

df_export = st.session_state.clean_df if st.session_state.clean_df is not None else st.session_state.raw_df
if df_export is None:
    st.warning("Aucun dataset disponible. Chargez d'abord une source dans **Explorateur de Sources**.")
    st.stop()

mapping = st.session_state.kpi_mapping or suggest_mapping(df_export)
enriched = enrich_with_dms_and_year(
    df_export,
    mapping.get("date_entree"),
    mapping.get("date_sortie"),
    mapping.get("dms"),
)
kpi = compute_kpi_summary(enriched, service_col=mapping.get("service"))
audit = audit_dataframe(df_export)

st.subheader("1. Synthèse d'interprétation")
lignes = [
    f"- **Source analysée** : `{st.session_state.active_file_name or 'Inconnue'}`",
    f"- **Volume total** : {audit['rows']} enregistrements, {audit['cols']} attributs.",
    f"- **Qualité** : {audit['total_missing']} valeurs manquantes ({audit['pct_missing']}%), {audit['duplicates']} doublons.",
]
if kpi["dms_moyenne"] is not None:
    lignes.append(f"- **DMS moyenne** : {kpi['dms_moyenne']:.2f} jours (médiane : {kpi['dms_mediane']:.2f} jours).")
if kpi["variation_pct"] is not None:
    lignes.append(
        f"- **Variation inter-périodes ({kpi['annee_n']} vs {kpi['annee_n_1']})** : "
        f"{kpi['variation_pct']:+.1f}% ({int(kpi['adm_n'])} vs {int(kpi['adm_n_1'])} admissions)."
    )

rapport_md = "\n".join(lignes)
st.markdown(rapport_md)

st.markdown("---")
st.subheader("2. Téléchargements multi-formats")

c1, c2, c3 = st.columns(3)

with c1:
    csv_data = df_export.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Exporter en CSV",
        data=csv_data,
        file_name="hospit_analytics_export.csv",
        mime="text/csv",
        use_container_width=True,
    )

with c2:
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_export.to_excel(writer, index=False, sheet_name="Donnees")
        audit["missing_by_col"].to_excel(writer, index=False, sheet_name="Audit_Qualite")
    st.download_button(
        "Exporter en Excel (.xlsx)",
        data=buffer.getvalue(),
        file_name="hospit_analytics_export.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

with c3:
    st.download_button(
        "Exporter la synthèse (.md)",
        data=rapport_md.encode("utf-8"),
        file_name="synthese_hospit_analytics.md",
        mime="text/markdown",
        use_container_width=True,
    )