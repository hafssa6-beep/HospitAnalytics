import hashlib
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


def dataset_fingerprint(df: pd.DataFrame, identity: str = "") -> str:
    """Construit une empreinte stable du schéma et du contenu du dataset."""
    digest = hashlib.sha256()
    digest.update(identity.encode("utf-8"))
    digest.update(repr(tuple((str(col), str(dtype)) for col, dtype in zip(df.columns, df.dtypes))).encode("utf-8"))
    digest.update(pd.util.hash_pandas_object(df, index=True).values.tobytes())
    return digest.hexdigest()


def guess_column(columns: List[str], keywords: List[str]) -> Optional[str]:
    """Détecte automatiquement une colonne probable selon une liste de mots-clés."""
    lower_map = {col.lower(): col for col in columns}
    for kw in keywords:
        for col_low, col_orig in lower_map.items():
            if kw in col_low:
                return col_orig
    return None


def suggest_mapping(df: pd.DataFrame) -> Dict[str, Optional[str]]:
    """Propose un mapping initial des colonnes hospitalières."""
    cols = list(df.columns)
    return {
        "date_entree": guess_column(cols, ["date_entree", "entree", "admission", "date_adm", "date"]),
        "date_sortie": guess_column(cols, ["date_sortie", "sortie", "discharge", "depart"]),
        "service": guess_column(cols, ["service", "departement", "unite", "pole", "specialite"]),
        "dms": guess_column(cols, ["dms", "duree", "sejour", "los", "length_of_stay"]),
    }


def enrich_with_dms_and_year(
    df: pd.DataFrame,
    date_entree_col: Optional[str],
    date_sortie_col: Optional[str],
    dms_col: Optional[str],
) -> pd.DataFrame:
    """Ajoute les colonnes calculées `_annee_ref`, `_mois_ref` et `_dms_jours` si possible."""
    enriched = df.copy()

    if date_entree_col and date_entree_col in enriched.columns:
        dt_in = pd.to_datetime(enriched[date_entree_col], errors="coerce", dayfirst=True)
        enriched["_date_entree_dt"] = dt_in
        enriched["_annee_ref"] = dt_in.dt.year
        enriched["_mois_ref"] = dt_in.dt.strftime("%Y-%m")
    else:
        enriched["_date_entree_dt"] = pd.NaT
        enriched["_annee_ref"] = np.nan
        enriched["_mois_ref"] = np.nan

    if dms_col and dms_col in enriched.columns:
        dms_vals = pd.to_numeric(enriched[dms_col], errors="coerce")
        enriched["_dms_jours"] = dms_vals.where(dms_vals >= 0, np.nan)
    elif (
        date_entree_col
        and date_sortie_col
        and date_entree_col in enriched.columns
        and date_sortie_col in enriched.columns
    ):
        dt_in = pd.to_datetime(enriched[date_entree_col], errors="coerce", dayfirst=True)
        dt_out = pd.to_datetime(enriched[date_sortie_col], errors="coerce", dayfirst=True)
        delta = (dt_out - dt_in).dt.total_seconds() / 86400.0
        enriched["_dms_jours"] = delta.where(delta >= 0, np.nan)
    else:
        enriched["_dms_jours"] = np.nan

    return enriched


def is_activity_dataset(df_enriched: pd.DataFrame) -> bool:
    """Indique si le dataset contient des dates d'activité ou une DMS exploitable."""
    has_activity_dates = (
        "_date_entree_dt" in df_enriched.columns
        and df_enriched["_date_entree_dt"].notna().any()
    )
    has_dms = "_dms_jours" in df_enriched.columns and df_enriched["_dms_jours"].notna().any()
    return bool(has_activity_dates or has_dms)


def compute_kpi_summary(
    df_enriched: pd.DataFrame,
    service_col: Optional[str] = None,
) -> Dict[str, Optional[float]]:
    """Calcule les KPI hospitaliers globaux et l'évolution N vs N-1."""
    admissions = float(len(df_enriched))

    dms_series = df_enriched["_dms_jours"].dropna()
    dms_moyenne = float(dms_series.mean()) if not dms_series.empty else None
    dms_mediane = float(dms_series.median()) if not dms_series.empty else None

    nb_services = (
        float(df_enriched[service_col].nunique(dropna=True))
        if service_col and service_col in df_enriched.columns
        else None
    )

    annee_n = None
    annee_n_1 = None
    adm_n = None
    adm_n_1 = None
    variation_pct = None

    valid_years = sorted(df_enriched["_annee_ref"].dropna().astype(int).unique().tolist())
    if len(valid_years) >= 2:
        annee_n = int(valid_years[-1])
        annee_n_1 = int(valid_years[-2])
        adm_n = float((df_enriched["_annee_ref"] == annee_n).sum())
        adm_n_1 = float((df_enriched["_annee_ref"] == annee_n_1).sum())
        if adm_n_1 > 0:
            variation_pct = ((adm_n - adm_n_1) / adm_n_1) * 100.0

    return {
        "admissions": admissions,
        "dms_moyenne": dms_moyenne,
        "dms_mediane": dms_mediane,
        "nb_services": nb_services,
        "annee_n": annee_n,
        "annee_n_1": annee_n_1,
        "adm_n": adm_n,
        "adm_n_1": adm_n_1,
        "variation_pct": variation_pct,
    }