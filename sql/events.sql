
CREATE INDEX IF NOT EXISTS idx_events_club_date
    ON events (club_id, event_date);


DROP FUNCTION IF EXISTS get_available_events(INT);

CREATE OR REPLACE FUNCTION get_available_events(p_club_id INT)
RETURNS TABLE (
    id         INT,
    title      VARCHAR(160),
    event_date DATE,
    venue      VARCHAR(160),
    capacity   INT,
    remaining  INT
) AS $$
BEGIN
    RETURN QUERY
    SELECT e.id, e.title, e.event_date, e.venue, e.capacity, e.remaining
    FROM events e
    WHERE e.club_id = p_club_id
      AND e.event_date >= CURRENT_DATE
      AND e.remaining > 0
      AND EXISTS (SELECT 1
                  FROM ticket_types tt
                  WHERE tt.event_id = e.id
                    AND tt.remaining > 0)
    ORDER BY e.event_date, e.id;
END;
$$ LANGUAGE plpgsql STABLE;


CREATE OR REPLACE FUNCTION trg_ticket_type_quota_check()
RETURNS trigger AS $$
DECLARE
    v_capacity    INT;
    v_other_quota INT;
BEGIN
    SELECT capacity INTO v_capacity
    FROM events
    WHERE id = NEW.event_id;

    IF v_capacity IS NULL THEN
        RAISE EXCEPTION 'Event % does not exist', NEW.event_id;
    END IF;

    SELECT COALESCE(SUM(quota), 0) INTO v_other_quota
    FROM ticket_types
    WHERE event_id = NEW.event_id
      AND (TG_OP = 'INSERT' OR id <> NEW.id);

    IF v_other_quota + NEW.quota > v_capacity THEN
        RAISE EXCEPTION 'Total ticket quota (%) would exceed event capacity (%)',
            v_other_quota + NEW.quota, v_capacity
            USING ERRCODE = 'check_violation';
    END IF;

    IF TG_OP = 'UPDATE' AND NEW.quota <> OLD.quota THEN
        NEW.remaining := OLD.remaining + (NEW.quota - OLD.quota);
        IF NEW.remaining < 0 THEN
            RAISE EXCEPTION 'Quota cannot be lower than the number of tickets already sold'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_ticket_type_quota ON ticket_types;
CREATE TRIGGER trg_ticket_type_quota
    BEFORE INSERT OR UPDATE OF quota, event_id ON ticket_types
    FOR EACH ROW
    EXECUTE FUNCTION trg_ticket_type_quota_check();


CREATE OR REPLACE FUNCTION trg_event_capacity_check()
RETURNS trigger AS $$
DECLARE
    v_quota_sum INT;
BEGIN
    SELECT COALESCE(SUM(quota), 0) INTO v_quota_sum
    FROM ticket_types
    WHERE event_id = NEW.id;

    IF v_quota_sum > NEW.capacity THEN
        RAISE EXCEPTION 'Capacity (%) is lower than the total ticket quota (%)',
            NEW.capacity, v_quota_sum
            USING ERRCODE = 'check_violation';
    END IF;

    NEW.remaining := OLD.remaining + (NEW.capacity - OLD.capacity);
    IF NEW.remaining < 0 THEN
        RAISE EXCEPTION 'Capacity cannot be lower than the number of tickets already sold'
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_event_capacity ON events;
CREATE TRIGGER trg_event_capacity
    BEFORE UPDATE OF capacity ON events
    FOR EACH ROW
    WHEN (NEW.capacity IS DISTINCT FROM OLD.capacity)
    EXECUTE FUNCTION trg_event_capacity_check();

