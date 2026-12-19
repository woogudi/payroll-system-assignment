# Payroll assignment plan

This draft reflects the current Python application. Confirm deliverables, payroll rules and grading criteria against the assignment brief before signing off.

## Working agreement

Keep main as the baseline. Implement and test changes on dev. Maintain requirements, diagrams, audit findings and demonstration notes on docs. Link each requirement to a test and evidence before merging.

## 1. Establish a reproducible baseline

- Obtain the rubric and a schema-only MySQL export. Map tables, foreign keys, triggers, unique keys and deletion rules in an ER diagram.
- Create fictional employees in two departments, two roles, attendance across a month boundary, leave requests and tax brackets. Document setup and reset steps.
- Record current workflows and expected outputs. Verify a clean install can reach login and generate a sample report without real employee data.

## 2. Audit backend behavior before redesign

For every finding record severity, module and function, reproduction steps, expected and observed results, fix commit and regression test. These are checks to perform, not confirmed defects.

| Area | Checks and evidence |
| --- | --- |
| main.py | Test first-admin setup, concurrent registration, role enforcement, password validation, lockout expiry and database errors. Verify connection cleanup and least-privilege access. |
| dashboard.py | Validate required fields, salary precision and department references. Trace employee deletion through dependent records. Check snapshot permissions and failures. |
| leave.py | Try duplicate attendance, negative overtime, reversed and overlapping dates, insufficient balance and simultaneous approvals. Show that one approval deducts leave exactly once. |
| report.py | Hand-check overtime, rounding, December rollover, missing brackets and duplicate runs. Simulate failure halfway through a batch and verify recovery. Reconcile department totals with detail rows and both exports. |
| tax.py | Compare calculator results with payroll at each threshold and one cent either side. Check gaps, overlaps, invalid inputs and CSV handling. Confirm flat versus marginal rates with the brief. |

## 3. Redesign on dev

1. Sketch login, registration, staff, attendance, leave, tax and report screens. Confirm navigation and permitted actions for each role.
2. Define shared typography, spacing, currency and date formats, keyboard focus, validation messages and confirmation dialogs. Keep calculations separate from widgets.
3. Implement one workflow per review. Check resizing, keyboard navigation, empty tables, long names, database failures and cancellation. Compare results with baseline fixtures after each change.

## 4. Validate and submit

Run calculation unit tests, MySQL integration tests and a fresh-install walkthrough. Demonstrate creating an employee, recording overtime, approving leave, generating payroll twice and reconciling the exported net pay. Capture anonymized screenshots and test results.

Deliver the rubric mapping, ER diagram, setup guide, audit log, UI walkthrough, test evidence and known limitations. Review tracked files for credentials and private data before merging approved changes into main.
