-- Apply after schema.sql. Participation means holding a valid ticket, not check-in.
-- A transfer moves the same ticket. Sample owners can still be the sender.
CREATE OR REPLACE VIEW v_club_participation AS
SELECT e.club_id, e.id AS event_id, t.id AS ticket_id,
       coalesce(tr.recipient_id, t.owner_id) AS user_id, t.unit_price
FROM events e
JOIN ticket_types tt ON tt.event_id = e.id
JOIN tickets t ON t.type_id = tt.id
LEFT JOIN (
    SELECT DISTINCT ON (ticket_id) ticket_id, recipient_id
    FROM ticket_transfers
    ORDER BY ticket_id, transferred_at DESC, id DESC
) tr ON tr.ticket_id = t.id
WHERE t.status IN ('active', 'transferred');

-- One row per event, including events without sales.
CREATE OR REPLACE FUNCTION get_club_statistics(p_club_id integer)
RETURNS TABLE(event_id integer, title varchar, event_date date, capacity integer,
              tickets_held bigint, participants bigint, ticket_value numeric)
LANGUAGE plpgsql STABLE AS $$
DECLARE
    event_row RECORD;
    event_cursor CURSOR FOR
        SELECT e.id, e.title, e.event_date, e.capacity,
               count(p.ticket_id) AS sold, count(DISTINCT p.user_id) AS holders,
               coalesce(sum(p.unit_price), 0) AS amount
        FROM events e
        LEFT JOIN v_club_participation p ON p.event_id = e.id
        WHERE e.club_id = p_club_id
        GROUP BY e.id
        ORDER BY e.event_date DESC, e.id DESC;
BEGIN
    OPEN event_cursor;
    LOOP
        FETCH event_cursor INTO event_row;
        EXIT WHEN NOT FOUND;
        event_id := event_row.id;
        title := event_row.title;
        event_date := event_row.event_date;
        capacity := event_row.capacity;
        tickets_held := event_row.sold;
        participants := event_row.holders;
        ticket_value := event_row.amount;
        RETURN NEXT;
    END LOOP;
    CLOSE event_cursor;
END;
$$;

CREATE OR REPLACE FUNCTION report_event_difference(p_club integer, p_a integer, p_b integer)
RETURNS TABLE(student_id integer, student_name varchar)
LANGUAGE sql STABLE AS $$
    SELECT u.id, u.name
    FROM users u
    JOIN (
        SELECT user_id FROM v_club_participation WHERE club_id = p_club AND event_id = p_a
        EXCEPT
        SELECT user_id FROM v_club_participation WHERE club_id = p_club AND event_id = p_b
    ) d ON d.user_id = u.id
    WHERE u.role = 'student' AND EXISTS (
        SELECT 1 FROM events WHERE club_id = p_club AND id = p_b
    )
    ORDER BY u.name, u.id
$$;

CREATE OR REPLACE FUNCTION report_active_students(p_club integer, p_min integer)
RETURNS TABLE(student_id integer, student_name varchar, event_count bigint)
LANGUAGE sql STABLE AS $$
    SELECT u.id, u.name, count(DISTINCT p.event_id)
    FROM v_club_participation p
    JOIN users u ON u.id = p.user_id
    WHERE p.club_id = p_club AND u.role = 'student'
    GROUP BY u.id, u.name
    HAVING count(DISTINCT p.event_id) >= p_min
    ORDER BY 3 DESC, u.name, u.id
$$;
