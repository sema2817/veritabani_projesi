import streamlit as st
from modules.auth import current_user, render_auth, require_role

st.set_page_config(page_title="clubhub", layout="wide")
st.title("clubhub")

user = current_user()

with st.sidebar:
    st.header("menu")
    if not user:
        sayfa = st.radio("ekran", ["giris / kayit"])
    elif user["role"] == "club_admin":
        sayfa = st.radio("ekran", ["kulup yonetimi", "istatistikler", "hesap"])
    else:
        sayfa = st.radio("ekran", ["etkinlikler", "biletlerim", "hesap"])

if sayfa == "giris / kayit" or sayfa == "hesap":
    render_auth()
elif sayfa == "kulup yonetimi":
    if not require_role("club_admin"):
        st.error("bu ekran sadece kulup yoneticilerine acik.")
    else:
        try:
            from modules.events import render_events_admin
            render_events_admin()
        except ImportError:
            st.info("modules/events.py henuz eklenmedi (kisi 2).")
elif sayfa == "istatistikler":
    if not require_role("club_admin"):
        st.error("bu ekran sadece kulup yoneticilerine acik.")
    else:
        try:
            from modules.reports import render_reports
            render_reports()
        except ImportError:
            st.info("modules/reports.py henuz eklenmedi (kisi 4).")
elif sayfa == "etkinlikler":
    try:
        from modules.events import render_events_student
        render_events_student()
    except ImportError:
        st.info("modules/events.py henuz eklenmedi (kisi 2).")
elif sayfa == "biletlerim":
    try:
        from modules.tickets import render_tickets
        render_tickets()
    except ImportError:
        st.info("modules/tickets.py henuz eklenmedi (kisi 3).")