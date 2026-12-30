import streamlit as st

from core.kpi import dataset_fingerprint as compute_dataset_fingerprint


def render_context_banner() -> None:
    """Affiche le contexte institutionnel et les principes de protection des données."""
    with st.container(border=True):
        project, institution, privacy = st.columns([2, 1, 2])
        project.caption("Projet")
        project.write("**HospitAnalytics BI**")
        institution.caption("Cadre")
        institution.write("**EIA - UIASS**")
        privacy.caption("Données")
        privacy.write("**RGPD / anonymisation**")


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
        "raw_audit": None,
        "raw_audit_source": None,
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
        "raw_audit",
        "raw_audit_source",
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


def render_pipeline_steps() -> None:
    """Présente l'état des prérequis et les liens des étapes du pipeline."""
    raw_df = st.session_state.raw_df
    has_source = raw_df is not None and not raw_df.empty
    clean_df = st.session_state.clean_df
    etl_done = clean_df is not None
    df_source = clean_df if clean_df is not None else raw_df
    current_dataset_fingerprint = None
    if df_source is not None:
        dataset_identity = (
            f"{st.session_state.active_file_name}|"
            f"{st.session_state.active_subitem}|"
            f"{clean_df is not None}"
        )
        current_dataset_fingerprint = compute_dataset_fingerprint(df_source, dataset_identity)
    mapping_done = (
        st.session_state.kpi_mapping is not None
        and st.session_state.get("kpi_dataset_fp") == current_dataset_fingerprint
    )

    steps = [
        {
            "title": "1. Source active",
            "description": "Importer ou sélectionner un fichier, puis vérifier son schéma.",
            "ready": has_source,
            "ready_label": "Source chargée",
            "pending_label": "Aucune source exploitable",
            "page": "pages/1_Explorateur_Sources.py",
            "action": "Ouvrir l’explorateur",
            "available": True,
            "blocked": "",
        },
        {
            "title": "2. ETL exécuté",
            "description": "Auditer la qualité et appliquer le nettoyage des données.",
            "ready": etl_done,
            "ready_label": "Nettoyage exécuté",
            "pending_label": "À exécuter",
            "page": "pages/2_ETL_Nettoyage.py",
            "action": "Ouvrir ETL & Nettoyage",
            "available": has_source,
            "blocked": "Chargez une source avant de lancer l’ETL.",
        },
        {
            "title": "3. Mapping KPI",
            "description": "Associer les colonnes aux dates, services et indicateurs métier.",
            "ready": mapping_done,
            "ready_label": "Mapping défini",
            "pending_label": "À configurer",
            "page": "pages/3_KPI_Tableaux_de_Bord.py",
            "action": "Configurer les KPI",
            "available": has_source and etl_done,
            "blocked": "Exécutez l’ETL avant de configurer les KPI.",
        },
        {
            "title": "4. Export & Reporting",
            "description": "Consulter la synthèse puis télécharger les données et rapports.",
            "ready": has_source and etl_done and mapping_done,
            "ready_label": "Prêt à exporter",
            "pending_label": "En attente des étapes précédentes",
            "page": "pages/4_Export_Reporting.py",
            "action": "Ouvrir les exports",
            "available": has_source and etl_done and mapping_done,
            "blocked": "Terminez le nettoyage et le mapping KPI avant l’export.",
        },
    ]

    st.subheader("Préparation du pipeline")
    columns = st.columns(4)
    for column, step in zip(columns, steps):
        with column:
            with st.container(height=260, border=True):
                st.subheader(step["title"])
                state_label = step["ready_label"] if step["ready"] else step["pending_label"]
                st.caption(f"Statut · **{state_label}**")
                st.write(step["description"])
                if step["available"]:
                    st.page_link(step["page"], label=step["action"], use_container_width=True)
                else:
                    st.caption(step["blocked"])

    if not has_source:
        next_page = steps[0]["page"]
        next_label = "Commencer : choisir une source"
    elif not etl_done:
        next_page = steps[1]["page"]
        next_label = "Continuer : exécuter l’ETL"
    elif not mapping_done:
        next_page = steps[2]["page"]
        next_label = "Continuer : configurer le mapping KPI"
    else:
        next_page = steps[3]["page"]
        next_label = "Continuer : consulter les exports"

    st.page_link(next_page, label=next_label, use_container_width=True)


def require_auth() -> None:
    """Garde-fou d'authentification à appeler en tête de chaque page."""
    init_session_state()
    if not st.session_state.authenticated or st.session_state.user is None:
        st.warning("Veuillez vous connecter depuis la page d'accueil (`app.py`) pour accéder à ce module.")
        st.stop()
    render_sidebar()