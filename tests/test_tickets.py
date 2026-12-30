"""Run from the repository root: python -m unittest discover -s tests -v"""
import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import psycopg
from psycopg import sql

from modules import tickets as api


class Tickets(unittest.TestCase):
    def setUp(self):
        # Restrict even unqualified table references to this disposable schema.
        self.schema = "test_" + uuid.uuid4().hex
        self.url = os.environ["TEST_DATABASE_URL"]
        self.conn = psycopg.connect(self.url, autocommit=True)
        self.addCleanup(self.conn.close)
        name = sql.Identifier(self.schema)
        self.conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))
        self.addCleanup(self.conn.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(name))
        self.conn.execute(sql.SQL("SET search_path TO {}").format(name))
        for file in ("schema", "tickets"):
            self.conn.execute(Path(f"sql/{file}.sql").read_text())
        self.conn.execute("""
            INSERT INTO users(name,email,password_hash,role) VALUES
                ('A','a@test','x','student'),('B','b@test','x','student'),
                ('C','c@test','x','club_admin');
            INSERT INTO clubs(name) VALUES ('Club');
            INSERT INTO events(club_id,title,event_date,venue,capacity,remaining)
                VALUES (1,'Event',CURRENT_DATE+1,'Hall',1,1);
            INSERT INTO ticket_types(event_id,name,price,quota,remaining)
                VALUES (1,'Standard',15,1,1);
        """)
        self.user = {"id": 1, "role": "student"}
        for method, fn in [
            ("get_connection", lambda: psycopg.connect(self.url, options="-csearch_path="+self.schema)),
            ("current_user", lambda: self.user),
            ("require_role", lambda role: self.user["role"] == role),
        ]:
            mock = patch.object(api, method, fn)
            mock.start()
            self.addCleanup(mock.stop)

    def state(self):
        return self.conn.execute("""SELECT e.remaining,t.remaining,
            (SELECT count(*) FROM tickets), (SELECT count(*) FROM ticket_transfers)
            FROM events e JOIN ticket_types t ON t.event_id=e.id""").fetchone()

    def test_price_sequence_and_notices(self):
        self.assertIn("#1 purchased", api.purchase_ticket(1, 15))
        self.conn.execute("UPDATE ticket_types SET price=20")
        self.assertEqual(api.get_my_tickets()[0][5], 15)
        self.assertEqual(self.state(), (0, 0, 1, 0))
        self.assertIn("Capacity restored", api.cancel_ticket(1))
        with self.assertRaises(ValueError):
            api.cancel_ticket(1)
        self.conn.execute("UPDATE tickets SET status='cancelled'")
        self.assertEqual(self.state(), (1, 1, 1, 0))
        with self.assertRaises(psycopg.errors.RaiseException):
            api.transfer_ticket(1, "b@test")

    def test_concurrent_last_seat(self):
        ready = Barrier(2)
        def buy(_):
            ready.wait(timeout=5)
            try:
                api.purchase_ticket(1, 15)
                return True
            except psycopg.errors.RaiseException as err:
                self.assertIn("Sold out", str(err))
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(buy, range(2))), 1)
        self.assertEqual(self.state(), (0, 0, 1, 0))

    def test_transfer_and_previous_owner(self):
        api.purchase_ticket(1, 15)
        for recipient in ("a@test", "c@test", "missing@test"):
            with self.assertRaises(psycopg.errors.RaiseException):
                api.transfer_ticket(1, recipient)
        self.assertIn("transferred", api.transfer_ticket(1, " B@test "))
        self.assertEqual(api.get_my_tickets(), [])
        with self.assertRaises(ValueError):
            api.cancel_ticket(1)
        with self.assertRaises(psycopg.errors.RaiseException):
            api.transfer_ticket(1, "b@test")
        self.assertEqual(self.state(), (0, 0, 1, 1))
        self.user["id"] = 2
        self.assertEqual(api.get_my_tickets()[0][-1], "active")
        api.cancel_ticket(1)
        self.assertEqual(self.state(), (1, 1, 1, 1))

    def test_rollback_after_trigger(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.conn.execute("ALTER TABLE tickets ADD CHECK (unit_price < 10)")
            api.purchase_ticket(1, 15)
        self.assertEqual(self.state(), (1, 1, 0, 0))

    def test_eligibility(self):
        for statement, price in [
            ("SELECT 1", 20),
            ("UPDATE ticket_types SET remaining=0", 15),
            ("UPDATE ticket_types SET remaining=1; UPDATE events SET remaining=0", 15),
            ("UPDATE events SET remaining=1,event_date=CURRENT_DATE-1", 15),
        ]:
            self.conn.execute(statement)
            with self.assertRaises(psycopg.errors.RaiseException):
                api.purchase_ticket(1, price)
        self.user["role"] = "club_admin"
        with self.assertRaises(PermissionError):
            api.purchase_ticket(1, 15)
        self.assertEqual(self.state(), (1, 1, 0, 0))
