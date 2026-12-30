from typing import Dict, List, Optional

import numpy as np
import pandas as pd


def audit_dataframe(df: pd.DataFrame) -> Dict[str, object]:
    """Calcule un bilan qualité synthétique du DataFrame."""
    total_cells = int(df.shape[0] * df.shape[1])
    total_missing = int(df.isna().sum().sum())
    pct_missing = (total_missing / total_cells * 100.0) if total_cells > 0 else 0.0
    duplicates = int(df.duplicated().sum())

    missing_by_col = pd.DataFrame({
        "Colonne": df.columns,
        "Type": df.dtypes.astype(str).values,
        "Valeurs manquantes": df.isna().sum().values,
        "% Manquant": np.round((df.isna().sum().values / max(len(df), 1)) * 100.0, 2),
        "Valeurs uniques": [df[col].nunique(dropna=True) for col in df.columns],
    })

    return {
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "total_missing": total_missing,
        "pct_missing": round(pct_missing, 2),
        "duplicates": duplicates,
        "missing_by_col": missing_by_col,
    }


def apply_etl_pipeline(
    df: pd.DataFrame,
    drop_duplicates: bool = True,
    numeric_strategy: str = "Médiane",
    text_strategy: str = "Inconnu",
    date_columns: Optional[List[str]] = None,
    trim_strings: bool = True,
) -> pd.DataFrame:
    """Applique un pipeline ETL reproductible et retourne une copie nettoyée."""
    cleaned = df.copy()

    if trim_strings:
        obj_cols = cleaned.select_dtypes(include=["object", "string"]).columns
        for col in obj_cols:
            cleaned[col] = cleaned[col].apply(
                lambda x: x.strip() if isinstance(x, str) else x
            )

    if drop_duplicates:
        cleaned = cleaned.drop_duplicates().reset_index(drop=True)

    # Normalisation des dates sélectionnées
    if date_columns:
        for col in date_columns:
            if col in cleaned.columns:
                cleaned[col] = pd.to_datetime(cleaned[col], errors="coerce", dayfirst=True)

    # Traitement des valeurs manquantes numériques
    num_cols = cleaned.select_dtypes(include=[np.number]).columns
    if numeric_strategy == "Médiane":
        for col in num_cols:
            if cleaned[col].isna().any():
                med = cleaned[col].median()
                if pd.notna(med):
                    cleaned[col] = cleaned[col].fillna(med)
    elif numeric_strategy == "Moyenne":
        for col in num_cols:
            if cleaned[col].isna().any():
                mean = cleaned[col].mean()
                if pd.notna(mean):
                    cleaned[col] = cleaned[col].fillna(mean)
    elif numeric_strategy == "Zéro":
        cleaned[num_cols] = cleaned[num_cols].fillna(0)
    elif numeric_strategy == "Supprimer les lignes":
        if len(num_cols) > 0:
            cleaned = cleaned.dropna(subset=list(num_cols))

    # Traitement des valeurs manquantes textuelles
    cat_cols = cleaned.select_dtypes(include=["object", "string", "category"]).columns
    if text_strategy == "Inconnu":
        for col in cat_cols:
            cleaned[col] = cleaned[col].fillna("Inconnu")
    elif text_strategy == "Mode":
        for col in cat_cols:
            if cleaned[col].isna().any():
                mode_vals = cleaned[col].mode(dropna=True)
                if not mode_vals.empty:
                    cleaned[col] = cleaned[col].fillna(mode_vals.iloc[0])
    elif text_strategy == "Supprimer les lignes":
        if len(cat_cols) > 0:
            cleaned = cleaned.dropna(subset=list(cat_cols))

    return cleaned.reset_index(drop=True)