import streamlit as st

from core.auth import authenticate, is_admin
from core.db import init_system_db
from core.ui import (
    init_session_state,
    render_context_banner,
    render_pipeline_steps,
    render_sidebar,
)

st.set_page_config(
    page_title="HospitAnalytics BI",
    layout="wide",
)

init_system_db()
init_session_state()

if not st.session_state.authenticated:
    render_context_banner()
    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        with st.form("login_form"):
            st.subheader("Connexion sécurisée")
            username = st.text_input("Identifiant", placeholder="Votre identifiant")
            password = st.text_input("Mot de passe", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Se connecter", use_container_width=True)

            if submitted:
                missing_fields = []
                if not username.strip():
                    missing_fields.append("identifiant")
                if not password:
                    missing_fields.append("mot de passe")

                if missing_fields:
                    st.error(
                        f"Veuillez renseigner le champ obligatoire : "
                        f"{' et le '.join(missing_fields)}."
                    )
                else:
                    user_record = authenticate(username, password)
                    if user_record:
                        st.session_state.authenticated = True
                        st.session_state.user = user_record
                        st.rerun()
                    else:
                        st.error("Identifiant ou mot de passe incorrect.")

        st.info(
            "**Comptes de démonstration :**\n"
            "- Analyste : `hafssa` / `data2026`\n"
            "- Administrateur : `admin` / `admin123`"
        )
else:
    render_sidebar()
    user = st.session_state.user
    st.title("Tableau de pilotage")
    render_context_banner()
    st.markdown(f"Bienvenue, **{user['nom_complet']}** (`{user['role']}`).")
    render_pipeline_steps()

    if is_admin(user):
        st.success("Accès Administrateur actif : la page **Administration** vous permet de gérer les comptes et les imports.")
    st.caption("Les étapes indisponibles s’activent dès que leurs prérequis sont remplis.")