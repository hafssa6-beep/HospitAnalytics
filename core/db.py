import hashlib
import os
import sqlite3
import stat
from typing import Dict, List, Optional, Tuple

import pandas as pd

DB_SYSTEM_PATH = "system_auth_phase1.db"
UPLOAD_DIR = "uploads_phase1"
MIN_PASSWORD_LENGTH = 8


def ensure_upload_dir() -> None:
    """Crée le répertoire de stockage physique s'il n'existe pas."""
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    """Ouvre une connexion SQLite avec contraintes de clés étrangères actives."""
    conn = sqlite3.connect(DB_SYSTEM_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def hash_password_sha256(password: str) -> str:
    """Retourne l'empreinte SHA-256 hexadécimale d'un mot de passe."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _managed_upload_path(path: str) -> Optional[str]:
    """Retourne le chemin absolu s'il se trouve dans le répertoire des imports."""
    upload_dir = os.path.abspath(UPLOAD_DIR)
    absolute_path = os.path.abspath(path)
    try:
        if os.path.commonpath((upload_dir, absolute_path)) == upload_dir:
            return absolute_path
    except ValueError:
        return None
    return None


def init_system_db() -> None:
    """Initialise les tables SQLite et insère les comptes de démonstration si absents."""
    ensure_upload_dir()
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS utilisateurs (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            nom_complet TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bases_importees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            nom_fichier TEXT NOT NULL,
            chemin_fichier TEXT NOT NULL,
            type_fichier TEXT NOT NULL,
            date_import TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (username) REFERENCES utilisateurs(username) ON DELETE CASCADE
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM utilisateurs")
    if cursor.fetchone()[0] == 0:
        comptes_initiaux = [
            ("hafssa", hash_password_sha256("data2026"), "Hafssa Rabib", "Ingénieure Data Science"),
            ("admin", hash_password_sha256("admin123"), "Direction Hospitalière", "Administrateur"),
        ]
        cursor.executemany(
            "INSERT INTO utilisateurs (username, password_hash, nom_complet, role) VALUES (?, ?, ?, ?)",
            comptes_initiaux,
        )

    conn.commit()
    conn.close()


def get_user_by_credentials(username: str, password_hash: str) -> Optional[Dict[str, str]]:
    """Recherche un utilisateur par identifiant et empreinte SHA-256."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT username, nom_complet, role FROM utilisateurs WHERE username = ? AND password_hash = ?",
        (username.strip(), password_hash),
    )
    row = cursor.fetchone()
    conn.close()
    if row is None:
        return None
    return {"username": row[0], "nom_complet": row[1], "role": row[2]}


def list_users() -> pd.DataFrame:
    """Retourne la liste des comptes utilisateurs (sans les empreintes)."""
    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT username, nom_complet, role FROM utilisateurs ORDER BY role, username",
        conn,
    )
    conn.close()
    return df


def create_user(username: str, password: str, nom_complet: str, role: str) -> Tuple[bool, str]:
    """Ajoute un nouvel utilisateur avec mot de passe haché en SHA-256."""
    username = username.strip()
    if not username or not password or not nom_complet.strip():
        return False, "Tous les champs sont obligatoires."
    if len(password) < MIN_PASSWORD_LENGTH:
        return False, f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO utilisateurs (username, password_hash, nom_complet, role) VALUES (?, ?, ?, ?)",
            (username, hash_password_sha256(password), nom_complet.strip(), role),
        )
        conn.commit()
        return True, f"Compte `{username}` créé avec succès."
    except sqlite3.IntegrityError:
        return False, f"L'identifiant `{username}` existe déjà."
    finally:
        conn.close()


def delete_user(username: str) -> Tuple[bool, str]:
    """Supprime un utilisateur et ses métadonnées associées."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute("SELECT role FROM utilisateurs WHERE username = ?", (username,))
        user = cursor.fetchone()
        if user is None:
            conn.rollback()
            return False, "Utilisateur introuvable."

        if user[0] == "Administrateur":
            cursor.execute(
                "SELECT COUNT(*) FROM utilisateurs WHERE role = ?",
                ("Administrateur",),
            )
            if cursor.fetchone()[0] <= 1:
                conn.rollback()
                return False, "Impossible de supprimer le dernier compte Administrateur."

        cursor.execute(
            "SELECT chemin_fichier FROM bases_importees WHERE username = ?",
            (username,),
        )
        chemins = [row[0] for row in cursor.fetchall()]
        cursor.execute("DELETE FROM utilisateurs WHERE username = ?", (username,))
        conn.commit()
    finally:
        conn.close()

    for path in chemins:
        managed_path = _managed_upload_path(path)
        if managed_path and os.path.isfile(managed_path):
            try:
                os.remove(managed_path)
            except OSError:
                pass
    return True, f"Compte `{username}` supprimé."


def save_user_file(username: str, filename: str, file_bytes: bytes, file_ext: str) -> str:
    """Sauvegarde le fichier sur disque et l'indexe pour l'utilisateur actif."""
    ensure_upload_dir()
    safe_name = os.path.basename(filename)
    file_path = os.path.join(UPLOAD_DIR, f"{username}_{safe_name}")

    with open(file_path, "wb") as f:
        f.write(file_bytes)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM bases_importees WHERE username = ? AND nom_fichier = ?",
        (username, safe_name),
    )
    cursor.execute(
        """
        INSERT INTO bases_importees (username, nom_fichier, chemin_fichier, type_fichier)
        VALUES (?, ?, ?, ?)
        """,
        (username, safe_name, file_path, file_ext.lower()),
    )
    conn.commit()
    conn.close()
    return file_path


def list_user_files(username: str) -> pd.DataFrame:
    """Retourne les fichiers mémorisés pour un compte donné."""
    conn = get_connection()
    df = pd.read_sql_query(
        """
        SELECT id, nom_fichier, chemin_fichier, type_fichier, date_import
        FROM bases_importees
        WHERE username = ?
        ORDER BY date_import DESC
        """,
        conn,
        params=(username,),
    )
    conn.close()
    return df


def list_all_imports() -> pd.DataFrame:
    """Retourne l'ensemble des imports système (réservé à l'Administrateur)."""
    conn = get_connection()
    df = pd.read_sql_query(
        """
        SELECT id, username, nom_fichier, type_fichier, date_import, chemin_fichier
        FROM bases_importees
        ORDER BY date_import DESC
        """,
        conn,
    )
    conn.close()
    file_stats = []
    for path in df["chemin_fichier"]:
        managed_path = _managed_upload_path(path)
        if managed_path is None:
            file_stats.append((False, 0))
            continue
        try:
            file_info = os.stat(managed_path)
        except FileNotFoundError:
            file_stats.append((False, 0))
            continue
        is_file = stat.S_ISREG(file_info.st_mode)
        file_stats.append((is_file, file_info.st_size if is_file else 0))
    df["fichier_present"] = [present for present, _ in file_stats]
    df["taille_octets"] = [size for _, size in file_stats]
    return df


def delete_import_record(import_id: int) -> Tuple[bool, str]:
    """Supprime une entrée d'import et son fichier physique."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT chemin_fichier FROM bases_importees WHERE id = ?", (import_id,))
    row = cursor.fetchone()
    if row is None:
        conn.close()
        return False, "Enregistrement introuvable."

    file_path = _managed_upload_path(row[0])
    cursor.execute("DELETE FROM bases_importees WHERE id = ?", (import_id,))
    conn.commit()
    conn.close()

    if file_path and os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass
    return True, "Fichier supprimé de l'historique."
