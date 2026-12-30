import streamlit as st


def init_session_state() -> None:
    """Initialise toutes les clés attendues dans st.session_state."""
    defaults = {
        "authenticated": False,
        "user": None,
        "active_file_path": None,
        "active_file_name": None,
        "active_file_ext": None,
        "active_subitem": None,
        "raw_df": None,
        "clean_df": None,
        "kpi_mapping": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def logout_user() -> None:
    """Réinitialise la session et déconnecte l'utilisateur."""
    for key in [
        "authenticated",
        "user",
        "active_file_path",
        "active_file_name",
        "active_file_ext",
        "active_subitem",
        "raw_df",
        "clean_df",
        "kpi_mapping",
    ]:
        st.session_state[key] = False if key == "authenticated" else None
    st.rerun()


def render_sidebar() -> None:
    """Affiche la barre latérale commune avec profil et dataset actif."""
    with st.sidebar:
        user = st.session_state.user
        st.success("Session active")
        st.markdown(f"**Utilisateur :** {user['nom_complet']}")
        st.markdown(f"**Rôle :** `{user['role']}`")

        if st.session_state.active_file_name:
            st.markdown("---")
            st.caption("Source active :")
            st.code(st.session_state.active_file_name, language="text")
            if st.session_state.clean_df is not None:
                st.caption(f"Dataset nettoyé prêt ({len(st.session_state.clean_df)} lignes)")

        st.markdown("---")
        if st.button("Se déconnecter", use_container_width=True):
            logout_user()


def require_auth() -> None:
    """Garde-fou d'authentification à appeler en tête de chaque page."""
    init_session_state()
    if not st.session_state.authenticated or st.session_state.user is None:
        st.warning("Veuillez vous connecter depuis la page d'accueil (`app.py`) pour accéder à ce module.")
        st.stop()
    render_sidebar()