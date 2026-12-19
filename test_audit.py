import unittest
from unittest.mock import Mock, patch
from decimal import Decimal
from io import BytesIO

import dashboard
import leave
import main
import report


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.query = Mock()
        self.rates = [dict(min_income=0, max_income=5000, tax_rate=10, tax_id=1)]
        self.staff = [dict(emp_id=1, base_salary=2000, ot=0, payroll_id=None)]

    def batch(self):
        self.query.side_effect = [self.rates, self.staff, 1]
        return report.create_batch(self.query, "2026-12", None, "Finance")

    def test_scope_and_rollover(self):
        self.assertEqual(self.batch(), (1, 0, []))
        sql, params, _ = self.query.call_args_list[1].args
        self.assertIn("d.dept_name=%s", sql)
        self.assertEqual(params[-1], "Finance")
        self.assertEqual(str(params[1]), "2027-01-01")
        self.assertEqual(self.query.call_args.args[1][-1], Decimal("1800.00"))

    def test_unmatched_aborts_before_insert(self):
        self.staff.append(dict(emp_id=2, base_salary=6000, ot=0, payroll_id=None))
        with self.assertRaisesRegex(ValueError, "bracket"):
            self.batch()
        self.assertEqual(self.query.call_count, 2)

    def test_changed_payroll_is_flagged(self):
        self.staff[0].update(payroll_id=3, saved_base=1900, overtime_pay=0, tax_deduction=190)
        self.assertEqual(self.batch(), (0, 1, ["1"]))
        self.assertEqual(self.query.call_count, 2)

    def test_reject_only_pending(self):
        self.query.return_value = 0
        self.assertFalse(leave.decide_request(self.query, 7, 2, "Rejected"))
        sql, params = self.query.call_args.args
        self.assertIn("status='Pending'", sql)
        self.assertEqual(params, (7, 2))

    def test_linked_history(self):
        self.query.side_effect = [[dict(emp_id=1)], [dict(emp_id=1)]]
        with self.assertRaisesRegex(ValueError, "history"):
            dashboard.delete_employee(self.query, 1)
        self.assertEqual(self.query.call_count, 2)

    def test_concurrent_duplicate(self):
        self.query.return_value = [dict(emp_id=1)]
        with self.assertRaises(ValueError):
            dashboard.save_employee(self.query, ("Demo", 2, 1000), None, set())

    @patch.dict(main.DB_CONFIG, password="test")
    @patch("main.mysql.connector.connect")
    def test_transaction_rolls_back(self, connect):
        with self.assertRaises(RuntimeError):
            main.transaction(Mock(side_effect=RuntimeError("interrupted")))
        connect.return_value.rollback.assert_called_once()
        connect.return_value.commit.assert_not_called()
        connect.return_value.close.assert_called_once()

    def test_long_pdf(self):
        pdf = BytesIO()
        rows = [report.DETAIL_HEADERS] + [["A & B " * 16, "Finance"] + ["99999999.99"] * 6] * 45
        report.write_pdf(pdf, "2026-12", ["Payroll", "A & B"], rows)
        self.assertTrue(pdf.getvalue().startswith(b"%PDF"))
