import streamlit as st

from core.auth import is_admin
from core.db import (
    MIN_PASSWORD_LENGTH,
    create_user,
    delete_import_record,
    delete_user,
    list_all_imports,
    list_users,
)
from core.ui import require_auth

st.set_page_config(page_title="Administration", page_icon="", layout="wide")
require_auth()

if not is_admin(st.session_state.user):
    st.error("Accès refusé : cette page est réservée aux comptes **Administrateur**.")
    st.stop()

st.title(" Administration Système")

tab_users, tab_imports = st.tabs(["Gestion des comptes", "Suivi des imports"])

with tab_users:
    df_users = list_users()
    st.metric("Utilisateurs", len(df_users))
    st.subheader("Comptes enregistrés")
    st.dataframe(df_users, use_container_width=True, hide_index=True)

    st.markdown("---")
    col_add, col_del = st.columns(2)

    with col_add:
        st.subheader("Créer un compte")
        with st.form("create_user_form"):
            new_u = st.text_input("Identifiant")
            new_n = st.text_input("Nom complet")
            new_p = st.text_input(
                f"Mot de passe (minimum {MIN_PASSWORD_LENGTH} caractères)",
                type="password",
            )
            new_r = st.selectbox("Rôle", ["Ingénieure Data Science", "Administrateur"])
            if st.form_submit_button("Créer le compte", use_container_width=True):
                ok, msg = create_user(new_u, new_p, new_n, new_r)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

    with col_del:
        st.subheader("Supprimer un compte")
        deletable = [u for u in df_users["username"].tolist() if u != st.session_state.user["username"]]
        if deletable:
            target_u = st.selectbox("Compte à supprimer :", deletable)
            confirmed = st.checkbox(
                f"Je confirme la suppression du compte `{target_u}`.",
                key=f"confirm_delete_user_{target_u}",
            )
            if st.button(
                "Supprimer ce compte",
                use_container_width=True,
                disabled=not confirmed,
            ):
                ok, msg = delete_user(target_u)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
        else:
            st.info("Aucun autre compte supprimable.")

with tab_imports:
    st.subheader("Historique global des fichiers importés")
    df_imports = list_all_imports()
    orphan_count = int((~df_imports["fichier_present"]).sum())
    total_size = int(df_imports["taille_octets"].sum())
    import_metrics = st.columns(3)
    import_metrics[0].metric("Imports enregistrés", len(df_imports))
    import_metrics[1].metric("Volume physique", f"{total_size / (1024 * 1024):.2f} Mo")
    import_metrics[2].metric("Fichiers orphelins", orphan_count)

    if orphan_count:
        st.warning(
            f"{orphan_count} entrée(s) SQLite référence(nt) un fichier absent de "
            "`uploads_phase1/`."
        )
    if df_imports.empty:
        st.info("Aucun fichier importé pour le moment.")
    else:
        display_imports = df_imports.drop(
            columns=["chemin_fichier", "taille_octets"]
        ).rename(
            columns={
                "username": "Utilisateur",
                "nom_fichier": "Fichier",
                "type_fichier": "Type",
                "date_import": "Date d’import",
                "fichier_present": "Fichier physique présent",
            }
        )
        st.dataframe(display_imports, use_container_width=True, hide_index=True)
        sel_id = st.selectbox("ID de l'import à supprimer :", df_imports["id"].tolist())
        confirmed = st.checkbox(
            f"Je confirme la suppression de l’import `{sel_id}`.",
            key=f"confirm_delete_import_{sel_id}",
        )
        if st.button("Supprimer l'import sélectionné", disabled=not confirmed):
            ok, msg = delete_import_record(int(sel_id))
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)