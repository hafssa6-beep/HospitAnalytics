from typing import Dict, List, Optional

import numpy as np
import pandas as pd

MIN_DATE_PARSE_RATIO = 0.8


def _is_identifier_column(column: object) -> bool:
    """Évite de traiter comme dates les colonnes de codes et coordonnées."""
    name = str(column).lower().replace("_", " ").replace("-", " ")
    tokens = set(name.split())
    return bool(tokens.intersection({
        "id", "identifier", "identifiant", "postcode", "postal", "zip",
        "phone", "telephone", "tel",
    }))


def audit_dataframe(df: pd.DataFrame) -> Dict[str, object]:
    """Calcule un bilan qualité synthétique du DataFrame."""
    total_cells = int(df.shape[0] * df.shape[1])
    missing_counts = df.isna().sum()
    total_missing = int(missing_counts.sum())
    pct_missing = (total_missing / total_cells * 100.0) if total_cells > 0 else 0.0
    duplicates = int(df.duplicated().sum())

    missing_by_col = pd.DataFrame({
        "Colonne": df.columns,
        "Type": df.dtypes.astype(str).values,
        "Valeurs manquantes": missing_counts.values,
        "% Manquant": np.round((missing_counts.values / max(len(df), 1)) * 100.0, 2),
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
    transformation_log: Optional[List[Dict[str, str]]] = None,
) -> pd.DataFrame:
    """Applique un pipeline ETL reproductible et retourne une copie nettoyée."""
    cleaned = df.copy()
    log_entries = transformation_log if transformation_log is not None else []

    if trim_strings:
        obj_cols = cleaned.select_dtypes(include=["object", "string"]).columns
        for col in obj_cols:
            cleaned[col] = cleaned[col].apply(
                lambda x: x.strip() if isinstance(x, str) else x
            )

    if drop_duplicates:
        rows_before = len(cleaned)
        cleaned = cleaned.drop_duplicates().reset_index(drop=True)
        removed_duplicates = rows_before - len(cleaned)
        log_entries.append({
            "Transformation": "Doublons supprimés",
            "Détail": f"{removed_duplicates} ligne(s)",
        })

    # Normalisation des dates sélectionnées
    if date_columns:
        for col in date_columns:
            if col in cleaned.columns:
                original_values = cleaned[col]
                non_null_count = int(original_values.notna().sum())
                if (
                    non_null_count == 0
                    or pd.api.types.is_numeric_dtype(original_values.dtype)
                    or _is_identifier_column(col)
                ):
                    log_entries.append({
                        "Transformation": "Conversion de date ignorée",
                        "Détail": f"{col} · colonne vide, numérique ou identifiante",
                    })
                    continue

                converted_values = pd.to_datetime(
                    original_values,
                    errors="coerce",
                    dayfirst=True,
                )
                parseable_count = int(converted_values.notna().sum())
                parse_ratio = parseable_count / non_null_count
                if parse_ratio < MIN_DATE_PARSE_RATIO:
                    log_entries.append({
                        "Transformation": "Conversion de date ignorée",
                        "Détail": (
                            f"{col} · {parseable_count}/{non_null_count} valeurs "
                            f"parseables ({parse_ratio:.0%}; minimum {MIN_DATE_PARSE_RATIO:.0%})"
                        ),
                    })
                    continue

                cleaned[col] = converted_values
                log_entries.append({
                    "Transformation": "Conversion en datetime",
                    "Détail": f"{col} · {parseable_count}/{non_null_count} valeurs parseables",
                })

    # Traitement des valeurs manquantes numériques
    num_cols = cleaned.select_dtypes(include=[np.number]).columns
    if numeric_strategy == "Médiane":
        for col in num_cols:
            missing_before = int(cleaned[col].isna().sum())
            if missing_before:
                med = cleaned[col].median()
                if pd.notna(med):
                    cleaned[col] = cleaned[col].fillna(med)
                    filled_count = missing_before - int(cleaned[col].isna().sum())
                    if filled_count:
                        log_entries.append({
                            "Transformation": "Imputation numérique",
                            "Détail": f"{col} · {filled_count} valeur(s) · Médiane",
                        })
    elif numeric_strategy == "Moyenne":
        for col in num_cols:
            missing_before = int(cleaned[col].isna().sum())
            if missing_before:
                mean = cleaned[col].mean()
                if pd.notna(mean):
                    cleaned[col] = cleaned[col].fillna(mean)
                    filled_count = missing_before - int(cleaned[col].isna().sum())
                    if filled_count:
                        log_entries.append({
                            "Transformation": "Imputation numérique",
                            "Détail": f"{col} · {filled_count} valeur(s) · Moyenne",
                        })
    elif numeric_strategy == "Zéro":
        for col in num_cols:
            missing_before = int(cleaned[col].isna().sum())
            if missing_before:
                cleaned[col] = cleaned[col].fillna(0)
                log_entries.append({
                    "Transformation": "Imputation numérique",
                    "Détail": f"{col} · {missing_before} valeur(s) · Zéro",
                })
    elif numeric_strategy == "Supprimer les lignes":
        if len(num_cols) > 0:
            rows_before = len(cleaned)
            cleaned = cleaned.dropna(subset=list(num_cols))
            removed_rows = rows_before - len(cleaned)
            if removed_rows:
                log_entries.append({
                    "Transformation": "Lignes supprimées (numérique)",
                    "Détail": f"{removed_rows} ligne(s)",
                })

    # Traitement des valeurs manquantes textuelles
    cat_cols = cleaned.select_dtypes(include=["object", "string", "category"]).columns
    if text_strategy == "Inconnu":
        for col in cat_cols:
            missing_before = int(cleaned[col].isna().sum())
            if missing_before:
                cleaned[col] = cleaned[col].fillna("Inconnu")
                log_entries.append({
                    "Transformation": "Imputation textuelle",
                    "Détail": f"{col} · {missing_before} valeur(s) · Inconnu",
                })
    elif text_strategy == "Mode":
        for col in cat_cols:
            missing_before = int(cleaned[col].isna().sum())
            if missing_before:
                mode_vals = cleaned[col].mode(dropna=True)
                if not mode_vals.empty:
                    cleaned[col] = cleaned[col].fillna(mode_vals.iloc[0])
                    filled_count = missing_before - int(cleaned[col].isna().sum())
                    if filled_count:
                        log_entries.append({
                            "Transformation": "Imputation textuelle",
                            "Détail": f"{col} · {filled_count} valeur(s) · Mode",
                        })
    elif text_strategy == "Supprimer les lignes":
        if len(cat_cols) > 0:
            rows_before = len(cleaned)
            cleaned = cleaned.dropna(subset=list(cat_cols))
            removed_rows = rows_before - len(cleaned)
            if removed_rows:
                log_entries.append({
                    "Transformation": "Lignes supprimées (textuel)",
                    "Détail": f"{removed_rows} ligne(s)",
                })

    return cleaned.reset_index(drop=True)