import streamlit as st
from modules.auth import current_user, show_account_page, require_role

st.set_page_config(page_title="ClubHub", layout="wide")
st.title("ClubHub")

user = current_user()

with st.sidebar:
    st.header("Menu")
    if not user:
        page = st.radio("Screen", ["Login / Register"])
    elif user["role"] == "club_admin":
        page = st.radio("Screen", ["Club Management", "Statistics", "Account"])
    else:
        page = st.radio("Screen", ["Events", "My Tickets", "Account"])

if page in ("Login / Register", "Account"):
    show_account_page()
elif page == "Club Management":
    if not require_role("club_admin"):
        st.error("This screen is only accessible to club admins.")
    else:
        try:
            from modules.events import render_events_admin
            render_events_admin()
        except ImportError:
            st.info("Events module (modules/events.py) is not ready yet.")
elif page == "Statistics":
    if not require_role("club_admin"):
        st.error("This screen is only accessible to club admins.")
    else:
        try:
            from modules.reports import render_reports
            render_reports()
        except ImportError:
            st.info("Statistics module (modules/reports.py) is not ready yet.")
elif page == "Events":
    try:
        from modules.events import render_events_student
        render_events_student()
    except ImportError:
        st.info("Events module (modules/events.py) is not ready yet.")
elif page == "My Tickets":
    try:
        from modules.tickets import render_tickets
        render_tickets()
    except ImportError:
        st.info("Tickets module (modules/tickets.py) is not ready yet.")