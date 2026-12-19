import unittest
from unittest.mock import patch

import main

ADMIN = {"user_id": 1, "role": "Admin"}
HR = {"user_id": 2, "role": "HR Staff"}


class AccountTests(unittest.TestCase):
    @patch("main.run_query")
    def test_no_public_or_hr_creation(self, query):
        for actor in (None, HR):
            for role in ("Admin", "HR Staff"):
                with self.assertRaises(main.mysql.connector.Error):
                    main.provision_account(actor, "staff", "example-only", role)
        query.assert_not_called()

    @patch("main.run_query")
    def test_revoked_admin(self, query):
        for rows in ([], [HR]):
            query.return_value = rows
            with self.assertRaises(main.mysql.connector.Error):
                main.provision_account(ADMIN, "staff", "example-only", "HR Staff")
        self.assertTrue(all(c.args[0].startswith("SELECT") for c in query.call_args_list))

    @patch("main.run_query", return_value=[ADMIN])
    def test_admin_can_create_both_roles(self, query):
        for role in ("HR Staff", "Admin"):
            main.provision_account(ADMIN, " staff ", "example-only", role)
            sql, (name, digest, saved_role) = query.call_args.args
            self.assertIn("INSERT INTO users", sql)
            self.assertEqual((name, saved_role), ("staff", role))
            self.assertTrue(main.check_password("example-only", digest))

    @patch("main.run_query", return_value=[ADMIN])
    def test_invalid_role(self, query):
        with self.assertRaises(ValueError):
            main.provision_account(ADMIN, "staff", "example-only", "Unknown")
        self.assertEqual(query.call_count, 1)

    @patch("main.messagebox.showwarning")
    @patch("main.mysql.connector.connect")
    def test_stale_first_run_window(self, connect, warning):
        conn = connect.return_value
        conn.cursor.return_value.fetchone.side_effect = [(1,), (1,)]
        self.assertFalse(main.create_admin("other", "example-only"))
        conn.commit.assert_not_called()
        conn.close.assert_called_once()

    @patch("main.messagebox.showinfo")
    @patch("main.mysql.connector.connect")
    def test_empty_database(self, connect, info):
        conn = connect.return_value
        conn.cursor.return_value.fetchone.side_effect = [(1,), None]
        self.assertTrue(main.create_admin("first", "example-only"))
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    @patch("main.run_query", return_value=[HR])
    def test_hr_permissions(self, query):
        main.require_access(HR)
        with self.assertRaises(main.mysql.connector.Error):
            main.require_access(HR, admin_only=True)
