from typing import Dict, Optional

from core.db import get_user_by_credentials, hash_password_sha256


def authenticate(username: str, password: str) -> Optional[Dict[str, str]]:
    """Authentifie un utilisateur via SHA-256 contre la base SQLite."""
    if not username or not password:
        return None
    pwd_hash = hash_password_sha256(password)
    return get_user_by_credentials(username, pwd_hash)


def is_admin(user_info: Optional[Dict[str, str]]) -> bool:
    """Vérifie si l'utilisateur courant possède le rôle Administrateur."""
    return bool(user_info and user_info.get("role") == "Administrateur")