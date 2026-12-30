import streamlit as st

from core.auth import is_admin
from core.db import (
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
    st.subheader("Comptes enregistrés")
    df_users = list_users()
    st.dataframe(df_users, use_container_width=True, hide_index=True)

    st.markdown("---")
    col_add, col_del = st.columns(2)

    with col_add:
        st.subheader("Créer un compte")
        with st.form("create_user_form"):
            new_u = st.text_input("Identifiant")
            new_n = st.text_input("Nom complet")
            new_p = st.text_input("Mot de passe", type="password")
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
            if st.button("Supprimer ce compte", use_container_width=True):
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
    if df_imports.empty:
        st.info("Aucun fichier importé pour le moment.")
    else:
        st.dataframe(df_imports, use_container_width=True, hide_index=True)
        sel_id = st.selectbox("ID de l'import à supprimer :", df_imports["id"].tolist())
        if st.button("Supprimer l'import sélectionné"):
            ok, msg = delete_import_record(int(sel_id))
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)