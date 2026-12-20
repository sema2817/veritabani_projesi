import hashlib
import hmac
import os
import psycopg
import streamlit as st
from db import get_connection


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(check, digest)


def register_user(name: str, email: str, password: str, role: str = "student") -> tuple[bool, str]:
    clean_name = name.strip()
    clean_email = email.strip().lower()
    if not clean_name or not clean_email or not password:
        return False, "Please fill in your name, email, and password."

    role = role if role in ("student", "club_admin") else "student"
    pw_hash = hash_password(password)
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into users (name, email, password_hash, role)
                    values (%s, %s, %s, %s)
                    returning id, name, email, role
                    """,
                    (clean_name, clean_email, pw_hash, role),
                )
                row = cur.fetchone()
            conn.commit()
        return True, f"Registration successful: {row[1]} ({row[3]})"
    except psycopg.errors.UniqueViolation:
        return False, "An account with this email already exists. Try logging in instead."
    except Exception as exc:
        return False, f"Could not complete registration: {exc}"


def login_user(email: str, password: str) -> tuple[bool, str]:
    clean_email = email.strip().lower()
    if not clean_email or not password:
        return False, "Please enter both email and password."

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, email, password_hash, role from users where email = %s",
                (clean_email,),
            )
            user = cur.fetchone()
    if not user or not verify_password(password, user[3]):
        return False, "Invalid email or password."
    st.session_state["user"] = {
        "id": user[0],
        "name": user[1],
        "email": user[2],
        "role": user[4],
    }
    return True, f"Welcome, {user[1]}."


def logout_user() -> None:
    st.session_state.pop("user", None)


def current_user():
    return st.session_state.get("user")


def require_role(*allowed_roles: str) -> bool:
    user = current_user()
    return bool(user and user.get("role") in allowed_roles)


def show_account_page() -> None:
    user = current_user()
    if user:
        st.success(f"Active session: {user['name']} ({user['role']})")
        if st.button("Log out"):
            logout_user()
            st.rerun()
        return

    tab_login, tab_register = st.tabs(["Log in", "Sign up"])
    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in")
        if submitted:
            ok, msg = login_user(email, password)
            (st.success if ok else st.error)(msg)
            if ok:
                st.rerun()

    with tab_register:
        with st.form("register_form"):
            name = st.text_input("Full name")
            email = st.text_input("Email", key="reg_email")
            password = st.text_input("Password", type="password", key="reg_pw")
            role = st.selectbox("Role", ["student", "club_admin"])
            submitted = st.form_submit_button("Sign up")
        if submitted:
            ok, msg = register_user(name, email, password, role)
            (st.success if ok else st.error)(msg)