import streamlit as st

from core.auth import authenticate, is_admin
from core.db import init_system_db
from core.ui import init_session_state, render_sidebar

st.set_page_config(
    page_title="HospitAnalytics BI",
    
    layout="wide",
)

init_system_db()
init_session_state()

if not st.session_state.authenticated:
    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        st.title(" HospitAnalytics BI")
        st.caption("Plateforme d'analyse statistique de l'activité hospitalière ")
        st.markdown("---")

        with st.form("login_form"):
            st.subheader("Connexion sécurisée")
            username = st.text_input("Identifiant", placeholder="hafssa ou admin")
            password = st.text_input("Mot de passe", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Se connecter", use_container_width=True)

            if submitted:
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
    st.title("Tableau d'accueil — HospitAnalytics BI")
    st.markdown(f"Bienvenue, **{user['nom_complet']}** (`{user['role']}`).")
    st.markdown("---")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.info("**1. Explorateur**\n\nImporter ou recharger une source (`.csv`, `.xlsx`, `.db`, `.sqlite`) et inspecter son schéma.")
    with c2:
        st.info("**2. ETL & Nettoyage**\n\nAuditer la qualité, traiter doublons/valeurs manquantes et normaliser les dates.")
    with c3:
        st.info("**3. KPI & Dashboards**\n\nSuivre les admissions, la DMS et l'évolution inter-périodes (N vs N-1).")
    with c4:
        st.info("**4. Export & Reporting**\n\nTélécharger les données nettoyées et une synthèse d'interprétation.")

    if is_admin(user):
        st.success("Accès Administrateur actif : la page **Administration** vous permet de gérer les comptes et les imports.")
    st.caption("Utilisez le menu de navigation à gauche pour parcourir les modules.")