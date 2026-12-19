import csv
import os
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from tkinter import filedialog, messagebox

import customtkinter as ctk
import mysql.connector

SUMMARY_HEADERS = ["Department", "Staff", "Total net (RM)", "Average net (RM)"]
DETAIL_HEADERS = [
    "Name",
    "Department",
    "Base (RM)",
    "Overtime (RM)",
    "Gross (RM)",
    "Tax rate (%)",
    "Tax (RM)",
    "Net (RM)",
]
EMPLOYEE_SNAPSHOT_HEADERS = [
    "emp_id",
    "name",
    "dept_id",
    "base_salary",
    "leave_balance",
]


def calculate_pay(base_salary, overtime_hours, brackets):
    """Payroll maths done in Python.
    Returns (tax_id, overtime_pay, gross, tax, net) or None if no bracket fits."""
    cents = Decimal("0.01")
    base_dec = Decimal(str(base_salary))
    ot_dec = Decimal(str(overtime_hours))
    hourly_rate = base_dec / Decimal("26") / Decimal("8")
    overtime_pay = (
        ot_dec * hourly_rate * Decimal("1.5")
    ).quantize(cents, ROUND_HALF_UP)
    gross = base_dec + overtime_pay
    for b in brackets:
        min_inc = Decimal(str(b["min_income"]))
        max_inc = Decimal(str(b["max_income"]))
        rate_dec = Decimal(str(b["tax_rate"]))
        if min_inc <= gross < max_inc + cents:
            tax = (gross * rate_dec / Decimal("100")).quantize(
                cents, ROUND_HALF_UP
            )
            return b["tax_id"], overtime_pay, gross, tax, gross - tax
    return None


def generate_payroll(run_query, month, emp_id=None):
    """Create payroll for employees who do not have it for this month yet.
    Returns how many payroll records were created.
    If emp_id is given, only that employee is processed."""
    start = datetime.strptime(month, "%Y-%m").date()
    next_year = start.year + (1 if start.month == 12 else 0)
    next_month = 1 if start.month == 12 else start.month + 1
    end = date(next_year, next_month, 1)
    brackets = run_query("SELECT * FROM tax_bracket", fetch=True)
    staff = run_query(
        "SELECT e.emp_id, e.base_salary, "
        "COALESCE(SUM(a.overtime_hours), 0) AS ot "
        "FROM employee e LEFT JOIN attendance_log a ON a.emp_id = e.emp_id "
        "AND a.log_date >= %s AND a.log_date < %s "
        "WHERE NOT EXISTS (SELECT 1 FROM payroll p WHERE p.emp_id = e.emp_id "
        "AND p.pay_month = %s) AND (%s IS NULL OR e.emp_id = %s) "
        "GROUP BY e.emp_id, e.base_salary",
        (start, end, month, emp_id, emp_id),
        True,
    )
    created = 0
    for person in staff:
        result = calculate_pay(person["base_salary"], person["ot"], brackets)
        if result is None:
            continue
        tax_id, overtime_pay, gross, tax, net = result
        run_query(
            "INSERT INTO payroll (emp_id, tax_id, pay_month, base_salary, "
            "overtime_pay, gross_salary, tax_deduction, net_salary) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                person["emp_id"],
                tax_id,
                month,
                person["base_salary"],
                overtime_pay,
                gross,
                tax,
                net,
            ),
        )
        created += 1
    return created


def fetch_employee_snapshot(run_query, emp_id=None, dept_filter="All"):
    """Fetch employee master snapshot: emp_id, name, dept_id, base_salary, leave_balance."""
    sql = (
        "SELECT e.emp_id, e.name, e.dept_id, e.base_salary, e.leave_balance "
        "FROM employee e "
        "JOIN department d ON d.dept_id = e.dept_id "
        "WHERE 1=1"
    )
    params = []
    if emp_id:
        sql += " AND e.emp_id = %s"
        params.append(emp_id)
    if dept_filter != "All":
        sql += " AND d.dept_name = %s"
        params.append(dept_filter)
    sql += " ORDER BY e.emp_id"
    records = run_query(sql, tuple(params), True)
    rows = []
    for r in records:
        rows.append([
            "" if r.get("emp_id") is None else r.get("emp_id"),
            "" if r.get("name") is None else r.get("name"),
            "" if r.get("dept_id") is None else r.get("dept_id"),
            "" if r.get("base_salary") is None else r.get("base_salary"),
            "" if r.get("leave_balance") is None else r.get("leave_balance"),
        ])
    return rows


def open_report(app, run_query):
    win = ctk.CTkToplevel(app)
    win.title("Payroll report")
    win.geometry("960x560")
    win.after(200, win.lift)
    shown = {
        "month": "",
        "dept": "All",
        "employee": "All employees",
        "meta_lines": [],
        "export_rows": [],
    }

    departments = [
        r["dept_name"]
        for r in run_query(
            "SELECT dept_name FROM department ORDER BY dept_name", fetch=True
        )
    ]
    people = {
        f"{r['emp_id']} - {r['name']}": r["emp_id"]
        for r in run_query(
            "SELECT emp_id, name FROM employee ORDER BY emp_id", fetch=True
        )
    }

    bar = ctk.CTkFrame(win)
    bar.pack(fill="x", padx=10, pady=10)
    month_entry = ctk.CTkEntry(bar, placeholder_text="YYYY-MM", width=100)
    month_entry.insert(0, date.today().strftime("%Y-%m"))
    month_entry.pack(side="left", padx=6, pady=8)
    person_menu = ctk.CTkOptionMenu(
        bar, values=["All employees"] + list(people), width=190
    )
    person_menu.pack(side="left", padx=6)
    dept_menu = ctk.CTkOptionMenu(bar, values=["All"] + departments, width=120)
    dept_menu.pack(side="left", padx=6)

    output = ctk.CTkTextbox(win, font=("Courier New", 12))
    output.pack(fill="both", expand=True, padx=10)

    def build_meta(month, dept_filter, emp_label):
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return [
            f"PAYROLL REPORT ({month})",
            f"Generated : {generated_at}",
            f"Employee  : {emp_label}",
            f"Department: {dept_filter}",
            "Formula   : Overtime = hours x (base / 26 / 8) x 1.5 | Net = Gross - Tax",
        ]

    def show(generate=False):
        month = month_entry.get().strip()
        try:
            if datetime.strptime(month, "%Y-%m").strftime("%Y-%m") != month:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "Month", "Use YYYY-MM, e.g. 2026-11.", parent=win
            )
            return

        emp_label = person_menu.get()
        emp_id = people.get(emp_label)
        dept_filter = dept_menu.get()

        try:
            if generate:
                count = generate_payroll(run_query, month, emp_id)
                messagebox.showinfo(
                    "Payroll",
                    f"Payroll created for {count} employee(s).",
                    parent=win,
                )
            if emp_id:
                show_person(month, emp_id, emp_label, dept_filter)
            else:
                show_full_report(month, dept_filter, emp_label)
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e), parent=win)

    def show_person(month, emp_id, emp_label, dept_filter):
        data = run_query(
            "SELECT e.name, d.dept_name, p.base_salary, p.overtime_pay, "
            "p.gross_salary, t.tax_rate, p.tax_deduction, p.net_salary "
            "FROM payroll p JOIN employee e ON e.emp_id = p.emp_id "
            "JOIN department d ON d.dept_id = e.dept_id "
            "JOIN tax_bracket t ON t.tax_id = p.tax_id "
            "WHERE p.emp_id = %s AND p.pay_month = %s",
            (emp_id, month),
            True,
        )
        output.delete("1.0", "end")
        meta = build_meta(month, dept_filter, emp_label)
        if not data:
            shown.update(
                month=month,
                dept=dept_filter,
                employee=emp_label,
                meta_lines=meta,
                export_rows=[],
            )
            output.insert(
                "end",
                "\n".join(meta)
                + "\n\nNo payroll for this person this month.\n"
                + "Click Generate payroll to create it.\n",
            )
            return

        r = data[0]
        detail_row = [
            r["name"],
            r["dept_name"],
            f"{r['base_salary']:.2f}",
            f"{r['overtime_pay']:.2f}",
            f"{r['gross_salary']:.2f}",
            f"{r['tax_rate']:.2f}",
            f"{r['tax_deduction']:.2f}",
            f"{r['net_salary']:.2f}",
        ]
        shown.update(
            month=month,
            dept=dept_filter,
            employee=emp_label,
            meta_lines=meta,
            export_rows=[DETAIL_HEADERS, detail_row],
        )

        lines = meta + [
            "",
            f"PAYSLIP {month}",
            f"Name         : {r['name']}",
            f"Department   : {r['dept_name']}",
            "",
            f"Base salary  : RM {r['base_salary']:>10.2f}",
            f"Overtime pay : RM {r['overtime_pay']:>10.2f}",
            f"Gross salary : RM {r['gross_salary']:>10.2f}",
            f"Tax ({r['tax_rate']:.0f}%)    : RM {r['tax_deduction']:>10.2f}",
            f"Net salary   : RM {r['net_salary']:>10.2f}",
        ]
        output.insert("end", "\n".join(lines) + "\n")

    def show_full_report(month, dept_filter, emp_label):
        detail_sql = (
            "SELECT e.name, d.dept_name, p.base_salary, p.overtime_pay, "
            "p.gross_salary, t.tax_rate, p.tax_deduction, p.net_salary "
            "FROM payroll p JOIN employee e ON e.emp_id = p.emp_id "
            "JOIN department d ON d.dept_id = e.dept_id "
            "JOIN tax_bracket t ON t.tax_id = p.tax_id "
            "WHERE p.pay_month = %s"
        )
        summary_sql = (
            "SELECT d.dept_name, COUNT(*) AS staff, "
            "SUM(p.net_salary) AS total, AVG(p.net_salary) AS average "
            "FROM payroll p JOIN employee e ON e.emp_id = p.emp_id "
            "JOIN department d ON d.dept_id = e.dept_id "
            "WHERE p.pay_month = %s"
        )
        values = [month]
        if dept_filter != "All":
            detail_sql += " AND d.dept_name = %s"
            summary_sql += " AND d.dept_name = %s"
            values.append(dept_filter)

        detail_data = run_query(
            detail_sql + " ORDER BY e.emp_id", tuple(values), True
        )
        summary_data = run_query(
            summary_sql + " GROUP BY d.dept_name ORDER BY d.dept_name",
            tuple(values),
            True,
        )

        meta = build_meta(month, dept_filter, emp_label)
        output.delete("1.0", "end")

        if not detail_data:
            shown.update(
                month=month,
                dept=dept_filter,
                employee=emp_label,
                meta_lines=meta,
                export_rows=[],
            )
            output.insert(
                "end",
                "\n".join(meta)
                + "\n\nNo payroll for this month.\n"
                + "Click Generate payroll to create it.\n",
            )
            return

        detail_rows = [
            [
                r["name"],
                r["dept_name"],
                f"{r['base_salary']:.2f}",
                f"{r['overtime_pay']:.2f}",
                f"{r['gross_salary']:.2f}",
                f"{r['tax_rate']:.2f}",
                f"{r['tax_deduction']:.2f}",
                f"{r['net_salary']:.2f}",
            ]
            for r in detail_data
        ]

        summary_rows = [
            [
                r["dept_name"],
                r["staff"],
                f"{r['total']:.2f}",
                f"{r['average']:.2f}",
            ]
            for r in summary_data
        ]
        total_net = sum(r["total"] for r in summary_data)
        total_staff = sum(r["staff"] for r in summary_data)
        avg_net = (
            f"{(total_net / total_staff):.2f}" if total_staff else "0.00"
        )
        total_row = ["TOTAL", total_staff, f"{total_net:.2f}", avg_net]

        export_table = (
            [["SECTION", "EMPLOYEE DETAIL"]]
            + [DETAIL_HEADERS]
            + detail_rows
            + [[]]
            + [["SECTION", "DEPARTMENT SUMMARY"]]
            + [SUMMARY_HEADERS]
            + summary_rows
            + [total_row]
        )
        shown.update(
            month=month,
            dept=dept_filter,
            employee=emp_label,
            meta_lines=meta,
            export_rows=export_table,
        )

        lines = meta + ["", "--- EMPLOYEE DETAIL ---"]
        lines.append(
            f"{'Name':<16}{'Dept':<14}{'Base':>10}{'OT':>10}"
            f"{'Gross':>10}{'Tax%':>7}{'Tax':>10}{'Net':>10}"
        )
        for row in detail_rows:
            lines.append(
                f"{str(row[0]):<16}{str(row[1]):<14}{str(row[2]):>10}"
                f"{str(row[3]):>10}{str(row[4]):>10}{str(row[5]):>7}"
                f"{str(row[6]):>10}{str(row[7]):>10}"
            )

        lines += ["", "--- DEPARTMENT SUMMARY ---"]
        for r in [SUMMARY_HEADERS] + summary_rows + [total_row]:
            lines.append(f"{str(r[0]):<18}{str(r[1]):<8}{str(r[2]):<18}{r[3]}")

        output.insert("end", "\n".join(lines) + "\n")

    def export_snapshot_csv():
        emp_label = person_menu.get()
        emp_id = people.get(emp_label)
        dept_filter = dept_menu.get()
        try:
            snap_rows = fetch_employee_snapshot(run_query, emp_id, dept_filter)
            if not snap_rows:
                messagebox.showwarning(
                    "Export",
                    "No employee records found in database.",
                    parent=win,
                )
                return
            path = filedialog.asksaveasfilename(
                parent=win,
                defaultextension=".csv",
                initialdir=os.path.abspath("."),
                initialfile="employees_copy.csv",
                filetypes=[("CSV files", "*.csv")],
            )
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(EMPLOYEE_SNAPSHOT_HEADERS)
                writer.writerows(snap_rows)
            messagebox.showinfo(
                "Saved",
                f"Employee snapshot exported ({len(snap_rows)} row(s)) to:\n{os.path.abspath(path)}",
                parent=win,
            )
        except (OSError, mysql.connector.Error) as e:
            messagebox.showerror("Export failed", str(e), parent=win)

    def export_payroll_csv():
        show(generate=False)
        if not shown["export_rows"]:
            messagebox.showwarning(
                "Export", "No payroll data to export.", parent=win
            )
            return
        month = shown["month"]
        path = filedialog.asksaveasfilename(
            parent=win,
            defaultextension=".csv",
            initialdir=os.path.abspath("."),
            initialfile=f"payroll_report_{month}.csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return
        meta_rows = [[line] for line in shown["meta_lines"]] + [[]]
        table = meta_rows + shown["export_rows"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerows(table)
            messagebox.showinfo(
                "Saved",
                f"Payroll report CSV exported to:\n{os.path.abspath(path)}",
                parent=win,
            )
        except OSError as e:
            messagebox.showerror("Export failed", str(e), parent=win)

    def export_pdf():
        show(generate=False)
        if not shown["export_rows"]:
            messagebox.showwarning(
                "Export", "No payroll data to export.", parent=win
            )
            return
        month = shown["month"]
        path = filedialog.asksaveasfilename(
            parent=win,
            defaultextension=".pdf",
            initialdir=os.path.abspath("."),
            initialfile=f"payroll_report_{month}.pdf",
            filetypes=[("PDF files", "*.pdf")],
        )
        if not path:
            return
        try:
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import (
                Paragraph,
                SimpleDocTemplate,
                Spacer,
                Table,
            )

            styles = getSampleStyleSheet()
            story = [
                Paragraph(f"Payroll report {month}", styles["Title"]),
                Spacer(1, 8),
            ]
            for line in shown["meta_lines"][1:]:
                story.append(Paragraph(line, styles["Normal"]))
            story.append(Spacer(1, 12))
            grid = Table(
                shown["export_rows"],
                style=[("GRID", (0, 0), (-1, -1), 0.5, "grey")],
            )
            story.append(grid)
            SimpleDocTemplate(path).build(story)
            messagebox.showinfo(
                "Saved",
                f"PDF exported to:\n{os.path.abspath(path)}",
                parent=win,
            )
        except (OSError, ImportError) as e:
            messagebox.showerror("Export failed", str(e), parent=win)

    ctk.CTkButton(bar, text="Show", width=80, command=show).pack(
        side="left", padx=6
    )
    ctk.CTkButton(
        bar, text="Generate payroll", width=130, command=lambda: show(True)
    ).pack(side="left", padx=6)
    buttons = ctk.CTkFrame(win, fg_color="transparent")
    buttons.pack(pady=10)
    ctk.CTkButton(
        buttons, text="Export Snapshot CSV", command=export_snapshot_csv
    ).pack(side="left", padx=6)
    ctk.CTkButton(
        buttons, text="Export Payroll CSV", command=export_payroll_csv
    ).pack(side="left", padx=6)
    ctk.CTkButton(
        buttons, text="Export PDF", command=export_pdf
    ).pack(side="left", padx=6)
    show()