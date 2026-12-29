"""Student ticket purchases, cancellations and transfers."""
import psycopg
import streamlit as st

from db import get_connection
from modules.auth import current_user, require_role


def _student_id():
    if not require_role("student"):
        raise PermissionError("Please sign in as a student.")
    return current_user()["id"]


def _read(query, params=()):
    _student_id()
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()


def _write(query, params):
    notices = []
    with get_connection() as conn:
        conn.add_notice_handler(lambda message: notices.append(message.message_primary))
        if not conn.execute(query, params).fetchone():
            raise ValueError("You can only cancel your own active ticket.")
    # Connection context has committed. Failed transactions never expose notices.
    return " ".join(notices) or "Ticket updated."


def purchase_ticket(type_id, price):
    return _write(
        """INSERT INTO tickets (owner_id, type_id, unit_price, status)
           VALUES (%s, %s, %s, 'active') RETURNING id""",
        (_student_id(), type_id, price),
    )


def cancel_ticket(ticket_id):
    return _write(
        """UPDATE tickets SET status = 'cancelled'
           WHERE owner_id = %s AND id = %s AND status = 'active' RETURNING id""",
        (_student_id(), ticket_id),
    )


def transfer_ticket(ticket_id, email):
    sender = _student_id()
    if not email.strip():
        raise ValueError("Enter the recipient’s email address.")
    return _write(
        """SELECT transfer_ticket(%s, %s, (SELECT id FROM users WHERE email = %s))""",
        (ticket_id, sender, email.strip().lower()),
    )


def get_my_tickets():
    return _read(
        """SELECT b.id, e.title, e.event_date, e.venue, t.name, b.unit_price, b.status
           FROM tickets b JOIN ticket_types t ON t.id = b.type_id
           JOIN events e ON e.id = t.event_id
           WHERE b.owner_id = %s ORDER BY b.purchased_at DESC, b.id DESC""",
        (_student_id(),),
    )


def get_available_ticket_types(event_id):
    return _read(
        """SELECT t.id, t.name, t.price, least(t.remaining, e.remaining)
           FROM ticket_types t JOIN events e ON e.id = t.event_id
           WHERE e.id = %s AND e.event_date >= CURRENT_DATE ORDER BY t.id""",
        (event_id,),
    )


def _submit(action, *args):
    try:
        message = action(*args)
    except (ValueError, PermissionError) as exc:
        st.error(str(exc))
    except psycopg.errors.RaiseException as exc:
        st.error(exc.diag.message_primary)
    except psycopg.Error:
        st.error("Could not update this ticket. Check your tickets before retrying.")
    else:
        st.session_state["ticket_notice"] = (_student_id(), message)
        st.rerun()


def _show_notice():
    notice = st.session_state.pop("ticket_notice", None)
    if notice and notice[0] == _student_id():
        st.success(notice[1])


def render_purchase_form(event_id):
    """Can also be called by modules.events for a selected event."""
    if not require_role("student"):
        st.error("Only students can buy tickets.")
        return
    _show_notice()
    types = get_available_ticket_types(event_id)
    if not types:
        st.info("No tickets available for this event.")
    for type_id, name, price, remaining in types:
        with st.form(f"buy_{event_id}_{type_id}_{price}"):
            info, action = st.columns([3, 1], vertical_alignment="center")
            info.subheader(name)
            info.caption(f"₺{price:,.2f}   ·   {remaining} remaining")
            if action.form_submit_button(
                "Buy ticket" if remaining else "Sold out",
                disabled=remaining == 0, type="primary",
            ):
                _submit(purchase_ticket, type_id, price)


def render_ticket_catalog():
    """Student Events fallback until the full event browser is merged."""
    if not require_role("student"):
        st.error("Only students can buy tickets.")
        return
    st.header("Events")
    try:
        events = _read(
            """SELECT id, title, event_date, venue FROM events
               WHERE event_date >= CURRENT_DATE ORDER BY event_date, id"""
        )
        if not events:
            st.info("No upcoming events.")
            return
        labels = {i: f"{title} · {date:%d %b %Y} · {venue} (#{i})"
                  for i, title, date, venue in events}
        event_id = st.selectbox("Choose an event", list(labels), format_func=labels.get)
        render_purchase_form(event_id)
    except psycopg.Error:
        st.error("Could not load event tickets.")


def render_tickets():
    if not require_role("student"):
        st.error("Only students can access tickets.")
        return
    st.header("My Tickets")
    _show_notice()
    try:
        tickets = get_my_tickets()
    except psycopg.Error:
        st.error("Could not load your tickets.")
        return
    if not tickets:
        st.info("You have no tickets. Visit Events to buy one.")
    for ticket_id, title, date, venue, name, price, status in tickets:
        with st.container(border=True):
            st.caption(f"TICKET #{ticket_id}   ·   {status.upper()}")
            st.subheader(title)
            st.text(f"{date:%d %b %Y}  ·  {venue}  ·  {name}  ·  ₺{price:,.2f}")
            if status != "active":
                continue
            with st.expander("Transfer or cancel"):
                with st.form(f"transfer_{ticket_id}"):
                    email = st.text_input("Recipient email")
                    if st.form_submit_button("Transfer ticket"):
                        _submit(transfer_ticket, ticket_id, email)
                with st.form(f"cancel_{ticket_id}"):
                    confirmed = st.checkbox("I understand that cancellation is final.")
                    if st.form_submit_button("Cancel ticket"):
                        if confirmed:
                            _submit(cancel_ticket, ticket_id)
                        else:
                            st.error("Confirm cancellation first.")
