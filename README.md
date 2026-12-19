# Payroll system

A CustomTkinter desktop app for staff records, attendance, leave, tax calculations and monthly payroll reports.

## Local setup

1. Create a Python virtual environment and run `python -m pip install -r requirements.txt`.
2. Provision the existing MySQL database `payroll_tracker` on localhost. The schema is not bundled. The current connection uses root. Use an isolated development database with synthetic records.
3. Set `PAYROLL_DB_PASSWORD` in the launch environment or put the password on one line in the ignored file `.payroll-password` beside main.py. The environment takes precedence.
4. Run `python main.py` from the project directory.

Keep database dumps, employee snapshots and reports private. The docs branch contains the proposed assignment plan.
