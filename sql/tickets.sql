-- Both triggers take locks in the same order: event, then ticket type.
CREATE OR REPLACE FUNCTION lock_ticket_inventory(p_type_id int)
RETURNS TABLE(event_key int, event_day date, seats int, stock int, cost numeric)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT e.id, e.event_date, e.remaining INTO event_key, event_day, seats
    FROM events e JOIN ticket_types t ON t.event_id = e.id
    WHERE t.id = p_type_id FOR UPDATE OF e;

    SELECT remaining, price INTO stock, cost FROM ticket_types
    WHERE id = p_type_id AND event_id = event_key FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Ticket type unavailable. Refresh and try again.';
    END IF;
    RETURN NEXT;
END;
$$;

CREATE OR REPLACE FUNCTION check_ticket_availability()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    inventory record;
BEGIN
    IF NEW.status IS DISTINCT FROM 'active' THEN
        RAISE EXCEPTION 'New tickets must be active.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.owner_id AND role = 'student') THEN
        RAISE EXCEPTION 'Only students can purchase tickets.';
    END IF;
    SELECT * INTO inventory FROM lock_ticket_inventory(NEW.type_id);
    IF inventory.event_day < CURRENT_DATE THEN
        RAISE EXCEPTION 'This event has ended.';
    ELSIF inventory.seats < 1 OR inventory.stock < 1 THEN
        RAISE EXCEPTION 'Sold out. No tickets remaining.';
    ELSIF NEW.unit_price IS NOT NULL AND NEW.unit_price <> inventory.cost THEN
        RAISE EXCEPTION 'The price changed. Please review it before buying.';
    END IF;
    NEW.unit_price := inventory.cost;
    UPDATE events SET remaining = remaining - 1 WHERE id = inventory.event_key;
    UPDATE ticket_types SET remaining = remaining - 1 WHERE id = NEW.type_id;
    RAISE NOTICE 'Ticket #% purchased successfully.', NEW.id;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_before_ticket_insert ON tickets;
CREATE TRIGGER trg_before_ticket_insert BEFORE INSERT ON tickets
FOR EACH ROW EXECUTE FUNCTION check_ticket_availability();

CREATE OR REPLACE FUNCTION restore_ticket_capacity()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    event_id_to_restore int;
BEGIN
    SELECT event_key INTO event_id_to_restore FROM lock_ticket_inventory(OLD.type_id);
    UPDATE events SET remaining = remaining + 1 WHERE id = event_id_to_restore;
    UPDATE ticket_types SET remaining = remaining + 1 WHERE id = OLD.type_id;
    RAISE NOTICE 'Ticket #% cancelled. Capacity restored.', OLD.id;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_after_ticket_cancel ON tickets;
CREATE TRIGGER trg_after_ticket_cancel AFTER UPDATE OF status ON tickets
FOR EACH ROW WHEN (OLD.status = 'active' AND NEW.status = 'cancelled')
EXECUTE FUNCTION restore_ticket_capacity();

CREATE OR REPLACE FUNCTION transfer_ticket(
    p_ticket_id bigint, p_sender_id int, p_recipient_id int
) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    owned_ticket tickets%ROWTYPE;
BEGIN
    SELECT * INTO owned_ticket FROM tickets WHERE id = p_ticket_id FOR UPDATE;
    IF NOT FOUND OR owned_ticket.owner_id IS DISTINCT FROM p_sender_id
        OR owned_ticket.status <> 'active' THEN
        RAISE EXCEPTION 'You can only transfer your own active ticket.';
    END IF;
    IF p_sender_id = p_recipient_id THEN
        RAISE EXCEPTION 'You cannot transfer a ticket to yourself.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_sender_id AND role = 'student')
        OR NOT EXISTS (SELECT 1 FROM users WHERE id = p_recipient_id AND role = 'student') THEN
        RAISE EXCEPTION 'Both accounts must be registered students.';
    END IF;
    -- Ownership changes, but the ticket remains valid and consumes one seat.
    UPDATE tickets SET owner_id = p_recipient_id WHERE id = p_ticket_id;
    INSERT INTO ticket_transfers (ticket_id, sender_id, recipient_id)
    VALUES (p_ticket_id, p_sender_id, p_recipient_id);
    RAISE NOTICE 'Ticket #% transferred successfully.', p_ticket_id;
END;
$$;
