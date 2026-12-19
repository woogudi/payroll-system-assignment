# Payroll system

A CustomTkinter desktop app for staff records, attendance, leave, tax calculations and monthly payroll reports.

## Local setup

1. Create a Python virtual environment and run `python -m pip install -r requirements.txt`.
2. Provision the existing MySQL database `payroll_tracker` on localhost. Use schema.sql for a new empty database and populate departments and tax brackets before use. Use an isolated development database with synthetic records.
3. Use a restricted MySQL login. Set `PAYROLL_DB_USER` (default `payroll_app`) and `PAYROLL_DB_PASSWORD`. On Windows the password defaults to the local file `%LOCALAPPDATA%/PayrollTracker/app-password`.
4. Run `python main.py` from the project directory.

Keep database dumps, employee snapshots and reports private. The docs branch contains the proposed assignment plan.

## Database relationships

The table definitions in [schema.sql](schema.sql) reflect the local MySQL tables without data. Run the script only in an empty database. No existing tables need to be replaced for this update.

```mermaid
erDiagram
    department ||--o{ employee : contains
    employee ||--o{ attendance_log : records
    employee ||--o{ leave_request : requests
    employee ||--o{ payroll : receives
    tax_bracket ||--o{ payroll : applies
    users {
        int user_id PK
        varchar username UK
        enum role
    }
```

Login accounts are independent of employees. Attendance is unique per employee and date. Payroll is unique per employee and month. Names are not identifiers. The app prompts for confirmation when names and departments match.

Payroll stores the salary at the time of generation. Gross and net amounts are derived values stored for reporting, so strict third normal form is not established. Current department and tax rate still come from linked tables. The application blocks deletion of employees with history, but the existing database foreign keys still cascade direct SQL deletes.

The runtime account needs SELECT on the seven tables, INSERT on users, employee, attendance_log, leave_request and payroll, UPDATE on employee and attendance_log, UPDATE on users.failed_attempts, users.locked_until and leave_request.status, and DELETE on employee only.
