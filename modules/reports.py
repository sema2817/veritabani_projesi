"""Club statistics for the Statistics page."""

import psycopg
import streamlit as st
from psycopg.rows import dict_row

from db import get_connection
from modules.auth import current_user


def render_reports():
    user = current_user()
    if not user or user.get("role") != "club_admin":
        st.error("Only club admins can access statistics.")
        return

    st.header("Club statistics")
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            # Keep membership and all report queries in the same snapshot.
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            cur.execute("""
                SELECT c.id, c.name FROM clubs c
                JOIN club_members m ON m.club_id = c.id
                JOIN users u ON u.id = m.user_id
                WHERE u.id = %s AND u.role = 'club_admin' AND m.member_role = 'admin'
                ORDER BY c.name
            """, (user["id"],))
            clubs = {row["id"]: row["name"] for row in cur}
            if not clubs:
                st.info("You do not manage any clubs.")
                return

            club = st.selectbox("Club", list(clubs), format_func=clubs.get)
            if club in clubs:
                _dashboard(cur, club)
    except (psycopg.errors.UndefinedFunction, psycopg.errors.UndefinedTable):
        st.error("Reports are unavailable. Apply sql/reports.sql after sql/schema.sql.")
    except (psycopg.Error, RuntimeError):
        st.error("Could not load statistics. Check the database connection.")


def _dashboard(cur, club):
    cur.execute("SELECT * FROM get_club_statistics(%s)", (club,))
    rows = cur.fetchall()
    if not rows:
        st.info("No events yet for this club.")
        return

    cur.execute("""
        SELECT count(DISTINCT user_id) AS holders
        FROM v_club_participation WHERE club_id = %s
    """, (club,))
    holders = cur.fetchone()["holders"]
    sold = sum(r["tickets_held"] for r in rows)
    seats = sum(r["capacity"] for r in rows)
    value = sum(r["ticket_value"] for r in rows)
    for col, label, number in zip(
        st.columns(5),
        ("Events", "Valid tickets", "Unique holders", "Capacity filled", "Ticket value"),
        (len(rows), sold, holders, f"{sold / seats:.1%}", f"₺{value:,.2f}"),
    ):
        col.metric(label, number, border=True)
    st.caption("Based on valid tickets, not check-ins. Transfers count once for "
               "the latest recipient. Cancelled tickets are excluded.")

    overview, active, compare = st.tabs(["Event overview", "Active students", "Compare events"])
    events = {r["event_id"]: f"{r['title']} · {r['event_date']} · #{r['event_id']}"
              for r in rows}
    with overview:
        st.subheader("Tickets and unique holders")
        data = [{
            "Event": events[r["event_id"]],
            "Tickets": r["tickets_held"],
            "Holders": r["participants"],
            "Seats": r["capacity"],
            "Filled": 100 * r["tickets_held"] / r["capacity"],
            "Value (₺)": float(r["ticket_value"]),
        } for r in rows]
        if len(rows) > 1:
            st.bar_chart(data, x="Event", y=["Tickets", "Holders"], stack=False,
                         color=["#0D9488", "#6366F1"])
        st.dataframe(data, hide_index=True, width="stretch", column_config={
            "Filled": st.column_config.ProgressColumn(min_value=0, max_value=100,
                                                     format="%.1f%%"),
            "Value (₺)": st.column_config.NumberColumn(format="%.2f"),
        })
    with active:
        minimum = st.number_input("Minimum distinct events", min_value=1,
                                  value=min(2, len(rows)), step=1)
        cur.execute("SELECT * FROM report_active_students(%s, %s)", (club, minimum))
        _students(cur.fetchall())
    with compare:
        if len(events) < 2:
            st.info("Add a second event to compare student lists.")
            return
        st.subheader("Students with tickets for A but not B")
        left, right = st.columns(2)
        first = left.selectbox("Event A", list(events), format_func=events.get)
        second = right.selectbox("Event B", [e for e in events if e != first],
                                 format_func=events.get)
        cur.execute("SELECT * FROM report_event_difference(%s, %s, %s)",
                    (club, first, second))
        _students(cur.fetchall())


def _students(rows):
    if rows:
        st.caption(f"Matching students · {len(rows)}")
        st.dataframe(rows, hide_index=True, width="stretch", column_config={
            "student_id": "User ID", "student_name": "Student", "event_count": "Events",
        })
    else:
        st.info("No students match this selection.")
