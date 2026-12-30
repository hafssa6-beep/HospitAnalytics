from io import BytesIO
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from core.kpi import (
    compute_kpi_summary,
    dataset_fingerprint,
    enrich_with_dms_and_year,
    is_activity_dataset,
    suggest_mapping,
)
from core.ui import require_auth

st.set_page_config(page_title="KPI & Tableaux de Bord",  layout="wide")
require_auth()

st.markdown(
    """
    <style>
    [data-testid="stMetricValue"] {
        font-size: clamp(1.05rem, 1.65vw, 1.5rem);
        line-height: 1.2;
        white-space: normal;
        overflow-wrap: anywhere;
        overflow: visible;
        text-overflow: clip;
    }
    [data-testid="stMetricLabel"] {
        font-size: clamp(0.8rem, 1vw, 0.95rem);
    }
    [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
    [data-testid="stMultiSelect"] [data-baseweb="select"] > div:hover,
    [data-testid="stMultiSelect"] [data-baseweb="select"] > div:focus-within {
        border: 0 !important;
        outline: 0 !important;
        box-shadow: none !important;
    }
    .kpi-note {
        color: #5a6772;
        font-size: 0.85rem;
        margin-top: -0.4rem;
        margin-bottom: 0.6rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title(" KPI Hospitaliers & Tableaux de Bord")

df_source = (
    st.session_state.clean_df
    if st.session_state.clean_df is not None
    else st.session_state.raw_df
)
if df_source is None or df_source.empty:
    st.warning("Aucun dataset actif. Importez une source dans **Explorateur de Sources**.")
    st.stop()

# Empreinte du contenu pour éviter les filtres résiduels entre datasets de même schéma.
dataset_identity = (
    f"{st.session_state.active_file_name}|"
    f"{st.session_state.active_subitem}|"
    f"{st.session_state.clean_df is not None}"
)
dataset_fp = dataset_fingerprint(df_source, dataset_identity)
if st.session_state.get("kpi_dataset_fp") != dataset_fp:
    st.session_state["kpi_dataset_fp"] = dataset_fp
    for k in [
        "kpi_date_in",
        "kpi_date_out",
        "kpi_srv",
        "kpi_dms",
        "kpi_filter_services",
        "kpi_filter_years",
        "kpi_filter_mapping_fp",
    ]:
        st.session_state.pop(k, None)

# Bandeau d'état du dataset
b1, b2, b3 = st.columns([2, 1, 1])
source_label = st.session_state.active_file_name or "Dataset en mémoire"
sub_label = f" ({st.session_state.active_subitem})" if st.session_state.active_subitem else ""
stage_label = "Nettoyé (ETL)" if st.session_state.clean_df is not None else "Brut (non nettoyé)"
completeness = float(df_source.notna().mean().mean() * 100.0) if df_source.size else 0.0

b1.caption(f" Source : **{source_label}{sub_label}**")
b2.caption(f" Stade : **{stage_label}**")
b3.caption(f"Complétude globale : **{completeness:.1f}%**")

if st.session_state.clean_df is None:
    st.info(
        "Vous visualisez les données brutes. Passez par **ETL & Nettoyage** pour fiabiliser les KPI."
    )

cols = list(df_source.columns)
options_opt = ["(Aucune)"] + cols
suggested = suggest_mapping(df_source)

if all(v is None for v in suggested.values()):
    st.caption(
        "ℹ️ Aucune colonne d'activité hospitalière (date d'entrée/sortie, service, DMS) n'a été détectée "
        "automatiquement. Ce fichier semble être un annuaire ou référentiel : vous pouvez mapper "
        "manuellement des colonnes ou explorer les onglets d'audit et de répartition."
    )

with st.expander("Mapping des colonnes métier (dates, service, DMS)", expanded=False):
    mc1, mc2, mc3, mc4 = st.columns(4)
    idx_in = options_opt.index(suggested["date_entree"]) if suggested["date_entree"] in options_opt else 0
    idx_out = options_opt.index(suggested["date_sortie"]) if suggested["date_sortie"] in options_opt else 0
    idx_srv = options_opt.index(suggested["service"]) if suggested["service"] in options_opt else 0
    idx_dms = options_opt.index(suggested["dms"]) if suggested["dms"] in options_opt else 0

    sel_in = mc1.selectbox("Date d'admission / entrée", options_opt, index=idx_in, key="kpi_date_in")
    sel_out = mc2.selectbox("Date de sortie", options_opt, index=idx_out, key="kpi_date_out")
    sel_srv = mc3.selectbox("Service / Pôle / Catégorie", options_opt, index=idx_srv, key="kpi_srv")
    sel_dms = mc4.selectbox("DMS pré-calculée (jours)", options_opt, index=idx_dms, key="kpi_dms")

date_in_col = None if sel_in == "(Aucune)" else sel_in
date_out_col = None if sel_out == "(Aucune)" else sel_out
srv_col = None if sel_srv == "(Aucune)" else sel_srv
dms_col = None if sel_dms == "(Aucune)" else sel_dms

st.session_state.kpi_mapping = {
    "date_entree": date_in_col,
    "date_sortie": date_out_col,
    "service": srv_col,
    "dms": dms_col,
}

enriched = enrich_with_dms_and_year(df_source, date_in_col, date_out_col, dms_col)
activity_mode = is_activity_dataset(enriched)

filter_mapping_fp = repr((srv_col, date_in_col))
if st.session_state.get("kpi_filter_mapping_fp") != filter_mapping_fp:
    st.session_state["kpi_filter_mapping_fp"] = filter_mapping_fp
    st.session_state.pop("kpi_filter_services", None)
    st.session_state.pop("kpi_filter_years", None)

# Filtres interactifs sécurisés
filtered = enriched.copy()
f1, f2, f3 = st.columns([2, 2, 1])

if srv_col:
    services_dispo = sorted(enriched[srv_col].dropna().astype(str).unique().tolist())
    current_srv_sel = [
        v for v in st.session_state.get("kpi_filter_services", services_dispo) if v in services_dispo
    ]
    sel_services = f1.multiselect(
        f"Filtrer par {srv_col} :",
        services_dispo,
        default=current_srv_sel,
        key="kpi_filter_services",
    )
    filtered = filtered[filtered[srv_col].astype(str).isin(sel_services)]
else:
    f1.caption("Filtre service/catégorie : mappez une colonne dans *Mapping*.")

years_dispo = sorted(enriched["_annee_ref"].dropna().astype(int).unique().tolist())
if years_dispo:
    current_yr_sel = [
        v for v in st.session_state.get("kpi_filter_years", years_dispo) if v in years_dispo
    ]
    sel_years = f2.multiselect(
        "Filtrer par année :",
        years_dispo,
        default=current_yr_sel,
        key="kpi_filter_years",
    )
    filtered = filtered[
        filtered["_annee_ref"].notna()
        & filtered["_annee_ref"].astype(int).isin(sel_years)
    ]
else:
    f2.caption("Filtre année : aucune date valide détectée." if activity_mode else "Filtre année indisponible pour ce référentiel.")

with f3:
    st.write("")
    def reset_kpi_filters() -> None:
        for k in ["kpi_filter_services", "kpi_filter_years"]:
            st.session_state.pop(k, None)

    st.button("Réinitialiser", use_container_width=True, on_click=reset_kpi_filters)

kpi = compute_kpi_summary(filtered, service_col=srv_col)
if filtered.empty:
    st.info("Aucune ligne ne correspond aux filtres sélectionnés. Modifiez ou réinitialisez les filtres.")

st.markdown("---")
pct_scope = (len(filtered) / len(enriched) * 100.0) if len(enriched) else 0.0
if activity_mode:
    st.subheader("Mode : Activité hospitalière")
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Volume d'admissions", f"{int(kpi['admissions']):,}".replace(",", " "))
    st.markdown(f"<div class='kpi-note'>{pct_scope:.1f}% du périmètre chargé</div>", unsafe_allow_html=True)

    dms_series = filtered["_dms_jours"].dropna()
    k2.metric(
        "DMS moyenne (jours)",
        f"{kpi['dms_moyenne']:.2f}" if kpi["dms_moyenne"] is not None else "N/A",
    )
    if not dms_series.empty:
        st.markdown(
            f"<div class='kpi-note'>Médiane : {dms_series.median():.2f} j · [{dms_series.min():.1f}–{dms_series.max():.1f}] j</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown("<div class='kpi-note'>DMS indisponible dans le périmètre filtré</div>", unsafe_allow_html=True)

    k3.metric(
        "Services / Entités",
        f"{int(kpi['nb_services'])}" if kpi["nb_services"] is not None else "—",
    )
    if srv_col and not filtered.empty:
        top_counts = filtered[srv_col].astype(str).value_counts()
        top_share = top_counts.iloc[0] / len(filtered) * 100.0
        st.markdown(
            f"<div class='kpi-note'>Top 1 : {top_counts.index[0][:22]} ({top_share:.1f}%)</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown("<div class='kpi-note'>Répartition non mappée</div>", unsafe_allow_html=True)

    if kpi["variation_pct"] is not None:
        k4.metric(
            f"Évolution {kpi['annee_n']} vs {kpi['annee_n_1']}",
            f"{int(kpi['adm_n']):,}".replace(",", " "),
            delta=f"{kpi['variation_pct']:+.1f}%",
        )
        st.markdown(
            f"<div class='kpi-note'>Réf. {kpi['annee_n_1']} : {int(kpi['adm_n_1']):,}</div>".replace(",", " "),
            unsafe_allow_html=True,
        )
    else:
        k4.metric("Évolution N vs N-1", "N/A")
        st.markdown("<div class='kpi-note'>2 années valides requises</div>", unsafe_allow_html=True)
else:
    st.subheader("Mode : Référentiel / Annuaire")
    k1, k2, k3 = st.columns(3)
    k1.metric("Références", f"{len(filtered):,}".replace(",", " "))
    st.markdown(f"<div class='kpi-note'>{pct_scope:.1f}% du périmètre chargé</div>", unsafe_allow_html=True)
    k2.metric("Colonnes", filtered.shape[1])
    k3.metric("Doublons (périmètre)", int(filtered.duplicated().sum()))

if activity_mode:
    k5.metric("Doublons (périmètre)", int(filtered.duplicated().sum()))
    st.markdown(
        f"<div class='kpi-note'>Colonnes : {filtered.shape[1]}</div>",
        unsafe_allow_html=True,
    )

st.markdown("---")
tab_overview, tab_services, tab_quality, tab_data = st.tabs(
    [" Vue d'ensemble", "Services & Concentration", "Audit & Couverture", "Données & Export"]
)

with tab_overview:
    g1, g2 = st.columns(2)
    with g1:
        if srv_col and not filtered.empty:
            rep_srv = filtered[srv_col].astype(str).value_counts().reset_index()
            rep_srv.columns = ["Service", "Volume (lignes)"]
            fig_srv = px.bar(
                rep_srv.head(15),
                x="Volume (lignes)",
                y="Service",
                orientation="h",
                title="Top 15 services / catégories — volume (lignes)",
                color="Volume (lignes)",
                color_continuous_scale="Teal",
                template="plotly_white",
            )
            fig_srv.update_layout(
                yaxis={"categoryorder": "total ascending", "title": "Service / catégorie"},
                xaxis_title="Nombre de lignes",
                coloraxis_colorbar_title="Lignes",
            )
            st.plotly_chart(fig_srv, use_container_width=True)
        else:
            if srv_col:
                st.info("Aucune donnée de service ne correspond aux filtres sélectionnés.")
            else:
                st.info("Mappez une colonne **Service / Pôle / Catégorie** pour afficher ce graphique.")

    with g2:
        if activity_mode and filtered["_mois_ref"].notna().any():
            serie_temps = (
                filtered.dropna(subset=["_mois_ref"])
                .groupby("_mois_ref")
                .size()
                .reset_index(name="Volume (lignes)")
                .sort_values("_mois_ref")
            )
            serie_temps["Moyenne mobile (3 mois)"] = serie_temps["Volume (lignes)"].rolling(3, min_periods=1).mean()
            fig_t = px.line(
                serie_temps,
                x="_mois_ref",
                y=["Volume (lignes)", "Moyenne mobile (3 mois)"],
                markers=True,
                title="Évolution mensuelle du volume (lignes)",
                color_discrete_sequence=["#0F766E", "#F59E0B"],
                template="plotly_white",
            )
            fig_t.update_layout(xaxis_title="Mois", yaxis_title="Nombre de lignes")
            st.plotly_chart(fig_t, use_container_width=True)
        elif activity_mode:
            st.info("Aucune date d'activité valide ne correspond aux filtres sélectionnés.")
        else:
            st.info("Série mensuelle masquée : ce dataset est un référentiel sans date d'activité.")

    if activity_mode and filtered["_annee_ref"].notna().any():
        yr_tbl = (
            filtered.dropna(subset=["_annee_ref"])
            .assign(_annee_int=lambda d: d["_annee_ref"].astype(int))
            .groupby("_annee_int")
            .agg(
                Admissions=("_annee_int", "count"),
                DMS_moyenne=("_dms_jours", "mean"),
                DMS_mediane=("_dms_jours", "median"),
            )
            .reset_index()
            .rename(columns={"_annee_int": "Année"})
            .sort_values("Année")
        )
        yr_tbl["Variation_%"] = yr_tbl["Admissions"].pct_change() * 100.0
        st.subheader("Synthèse annuelle (N vs N-1)")
        st.dataframe(yr_tbl, use_container_width=True, hide_index=True)

with tab_services:
    if srv_col and not filtered.empty:
        grp = (
            filtered            .groupby(filtered[srv_col].astype(str))
            .agg(
                Volume=("_dms_jours", "size"),
                DMS_moyenne=("_dms_jours", "mean"),
                DMS_mediane=("_dms_jours", "median"),
            )
            .rename_axis("Service")
            .reset_index()
            .sort_values("Volume", ascending=False)
        )
        grp["Part_%"] = grp["Volume"] / max(len(filtered), 1) * 100.0
        grp["Cumul_%"] = grp["Part_%"].cumsum()

        fig_pareto = px.bar(
            grp.head(20),
            x="Service",
            y="Volume",
            title="Pareto des volumes par service — nombre de lignes (Top 20)",
            hover_data=["Part_%", "Cumul_%", "DMS_moyenne"],
            color_discrete_sequence=["#0F766E"],
            template="plotly_white",
        )
        fig_pareto.update_layout(xaxis_title="Service / catégorie", yaxis_title="Nombre de lignes")
        st.plotly_chart(fig_pareto, use_container_width=True)

        if filtered["_dms_jours"].notna().any():
            fig_dms = px.bar(
                grp.dropna(subset=["DMS_moyenne"]).sort_values("DMS_moyenne", ascending=False).head(15),
                x="Service",
                y="DMS_moyenne",
                title="DMS moyenne par service (en jours)",
                color="DMS_moyenne",
                color_continuous_scale="Tealgrn",
                template="plotly_white",
            )
            fig_dms.update_layout(xaxis_title="Service / catégorie", yaxis_title="DMS moyenne (jours)")
            st.plotly_chart(fig_dms, use_container_width=True)

        st.dataframe(grp, use_container_width=True, hide_index=True)
    else:
        if srv_col:
            st.info("Aucune donnée ne correspond aux filtres sélectionnés.")
        else:
            st.info("Aucune colonne service sélectionnée pour l'analyse de concentration.")

with tab_quality:
    cov_df = pd.DataFrame(
        {
            "Colonne": df_source.columns,
            "Type": df_source.dtypes.astype(str).values,
            "Remplissage_%": np.round(df_source.notna().mean().values * 100.0, 2),
            "Valeurs_manquantes": df_source.isna().sum().values,
            "Valeurs_uniques": [df_source[c].nunique(dropna=True) for c in df_source.columns],
        }
    ).sort_values("Remplissage_%", ascending=True)

    fig_cov = px.bar(
        cov_df.head(25),
        x="Remplissage_%",
        y="Colonne",
        orientation="h",
        title="Taux de complétude par colonne (%)",
        range_x=[0, 100],
        color_discrete_sequence=["#0F766E"],
        template="plotly_white",
    )
    fig_cov.update_layout(xaxis_title="Complétude (%)", yaxis_title="Colonne")
    st.plotly_chart(fig_cov, use_container_width=True)
    st.dataframe(cov_df, use_container_width=True, hide_index=True)

with tab_data:
    display_cols = [c for c in filtered.columns if not c.startswith("_")]
    st.dataframe(filtered[display_cols].head(500), use_container_width=True)

    c_exp1, c_exp2 = st.columns(2)
    c_exp1.download_button(
        "Télécharger la vue filtrée (CSV)",
        data=filtered[display_cols].to_csv(index=False).encode("utf-8"),
        file_name="kpi_filtre_hospit.csv",
        mime="text/csv",
        use_container_width=True,
    )

    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        filtered[display_cols].head(5000).to_excel(writer, index=False, sheet_name="Donnees_Filtrees")
    c_exp2.download_button(
        "Télécharger la vue filtrée (Excel)",
        data=buf.getvalue(),
        file_name="kpi_filtre_hospit.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )