import os
import sqlite3
from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st

CSV_ENCODINGS = ["utf-8", "latin-1", "cp1252", "iso-8859-1"]


def get_file_mtime(file_path: str) -> float:
    """Retourne le timestamp de modification pour invalider le cache si le fichier change."""
    return os.path.getmtime(file_path) if os.path.exists(file_path) else 0.0


@st.cache_data(show_spinner=False)
def list_sqlite_tables(file_path: str, mtime: float) -> List[str]:
    """Liste les tables utilisateur d'une base SQLite."""
    conn = sqlite3.connect(file_path)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    tables = [row[0] for row in cursor.fetchall()]
    conn.close()
    return tables


@st.cache_data(show_spinner=False)
def list_excel_sheets(file_path: str, mtime: float) -> List[str]:
    """Liste les feuilles d'un classeur Excel."""
    xls = pd.ExcelFile(file_path)
    return list(xls.sheet_names)


@st.cache_data(show_spinner=False)
def load_dataframe(
    file_path: str,
    file_ext: str,
    mtime: float,
    sheet_or_table: Optional[str] = None,
) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """
    Charge un DataFrame depuis CSV, Excel ou SQLite.
    Retourne (df, erreur).
    """
    ext = file_ext.lower()
    try:
        if ext == "csv":
            for enc in CSV_ENCODINGS:
                try:
                    df = pd.read_csv(file_path, encoding=enc)
                    return df, None
                except UnicodeDecodeError:
                    continue
            return None, "Impossible de décoder le fichier CSV (encodages testés : utf-8, latin-1, cp1252, iso-8859-1)."

        if ext in ("xlsx", "xls"):
            target = sheet_or_table if sheet_or_table else 0
            df = pd.read_excel(file_path, sheet_name=target)
            return df, None

        if ext in ("db", "sqlite"):
            tables = list_sqlite_tables(file_path, mtime)
            if not tables:
                return None, "Aucune table trouvée dans cette base SQLite."
            target = sheet_or_table if sheet_or_table in tables else tables[0]
            # Protection contre l'injection SQL sur le nom de table (whitelist stricte)
            safe_table = target.replace('"', '""')
            conn = sqlite3.connect(file_path)
            df = pd.read_sql_query(f'SELECT * FROM "{safe_table}"', conn)
            conn.close()
            return df, None

        return None, f"Extension non prise en charge : .{ext}"
    except Exception as exc:
        return None, f"Erreur lors de la lecture du fichier : {exc}"