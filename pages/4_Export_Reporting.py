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

active_mapping = st.session_state.kpi_mapping
mapping = active_mapping if isinstance(active_mapping, dict) else suggest_mapping(df_export)
enriched = enrich_with_dms_and_year(
    df_export,
    mapping.get("date_entree"),
    mapping.get("date_sortie"),
    mapping.get("dms"),
)
kpi = compute_kpi_summary(enriched, service_col=mapping.get("service"))
audit = audit_dataframe(df_export)

st.subheader("1. Synthèse d'interprétation")
source_name = st.session_state.active_file_name or "Inconnue"
stage_name = "nettoyé (ETL)" if st.session_state.clean_df is not None else "brut"

if kpi["dms_moyenne"] is not None:
    dms_summary = (
        f"DMS moyenne : {kpi['dms_moyenne']:.2f} jours "
        f"(médiane : {kpi['dms_mediane']:.2f} jours)."
    )
else:
    dms_summary = "DMS : indisponible (aucune valeur exploitable)."

if kpi["variation_pct"] is not None:
    variation_summary = (
        f"Variation {kpi['annee_n']} vs {kpi['annee_n_1']} : "
        f"{kpi['variation_pct']:+.1f}% "
        f"({int(kpi['adm_n'])} vs {int(kpi['adm_n_1'])} lignes)."
    )
elif kpi["annee_n"] is None:
    variation_summary = "Évolution N vs N-1 : indisponible (deux années valides sont nécessaires)."
else:
    variation_summary = (
        f"Évolution {kpi['annee_n']} vs {kpi['annee_n_1']} : "
        "variation non calculable (aucune ligne en année N-1)."
    )

rapport_md = "\n".join(
    [
        "### Contexte",
        f"- Source : `{source_name}` ({stage_name}).",
        f"- Périmètre : {audit['rows']} lignes et {audit['cols']} colonnes.",
        "",
        "### Qualité",
        f"- Valeurs manquantes : {audit['total_missing']} ({audit['pct_missing']} %).",
        f"- Doublons exacts : {audit['duplicates']}.",
        "",
        "### Indicateurs clés",
        f"- Volume : {int(kpi['admissions'])} lignes.",
        f"- {dms_summary}",
        f"- Services / entités distincts : "
        f"{int(kpi['nb_services']) if kpi['nb_services'] is not None else 'indisponible'}.",
        f"- {variation_summary}",
        "",
        "### Limites méthodologiques",
        "- Le volume correspond aux lignes du dataset, et non à des admissions dédupliquées.",
        "- La DMS utilise la colonne mappée si elle est exploitable ; sinon, elle est calculée "
        "à partir des dates d'entrée et de sortie mappées. Les valeurs négatives sont exclues.",
        "- La comparaison N vs N-1 utilise les deux années d'entrée les plus récentes ; "
        "elle nécessite deux années valides et un volume de référence N-1 non nul.",
    ]
)

with st.container(border=True):
    st.markdown(rapport_md)

st.markdown("---")
st.subheader("2. Téléchargements multi-formats")

can_export = not df_export.empty
if not can_export:
    st.warning("Le dataset est vide : les exports sont désactivés.")

c1, c2, c3 = st.columns(3)

with c1:
    csv_data = df_export.to_csv(index=False).encode("utf-8") if can_export else b""
    st.download_button(
        "Exporter en CSV",
        data=csv_data,
        file_name="hospit_analytics_export.csv",
        mime="text/csv",
        use_container_width=True,
        disabled=not can_export,
    )

with c2:
    excel_data = b""
    if can_export:
        kpi_rows = [
            ("Volume du dataset (lignes)", int(kpi["admissions"])),
            ("DMS moyenne (jours)", kpi["dms_moyenne"] if kpi["dms_moyenne"] is not None else "Indisponible"),
            ("DMS médiane (jours)", kpi["dms_mediane"] if kpi["dms_mediane"] is not None else "Indisponible"),
            ("Services / entités distincts", kpi["nb_services"] if kpi["nb_services"] is not None else "Indisponible"),
            ("Année N", kpi["annee_n"] if kpi["annee_n"] is not None else "Indisponible"),
            ("Lignes en année N", kpi["adm_n"] if kpi["adm_n"] is not None else "Indisponible"),
            ("Année N-1", kpi["annee_n_1"] if kpi["annee_n_1"] is not None else "Indisponible"),
            ("Lignes en année N-1", kpi["adm_n_1"] if kpi["adm_n_1"] is not None else "Indisponible"),
            ("Variation N vs N-1 (%)", kpi["variation_pct"] if kpi["variation_pct"] is not None else "Indisponible"),
        ]
        kpi_export = pd.DataFrame(kpi_rows, columns=["Indicateur", "Valeur"])

        mapping_labels = {
            "date_entree": "Date d'entrée",
            "date_sortie": "Date de sortie",
            "service": "Service / entité",
            "dms": "DMS",
        }
        mapping_rows = []
        for key, label in mapping_labels.items():
            column = mapping.get(key)
            available = isinstance(column, str) and column in df_export.columns
            mapping_rows.append(
                {
                    "Indicateur": label,
                    "Colonne mappée": column if column is not None else "Aucune",
                    "Disponible dans les données": "Oui" if available else "Non",
                }
            )
        mapping_export = pd.DataFrame(mapping_rows)

        audit_summary = pd.DataFrame(
            [
                ("Lignes", audit["rows"]),
                ("Colonnes", audit["cols"]),
                ("Valeurs manquantes", audit["total_missing"]),
                ("Valeurs manquantes (%)", audit["pct_missing"]),
                ("Doublons exacts", audit["duplicates"]),
            ],
            columns=["Indicateur qualité", "Valeur"],
        )
        audit_detail = audit["missing_by_col"]

        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df_export.to_excel(writer, index=False, sheet_name="Donnees")
            audit_summary.to_excel(writer, index=False, sheet_name="Audit_Qualite")
            audit_startrow = len(audit_summary) + 2
            audit_detail.to_excel(
                writer,
                index=False,
                sheet_name="Audit_Qualite",
                startrow=audit_startrow,
            )
            transformation_log = st.session_state.get("etl_transformation_log", [])
            if isinstance(transformation_log, list) and transformation_log:
                etl_startrow = audit_startrow + len(audit_detail) + 3
                worksheet = writer.sheets["Audit_Qualite"]
                worksheet.cell(row=etl_startrow + 1, column=1, value="Historique ETL")
                pd.DataFrame(transformation_log).to_excel(
                    writer,
                    index=False,
                    sheet_name="Audit_Qualite",
                    startrow=etl_startrow + 1,
                )
            kpi_export.to_excel(writer, index=False, sheet_name="Resume_KPI")
            mapping_export.to_excel(writer, index=False, sheet_name="Mapping_Utilise")
        excel_data = buffer.getvalue()

    st.download_button(
        "Exporter en Excel (.xlsx)",
        data=excel_data,
        file_name="hospit_analytics_export.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
        disabled=not can_export,
    )

with c3:
    st.download_button(
        "Exporter la synthèse (.md)",
        data=rapport_md.encode("utf-8"),
        file_name="synthese_hospit_analytics.md",
        mime="text/markdown",
        use_container_width=True,
        disabled=not can_export,
    )