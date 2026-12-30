import codecs
import csv
import os
import sqlite3
from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st

CSV_ENCODINGS = ["utf-8-sig", "cp1252", "latin-1"]
CSV_DELIMITERS = ",;\t"


def get_file_mtime(file_path: str) -> float:
    """Retourne le timestamp de modification pour invalider le cache si le fichier change."""
    return os.path.getmtime(file_path) if os.path.exists(file_path) else 0.0


@st.cache_data(show_spinner=False)
def detect_csv_format(file_path: str, mtime: float) -> Tuple[str, str]:
    """Détecte l'encodage et le séparateur parmi les formats CSV pris en charge."""
    with open(file_path, "rb") as csv_file:
        sample = csv_file.read(64 * 1024)

    encoding = "utf-8-sig"
    for candidate in CSV_ENCODINGS:
        decoder = codecs.getincrementaldecoder(candidate)()
        try:
            with open(file_path, "rb") as csv_file:
                while True:
                    chunk = csv_file.read(64 * 1024)
                    if not chunk:
                        break
                    decoder.decode(chunk)
                decoder.decode(b"", final=True)
            encoding = candidate
            break
        except UnicodeDecodeError:
            continue

    text_sample = sample.decode(encoding)

    try:
        delimiter = csv.Sniffer().sniff(text_sample, delimiters=CSV_DELIMITERS).delimiter
    except csv.Error:
        delimiter = ","
    return encoding, delimiter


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
            encoding, delimiter = detect_csv_format(file_path, mtime)
            df = pd.read_csv(file_path, encoding=encoding, sep=delimiter)
            return df, None

        if ext in ("xlsx", "xls"):
            target = sheet_or_table if sheet_or_table else 0
            df = pd.read_excel(file_path, sheet_name=target)
            return df, None

        if ext in ("db", "sqlite"):
            if not os.path.isfile(file_path):
                return None, f"Le fichier SQLite référencé est introuvable sur le disque : {file_path}"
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