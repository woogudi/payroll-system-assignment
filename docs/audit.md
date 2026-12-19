# Payroll audit | 32 verification checks

**Readiness: High risk.** A new user can register for HR access without approval. Payroll generation can write outside the displayed department, and competing leave decisions can leave the wrong balance. Resolve the intended access and write rules before accepting a visual redesign. Search, parameterized queries and aggregate reporting already have useful implementations.

Reviewed baseline `5728a78` against **Database Project Verification Checklist (1)**, in PDF order. The seven sections total 100 marks plus 5 bonus. Item weights are unspecified, so this is not a predicted grade.

Static review only. No app session, live MySQL checks, data changes or export tests. SQL references are to the nearby untracked `payroll_tracker_final.sql`, not proof of the installed schema. Its opening statements drop the database. Do not use it against existing data. No ERD was found in the baseline. All proposed changes below await a decision.

## Visual walkthrough

The left path shows a possible outcome inferred from the code. The right path shows a proposed change. These are illustrative scenarios, not live test results. The full severity table and all 32 checks follow the diagrams.

### High H1 - Who can access salaries?

```mermaid
flowchart TD
    S["A visitor selects HR Staff"]
    S -->|Current| A["Only Admin signup requires approval"]
    A --> B["New HR user can log in"]
    B --> C["New user can view and edit salaries"]
    S -->|Proposed| D["Require approval for HR access"]
    D --> E["Check permissions on each action"]
    E --> F["Unapproved users cannot access payroll"]
    style C fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d
    style F fill:#dcfce7,stroke:#15803d,color:#14532d
```

**Evidence** - `main.py:127-152, 214-220` checks approval for Admin registration. `dashboard.py:201-250` restricts the Delete button but leaves Update enabled.

**Acceptance test** - Try to view an employee and change a salary before approval. Both actions should be denied.

### High H2 - Whose payroll records are created?

```mermaid
flowchart TD
    S["Select Finance and all employees"]
    S -->|Current| A["Generation receives no department"]
    A --> B["Payroll can be written for other teams"]
    B --> C["Finance report hides those extra writes"]
    S -->|Proposed| D["Preview the eligible Finance employees"]
    D --> E["Use one scope for writes and reports"]
    E --> F["Only Finance records are created"]
    style C fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d
    style F fill:#dcfce7,stroke:#15803d,color:#14532d
```

**Evidence** - `report.py:189-204` passes the month and employee ID to generation. The department filter enters the full report query at `report.py:287-296`.

**Acceptance test** - With one eligible employee each in Finance and IT, generate Finance payroll. Verify one Finance insert, zero IT inserts and one exported row.

### High H3 - Can a payroll run finish halfway?

```mermaid
flowchart TD
    S["Run payroll for three employees"]
    S -->|Current| A["First employee is committed"]
    A --> B["Second has no matching tax bracket"]
    B --> C["Third is paid while the second is skipped"]
    S -->|Proposed| D["Validate the entire batch before saving"]
    D --> E["List missing brackets and pause the run"]
    E --> F["After correction, save all rows together"]
    style C fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d
    style F fill:#dcfce7,stroke:#15803d,color:#14532d
```

**Evidence** - `report.py:74-95` skips an unmatched bracket and inserts each valid row. `main.py:23-34` commits each write. The example assumes the third row succeeds.

**Acceptance test** - Introduce a bracket gap and confirm no rows are saved under the proposed all-or-nothing policy. Correct it and retry. A repeat run should create no duplicates.

### High H4 - Two people decide the same leave request

```mermaid
flowchart TD
    S["Both reviewers see Pending"]
    S -->|Current| A["Approval deducts two days"]
    A --> B["Rejection checks only the request ID"]
    B --> C["Rejected request still costs two days"]
    S -->|Proposed| D["Require Pending for both writes"]
    D --> E["Only the first decision succeeds"]
    E --> F["Second reviewer sees the final decision"]
    style C fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d
    style F fill:#dcfce7,stroke:#15803d,color:#14532d
```

**Evidence** - `leave.py:151-178` reads the status first. Approval checks Pending again during the update. Rejection does not.

**Acceptance test** - Start with 14 days. Two concurrent decisions should end with either Approved and 12 days or Rejected and 14 days.

### Medium M4 - Can a hidden employee still be edited?

```mermaid
flowchart TD
    S["Select Alex, then search for Sam"]
    S -->|Current| A["The list refreshes but keeps the selection"]
    A --> B["The form still targets Alex"]
    B --> C["An edit may affect the hidden employee"]
    S -->|Proposed| D["Clear selection when Alex disappears"]
    D --> E["Disable edits until a row is selected"]
    E --> F["Show the target name and ID before saving"]
    style C fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d
    style F fill:#dcfce7,stroke:#15803d,color:#14532d
```

**Evidence** - `dashboard.py:129-155` rebuilds the list. Update and Delete use the stored ID at `dashboard.py:211-236`.

**Acceptance test** - Filter Alex out of the list. Verify that Update and Delete stay disabled until a visible employee is selected.

## Findings by severity

High means unauthorized access, wrong payroll or inconsistent records. Medium means a plausible workflow error, privacy exposure or missing assessment evidence. Low means usability or presentation friction. The scenarios below are verification steps, not completed tests.

| Priority | Finding and evidence | Decision or test |
|---|---|---|
| High H1 | Registration is available before login. Only Admin requires approval. HR can edit salaries, open payroll and decide leave. Only the Delete button checks the role on the dashboard. See main.py 127-152, 214-220, dashboard.py 74-90, 201-250 and leave.py 151-191. | Decide who provisions HR and which actions require Admin. Verify a new, unapproved user cannot read salaries or change records. |
| High H2 | report.py 192-220 passes only month and employee to generation. A department selection can produce payroll for all departments. A single-person report can also carry a department label that disagrees with the query. | Select one department in a two-department fixture. Compare inserted IDs, displayed rows and both exports. Require one consistent scope or explicitly label global generation. |
| High H3 | report.py 53-96 skips unmatched tax brackets and existing months. main.py 23-34 commits each write separately. A failed batch can be partial, and later attendance corrections do not refresh existing pay. | Test a bracket gap, an interrupted batch and a corrected overtime entry. Decide whether a month is locked or recalculable. Account for each employee as created, unchanged, skipped or failed. |
| High H4 | leave.py 151-178 checks Pending before writing. Rejection then updates by ID alone. If another operator approves in between, the rejection can overwrite approval after leave was deducted. | Race approval and rejection in two test sessions. Require one final decision and a balance matching it. |
| Medium M1 | dashboard.py 21-40, 175-185 automatically copies employee data including salaries after edits. Git ignores CSVs, but the local copy remains. | Decide whether snapshots are necessary and who can access them. Check the output location and failure feedback. |
| Medium M2 | dashboard.py 188-221 checks name plus department before writing. SQL employee has no matching unique key. Namesakes can be blocked and concurrent inserts can both pass. | Agree on employee identity. Test two namesakes and simultaneous saves. |
| Medium M3 | dashboard.py 224-236 warns of cascading deletion. SQL removes attendance, leave and payroll history. This can satisfy the rubric while changing past totals. | Decide whether to archive employees. Compare historical reports before and after a test deletion. |
| Medium M4 | dashboard.py 129-155 refreshes results without clearing the selected ID. Update and Delete can still target a hidden employee. Each keystroke performs a synchronous query. | Select A, filter to B and inspect the form and actions. Require a visible target and check responsiveness with a large list. |
| Medium M5 | SQL defines keys but the repo lacks an ERD and a reproducible schema. Stored payroll totals and historical salary need a dependency and snapshot review. | Compare live DDL with the seven tables before claiming 3NF or cascade behavior. |
| Medium M6 | main.py 10-16 uses a root database account and reads the local password file at import when the environment variable is absent. A fresh checkout without either setting fails before login. | Verify setup on a clean machine and determine minimum database permissions. |
| Low L1 | dashboard.py 145-155 uses delimited button text and a numeric result count. Long names can make comparison difficult. | Check long names, zero matches and keyboard selection. |
| Low L2 | report.py 453-496 builds a PDF table without explicit column widths or repeated headers. Layout failure is unverified. | Inspect a multi-page report with long names and large amounts. |

## Rubric map

**Present** means code exists, not a verified pass. **Partial** means incomplete coverage or a known issue. **Open** means evidence is missing. Paths use baseline line numbers. Each row includes the remaining check.

| ID | Target | Criterion | Status | Evidence and verification |
|---|---|---|---|---|
| 1.1 | Core | Database login | Present | main.py 65-99 queries users. Try valid and unknown accounts. |
| 1.2 | Excellent | Role separation | Partial | H1. Compare Admin and HR permissions for every write and export. |
| 1.3 | Excellent | Password hashing | Present | main.py 36-46, 57-59, 150-152 use salted PBKDF2. Verify two test users with the same password have different stored hashes. |
| 1.4 | Core | Invalid login feedback | Present | main.py 65-99, 188-205. Check wrong passwords, lockout and recovery. |
| 1.5 | Core | Prevent login bypass | Partial | main.py 188-220 gates dashboard entry. Check logout with child windows open. H1 concerns account enrollment, not a demonstrated login bypass. |
| 2.1 | Core | Insert into appropriate tables | Present | dashboard.py 200-209, leave.py 112-149. Read back inserted IDs and relationships. |
| 2.2 | Core | Form and database validation | Partial | dashboard.py 157-168 requires positive salary. SQL permits zero. Test boundaries in both layers. |
| 2.3 | Excellent | Bound SQL parameters | Present | main.py 23-34 and dashboard.py 129-141, 205-221 bind values. Verify punctuation round-trips. |
| 2.4 | Excellent | Duplicate prevention | Partial | M2. SQL has unique username, employee/day and employee/month keys. Verify each constraint. |
| 2.5 | Core | Special characters and optional blanks | Open | dashboard.py 157-168 and tax.py 102-103. Save O'Neil and Unicode names, then test blank optional overtime. |
| 3.1 | Core | Accurate retrieval | Present | dashboard.py 129-155. Compare IDs against known fixtures. |
| 3.2 | Excellent | Partial and combined filters | Present | dashboard.py 134-141 uses LIKE plus department. Check matching names across departments. |
| 3.3 | Core | Readable results | Partial | L1. Check alignment and complete amounts at narrow widths. |
| 3.4 | Core | Empty search feedback | Present | dashboard.py 155 shows zero records. Verify stale actions are cleared per M4. |
| 4.1 | Core | Delete selected record | Partial | dashboard.py 224-236 uses ID. Test hidden selection per M4. |
| 4.2 | Excellent | Confirm deletion | Present | dashboard.py 228-236 lists dependent data. Cancel and confirm no changes. |
| 4.3 | Excellent | Handle foreign keys | Present | SQL defines three employee cascades. Confirm the installed rules and M3 retention decision. |
| 4.4 | Core | No orphan records | Open | After deleting a fixture, check attendance, leave and payroll for dangling IDs and verify unrelated rows remain. |
| 5.1 | Core | Structured reports | Present | report.py 208-369 provides detail and summaries. Reconcile both views. |
| 5.2 | Excellent | SQL aggregation | Present | report.py 280-296 uses COUNT, SUM, AVG and GROUP BY. Compare with hand totals. |
| 5.3 | Excellent | Report filters | Partial | H2. Test month, employee and department together, including conflicting selections. |
| 5.4 | Excellent | Print or export | Present | report.py 420-496 offers CSV and PDF. Compare files against the screen and check L2. |
| 6.1 | Core | Consistent style | Open | main.py 111-185, dashboard.py 65-113 and report.py 130-166 use CustomTkinter. Compare typography, spacing and contrast visually. |
| 6.2 | Core | Navigation | Present | dashboard.py 60-90 links modules and logout. Test window switching and keyboard return. |
| 6.3 | Core | Action feedback | Partial | dashboard.py 170-185 confirms saves. report.py 194-201 reports only created count. See H3. |
| 6.4 | Excellent | Responsive layout | Open | dashboard.py 49, report.py 130 and leave.py 21 set initial sizes. Test 1366x768 and 1920x1080 at 100% and 125% scaling. |
| 7.1 | Core | ERD matches schema | Open | M5. Compare cardinalities, optionality and keys with installed DDL. |
| 7.2 | Excellent | Third normal form | Open | M5. Document candidate keys and dependencies, including whether payroll amounts are historical facts or derived values. |
| 7.3 | Core | Keys and data types | Partial | SQL declares primary keys, foreign keys and DECIMAL money. Check pay_month formatting and overtime precision against form inputs. |
| 7.4 | Core | Referential integrity | Open | SQL declares relationships. Try invalid department, employee and tax references in an isolated fixture. |
| B.1 | Bonus | Load and edit | Present | dashboard.py 115-127, 211-222. Select, edit, reload and confirm the same ID. |
| B.2 | Bonus | Same validation on edit | Partial | Add and Update share read_form and is_duplicate. Repeat invalid salary, duplicate and invalid department checks. |

## UI redesign review order

1. **High** | Registration, payroll and leave. Show who can act, the exact affected employees and month, and the result of each operation. Visual controls alone cannot resolve H1-H4. Keep backend changes pending separate approval.
2. **Medium** | Employee workspace and exports. Keep the selected employee visible, show the name and ID before deletion, and distinguish viewing, generating and exporting. Confirm the export destination.
3. **Low** | Standardize navigation, spacing, typography, focus and status messages across login, registration, employees, attendance, leave, tax and reports. Verify resizing and printed output before accepting the branch.

No remedies are approved by this audit. Defer final documentation until the team selects the findings to address.
