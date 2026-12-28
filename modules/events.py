from datetime import date, timedelta
from decimal import Decimal

import psycopg
import streamlit as st
from psycopg.rows import dict_row

from db import get_connection
from modules.auth import current_user, require_role
from modules.tickets import render_purchase_form

EVENT_COLUMNS = ["title", "event_date", "venue", "capacity", "remaining"]
TYPE_COLUMNS = ["name", "price", "quota", "remaining"]


def _query(sql, params=None):
    """Run a SELECT and return the rows as dicts (short-lived connection)."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def _flash(kind, message):
    """Remember a message to show after st.rerun()."""
    st.session_state["events_flash"] = (kind, message)


def _show_flash():
    flash = st.session_state.pop("events_flash", None)
    if flash:
        kind, message = flash
        (st.success if kind == "success" else st.error)(message)


def _friendly_error(exc, fk_message):
    """Turn a database error into a readable message."""
    # PostgreSQL 18 reports ON DELETE RESTRICT as RestrictViolation.
    if isinstance(
        exc, (psycopg.errors.ForeignKeyViolation, psycopg.errors.RestrictViolation)
    ):
        return fk_message
    if isinstance(exc, psycopg.errors.CheckViolation):
        return f"Rule violated: {exc.diag.message_primary}"
    return f"Database error: {exc}"


def _admin_clubs(user_id):
    """Clubs where this user is a club admin (club_members.member_role = 'admin')."""
    return _query(
        """
        SELECT c.id, c.name
        FROM club_members cm
        JOIN clubs c ON c.id = cm.club_id
        WHERE cm.user_id = %s AND cm.member_role = 'admin'
        ORDER BY c.name
        """,
        (user_id,),
    )


def _create_club(user_id, name, description):
    """Create a club and make its creator the club admin, in one transaction."""
    try:
        with get_connection() as conn:
            club_id = conn.execute(
                "INSERT INTO clubs (name, description) VALUES (%s, %s) RETURNING id",
                (name, description or None),
            ).fetchone()[0]
            conn.execute(
                """
                INSERT INTO club_members (club_id, user_id, member_role)
                VALUES (%s, %s, 'admin')
                """,
                (club_id, user_id),
            )
        return True, f"Club '{name}' was created. You are its admin."
    except psycopg.errors.UniqueViolation:
        return False, "A club with this name already exists."
    except psycopg.Error as exc:
        return False, _friendly_error(exc, "Your account was not found. Please log in again.")


def _create_event(club_id, title, event_date, venue, capacity):
    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO events (club_id, title, event_date, venue, capacity, remaining)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (club_id, title, event_date, venue, capacity, capacity),
            )
        return True, f"Event '{title}' was added."
    except psycopg.Error as exc:
        return False, _friendly_error(exc, "This change is blocked by related records.")


def _update_event(club_id, event_id, title, event_date, venue, capacity):
    try:
        with get_connection() as conn:
            cur = conn.execute(
                """
                UPDATE events
                SET title = %s, event_date = %s, venue = %s, capacity = %s
                WHERE id = %s AND club_id = %s
                """,
                (title, event_date, venue, capacity, event_id, club_id),
            )
            if cur.rowcount == 0:
                return False, "Event not found in your club."
        return True, f"Event '{title}' was updated."
    except psycopg.Error as exc:
        return False, _friendly_error(exc, "This change is blocked by related records.")


def _delete_event(club_id, event_id):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM events WHERE id = %s AND club_id = %s FOR UPDATE",
                    (event_id, club_id),
                )
                if cur.fetchone() is None:
                    return False, "Event not found in your club."
                cur.execute("DELETE FROM ticket_types WHERE event_id = %s", (event_id,))
                cur.execute(
                    "DELETE FROM events WHERE id = %s AND club_id = %s",
                    (event_id, club_id),
                )
        return True, "Event deleted."
    except psycopg.Error as exc:
        return False, _friendly_error(
            exc, "This event has tickets, so it cannot be deleted."
        )


def _create_ticket_type(club_id, event_id, name, price, quota):
    try:
        with get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO ticket_types (event_id, name, price, quota, remaining)
                SELECT e.id, %(name)s::varchar, %(price)s::numeric, %(quota)s::int, %(quota)s::int
                FROM events e
                WHERE e.id = %(event_id)s AND e.club_id = %(club_id)s
                """,
                {
                    "name": name,
                    "price": Decimal(str(round(price, 2))),
                    "quota": quota,
                    "event_id": event_id,
                    "club_id": club_id,
                },
            )
            if cur.rowcount == 0:
                return False, "Event not found in your club."
        return True, f"Ticket type '{name}' was added."
    except psycopg.Error as exc:
        return False, _friendly_error(exc, "This change is blocked by related records.")


def _update_ticket_type(club_id, type_id, name, price, quota):
    try:
        with get_connection() as conn:
            cur = conn.execute(
                """
                UPDATE ticket_types
                SET name = %(name)s, price = %(price)s, quota = %(quota)s
                WHERE id = %(type_id)s
                  AND event_id IN (SELECT id FROM events WHERE club_id = %(club_id)s)
                """,
                {
                    "name": name,
                    "price": Decimal(str(round(price, 2))),
                    "quota": quota,
                    "type_id": type_id,
                    "club_id": club_id,
                },
            )
            if cur.rowcount == 0:
                return False, "Ticket type not found in your club."
        return True, f"Ticket type '{name}' was updated."
    except psycopg.Error as exc:
        return False, _friendly_error(exc, "This change is blocked by related records.")


def _delete_ticket_type(club_id, type_id):
    try:
        with get_connection() as conn:
            cur = conn.execute(
                """
                DELETE FROM ticket_types
                WHERE id = %s
                  AND event_id IN (SELECT id FROM events WHERE club_id = %s)
                """,
                (type_id, club_id),
            )
            if cur.rowcount == 0:
                return False, "Ticket type not found in your club."
        return True, "Ticket type deleted."
    except psycopg.Error as exc:
        return False, _friendly_error(
            exc, "Tickets were sold for this type, so it cannot be deleted."
        )


def render_events_admin():
    st.header("Club management")
    if not require_role("club_admin"):
        st.error("This screen is only accessible to club admins.")
        return

    user = current_user()
    _show_flash()

    clubs = _admin_clubs(user["id"])
    if not clubs:
        st.info("You do not manage a club yet. Create one to get started.")
        _club_form(user["id"])
        return

    club_names = {c["id"]: c["name"] for c in clubs}
    club_ids = list(club_names)
    if len(club_ids) == 1:
        club_id = club_ids[0]
        st.subheader(club_names[club_id])
    else:
        club_id = st.selectbox(
            "Club", club_ids, format_func=club_names.get, key="adm_club"
        )
    with st.expander("Create another club"):
        _club_form(user["id"])

    events = _query(
        """
        SELECT id, title, event_date, venue, capacity, remaining
        FROM events
        WHERE club_id = %s
        ORDER BY event_date, id
        """,
        (club_id,),
    )
    labels = {e["id"]: f"{e['title']} ({e['event_date']})" for e in events}

    tab_list, tab_add, tab_edit, tab_delete, tab_types = st.tabs(
        ["My events", "Add event", "Edit event", "Delete event", "Ticket types"]
    )
    with tab_list:
        _admin_list_tab(events)
    with tab_add:
        _admin_add_tab(club_id)
    with tab_edit:
        _admin_edit_tab(club_id, events, labels)
    with tab_delete:
        _admin_delete_tab(club_id, events, labels)
    with tab_types:
        _admin_types_tab(club_id, events, labels)


def _club_form(user_id):
    with st.form("add_club_form"):
        name = st.text_input("Club name", max_chars=140, key="add_club_name")
        description = st.text_area("Description", key="add_club_description")
        submitted = st.form_submit_button("Create club")

    if submitted:
        if not name.strip():
            st.error("Please enter a club name.")
            return
        ok, msg = _create_club(user_id, name.strip(), description.strip())
        if ok:
            _flash("success", msg)
            st.rerun()
        else:
            st.error(msg)


def _admin_list_tab(events):
    include_past = st.checkbox("Include past events", key="adm_include_past")
    shown = events if include_past else [e for e in events if e["event_date"] >= date.today()]
    if not shown:
        st.info("No events to show.")
        return
    st.dataframe(shown, column_order=EVENT_COLUMNS, hide_index=True)


def _admin_add_tab(club_id):
    with st.form("add_event_form", clear_on_submit=True):
        title = st.text_input("Title", key="add_title")
        event_date = st.date_input(
            "Date",
            value=date.today() + timedelta(days=7),
            min_value=date.today(),
            key="add_date",
        )
        venue = st.text_input("Venue", key="add_venue")
        capacity = st.number_input(
            "Capacity", min_value=1, value=50, step=1, key="add_capacity"
        )
        submitted = st.form_submit_button("Add event")

    if submitted:
        if not title.strip() or not venue.strip():
            st.error("Please fill in the title and the venue.")
            return
        ok, msg = _create_event(club_id, title.strip(), event_date, venue.strip(), int(capacity))
        if ok:
            _flash("success", msg)
            st.rerun()
        else:
            st.error(msg)


def _admin_edit_tab(club_id, events, labels):
    if not events:
        st.info("There are no events to edit yet.")
        return
    event_id = st.selectbox("Event", list(labels), format_func=labels.get, key="edit_event_id")
    ev = next(e for e in events if e["id"] == event_id)

    with st.form("edit_event_form"):
        title = st.text_input("Title", value=ev["title"], key=f"edit_title_{event_id}")
        event_date = st.date_input("Date", value=ev["event_date"], key=f"edit_date_{event_id}")
        venue = st.text_input("Venue", value=ev["venue"], key=f"edit_venue_{event_id}")
        capacity = st.number_input(
            "Capacity", min_value=1, value=int(ev["capacity"]), step=1,
            key=f"edit_capacity_{event_id}",
        )
        st.caption(
            f"Currently {ev['remaining']} of {ev['capacity']} places remaining. "
            "Changing the capacity adjusts the remaining places automatically."
        )
        submitted = st.form_submit_button("Save changes")

    if submitted:
        if not title.strip() or not venue.strip():
            st.error("Please fill in the title and the venue.")
            return
        ok, msg = _update_event(club_id, event_id, title.strip(), event_date, venue.strip(), int(capacity))
        if ok:
            _flash("success", msg)
            st.rerun()
        else:
            st.error(msg)


def _admin_delete_tab(club_id, events, labels):
    if not events:
        st.info("There are no events to delete.")
        return
    event_id = st.selectbox("Event", list(labels), format_func=labels.get, key="del_event_id")

    with st.form("delete_event_form"):
        st.warning(
            "This removes the event and its ticket types. "
            "Events that already have tickets cannot be deleted."
        )
        confirm = st.checkbox("I understand, delete this event", key=f"del_confirm_{event_id}")
        submitted = st.form_submit_button("Delete event")

    if submitted:
        if not confirm:
            st.error("Please tick the confirmation box first.")
            return
        ok, msg = _delete_event(club_id, event_id)
        if ok:
            _flash("success", msg)
            st.rerun()
        else:
            st.error(msg)


def _admin_types_tab(club_id, events, labels):
    if not events:
        st.info("Create an event first.")
        return
    event_id = st.selectbox("Event", list(labels), format_func=labels.get, key="types_event_id")
    event = next(e for e in events if e["id"] == event_id)

    types = _query(
        """
        SELECT id, name, price, quota, remaining
        FROM ticket_types
        WHERE event_id = %s
        ORDER BY id
        """,
        (event_id,),
    )
    used = sum(t["quota"] for t in types)
    st.caption(
        f"Event capacity: {event['capacity']} | quota assigned to ticket types: {used} "
        f"| unassigned: {event['capacity'] - used}"
    )
    if types:
        st.dataframe(types, column_order=TYPE_COLUMNS, hide_index=True)
    else:
        st.info("No ticket types for this event yet.")

    with st.expander("Add ticket type"):
        with st.form("add_type_form", clear_on_submit=True):
            name = st.text_input("Name", key="add_type_name")
            price = st.number_input(
                "Price", min_value=0.0, value=50.0, step=5.0, format="%.2f", key="add_type_price"
            )
            quota = st.number_input("Quota", min_value=1, value=10, step=1, key="add_type_quota")
            submitted = st.form_submit_button("Add ticket type")
        if submitted:
            if not name.strip():
                st.error("Please enter a name.")
            else:
                ok, msg = _create_ticket_type(club_id, event_id, name.strip(), float(price), int(quota))
                if ok:
                    _flash("success", msg)
                    st.rerun()
                else:
                    st.error(msg)

    if not types:
        return
    type_labels = {t["id"]: f"{t['name']} ({t['price']})" for t in types}

    with st.expander("Edit ticket type"):
        type_id = st.selectbox(
            "Ticket type", list(type_labels), format_func=type_labels.get, key="edit_type_id"
        )
        tt = next(t for t in types if t["id"] == type_id)
        with st.form("edit_type_form"):
            name = st.text_input("Name", value=tt["name"], key=f"edit_type_name_{type_id}")
            price = st.number_input(
                "Price", min_value=0.0, value=float(tt["price"]), step=5.0, format="%.2f",
                key=f"edit_type_price_{type_id}",
            )
            quota = st.number_input(
                "Quota", min_value=1, value=int(tt["quota"]), step=1,
                key=f"edit_type_quota_{type_id}",
            )
            st.caption(
                f"{tt['remaining']} of {tt['quota']} tickets remaining. "
                "Changing the quota adjusts the remaining tickets automatically."
            )
            submitted = st.form_submit_button("Save ticket type")
        if submitted:
            if not name.strip():
                st.error("Please enter a name.")
            else:
                ok, msg = _update_ticket_type(club_id, type_id, name.strip(), float(price), int(quota))
                if ok:
                    _flash("success", msg)
                    st.rerun()
                else:
                    st.error(msg)

    with st.expander("Delete ticket type"):
        type_id = st.selectbox(
            "Ticket type", list(type_labels), format_func=type_labels.get, key="del_type_id"
        )
        with st.form("delete_type_form"):
            confirm = st.checkbox("I understand, delete this ticket type", key=f"del_type_confirm_{type_id}")
            submitted = st.form_submit_button("Delete ticket type")
        if submitted:
            if not confirm:
                st.error("Please tick the confirmation box first.")
            else:
                ok, msg = _delete_ticket_type(club_id, type_id)
                if ok:
                    _flash("success", msg)
                    st.rerun()
                else:
                    st.error(msg)


def render_events_student():
    st.header("Events")
    if not current_user():
        st.info("Please log in to browse events.")
        return

    clubs = _query("SELECT id, name FROM clubs ORDER BY name")
    if not clubs:
        st.info("There are no clubs yet.")
        return
    club_names = {c["id"]: c["name"] for c in clubs}

    tab_search, tab_available = st.tabs(["Search events", "Available events"])
    with tab_search:
        _student_search_tab(club_names)
    with tab_available:
        _student_available_tab(club_names)


def _show_ticket_types(event_id):
    types = _query(
        """
        SELECT name, price, quota, remaining
        FROM ticket_types
        WHERE event_id = %s
        ORDER BY price, id
        """,
        (event_id,),
    )
    if types:
        st.dataframe(types, column_order=TYPE_COLUMNS, hide_index=True)
    else:
        st.info("No ticket types have been defined for this event yet.")


def _student_search_tab(club_names):
    """Club + date search (Criterion 5)."""
    choices = [0] + list(club_names)
    club_id = st.selectbox(
        "Club",
        choices,
        format_func=lambda i: "All clubs" if i == 0 else club_names[i],
        key="stu_club",
    )
    col1, col2 = st.columns(2)
    date_from = col1.date_input("From", value=date.today(), key="stu_from")
    date_to = col2.date_input("To", value=date.today() + timedelta(days=365), key="stu_to")
    if date_to < date_from:
        st.warning("The 'To' date must not be before the 'From' date.")
        return

    if club_id:
        rows = _query(
            """
            SELECT e.id, c.name AS club, e.title, e.event_date, e.venue, e.capacity, e.remaining
            FROM events e
            JOIN clubs c ON c.id = e.club_id
            WHERE e.club_id = %s AND e.event_date BETWEEN %s AND %s
            ORDER BY e.event_date, e.id
            """,
            (club_id, date_from, date_to),
        )
    else:
        rows = _query(
            """
            SELECT e.id, c.name AS club, e.title, e.event_date, e.venue, e.capacity, e.remaining
            FROM events e
            JOIN clubs c ON c.id = e.club_id
            WHERE e.event_date BETWEEN %s AND %s
            ORDER BY e.event_date, e.id
            """,
            (date_from, date_to),
        )

    if not rows:
        st.info("No events match your search.")
        return
    st.dataframe(rows, column_order=["club"] + EVENT_COLUMNS, hide_index=True)

    st.subheader("Event details")
    labels = {r["id"]: f"{r['title']} ({r['event_date']})" for r in rows}
    event_id = st.selectbox("Event", list(labels), format_func=labels.get, key="stu_event_id")
    _show_ticket_types(event_id)
    st.subheader("Buy tickets")
    render_purchase_form(event_id)


def _student_available_tab(club_names):
    """Calls the get_available_events(p_club_id) database function (Criterion 11)."""
    club_id = st.selectbox(
        "Club", list(club_names), format_func=club_names.get, key="avail_club"
    )
    rows = _query("SELECT * FROM get_available_events(%s)", (club_id,))
    st.caption("Upcoming events of this club that have places and tickets left.")
    if not rows:
        st.info("This club has no events on sale right now.")
        return
    st.dataframe(rows, column_order=EVENT_COLUMNS, hide_index=True)