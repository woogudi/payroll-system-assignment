from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from tkinter import messagebox

import customtkinter as ctk
import mysql.connector

import leave
import report
import tax

def save_employee(query, data, target, confirmed_ids):
    rows = query(
        "SELECT emp_id FROM employee WHERE name=%s AND dept_id=%s FOR UPDATE",
        data[:2], True,
    )
    conflicts = {r["emp_id"] for r in rows if r["emp_id"] != target}
    if conflicts - confirmed_ids:
        raise ValueError("Another employee with this name was just saved. Review before retrying.")
    if target is None:
        query("INSERT INTO employee (name, dept_id, base_salary) VALUES (%s,%s,%s)", data)
    else:
        if not query("SELECT emp_id FROM employee WHERE emp_id=%s FOR UPDATE", (target,), True):
            raise ValueError("Employee no longer exists.")
        query("UPDATE employee SET name=%s, dept_id=%s, base_salary=%s WHERE emp_id=%s",
              data + (target,))


def delete_employee(query, target):
    if not query("SELECT emp_id FROM employee WHERE emp_id=%s FOR UPDATE", (target,), True):
        raise ValueError("Employee no longer exists.")
    for table in ("payroll", "attendance_log", "leave_request"):
        if query(f"SELECT emp_id FROM {table} WHERE emp_id=%s LIMIT 1", (target,), True):
            raise ValueError("Cannot delete an employee with payroll, attendance or leave history.")
    query("DELETE FROM employee WHERE emp_id=%s", (target,))


def open_dashboard(app, user, run_query, logout, manage_accounts):
    for widget in app.winfo_children():
        widget.destroy()
    app.geometry("900x600")
    selected = {"id": None}

    departments = {
        r["dept_name"]: r["dept_id"]
        for r in run_query(
            "SELECT * FROM department ORDER BY dept_name", fetch=True
        )
    }
    names = list(departments)

    def do_logout():
        app.geometry("500x400")
        logout()

    top = ctk.CTkFrame(app)
    top.pack(fill="x", padx=10, pady=10)
    ctk.CTkLabel(
        top,
        text=f"Employees | {user['username']} ({user['role']})",
        font=("Arial", 18, "bold"),
    ).pack(side="left", padx=10, pady=8)
    ctk.CTkButton(top, text="Log out", width=90, command=do_logout).pack(
        side="right", padx=10
    )
    ctk.CTkButton(
        top,
        text="Payroll report",
        width=120,
        command=lambda: report.open_report(app, run_query),
    ).pack(side="right")
    ctk.CTkButton(
        top,
        text="Attendance & leave",
        width=140,
        command=lambda: leave.open_leave(app, run_query),
    ).pack(side="right", padx=8)
    ctk.CTkButton(
        top,
        text="Tax calculator",
        width=120,
        command=lambda: tax.open_tax(app, run_query),
    ).pack(side="right")

    form = ctk.CTkFrame(app)
    form.pack(side="left", fill="y", padx=(10, 5), pady=(0, 10))
    name_entry = ctk.CTkEntry(form, placeholder_text="Name", width=220)
    name_entry.pack(padx=15, pady=(20, 8))
    dept_menu = ctk.CTkOptionMenu(form, values=names, width=220)
    dept_menu.pack(pady=8)
    salary_entry = ctk.CTkEntry(
        form, placeholder_text="Base salary (RM)", width=220
    )
    salary_entry.pack(pady=8)

    right = ctk.CTkFrame(app)
    right.pack(side="left", fill="both", expand=True, padx=(5, 10), pady=(0, 10))
    bar = ctk.CTkFrame(right, fg_color="transparent")
    bar.pack(fill="x", padx=8, pady=8)
    ctk.CTkLabel(bar, text="Name").pack(side="left", padx=4)
    search_text = ctk.StringVar()
    search_entry = ctk.CTkEntry(bar, textvariable=search_text, width=230)
    search_entry.pack(side="left")
    filter_menu = ctk.CTkOptionMenu(bar, values=["All"] + names, width=140)
    filter_menu.pack(side="left", padx=8)
    listing = ctk.CTkScrollableFrame(right)
    listing.pack(fill="both", expand=True, padx=8)
    status = ctk.CTkLabel(right, text="")
    status.pack(pady=4)

    def clear():
        selected["id"] = None
        status.configure(text="No employee selected")
        for action in actions:
            action.configure(state="disabled")
        name_entry.delete(0, "end")
        salary_entry.delete(0, "end")

    def select(row):
        clear()
        selected.update(id=row["emp_id"], name=row["name"])
        actions[0].configure(state="normal")
        if user["role"] == "Admin":
            actions[1].configure(state="normal")
        name_entry.insert(0, row["name"])
        salary_entry.insert(0, str(row["base_salary"]))
        dept_menu.set(row["dept_name"])
        status.configure(text=f"Selected: {row['name']} (ID {row['emp_id']})")

    def refresh(*_):
        nonlocal pending
        if pending:
            search_entry.after_cancel(pending)
            pending = None
        clear()
        sql = (
            "SELECT e.*, d.dept_name FROM employee e "
            "JOIN department d ON d.dept_id = e.dept_id "
            "WHERE e.name LIKE %s"
        )
        values = [f"%{search_entry.get().strip()}%"]
        if filter_menu.get() != "All":
            sql += " AND e.dept_id = %s"
            values.append(departments[filter_menu.get()])
        try:
            rows = run_query(sql + " ORDER BY e.emp_id", tuple(values), True)
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e))
            return
        for widget in listing.winfo_children():
            widget.destroy()
        for row in rows:
            text = (
                f"{row['emp_id']}  |  {row['name'][:32]}{'...' if len(row['name']) > 32 else ''}\n"
                f"{row['dept_name']}  |  RM {row['base_salary']:,.2f}"
            )
            ctk.CTkButton(
                listing, text=text, height=48, anchor="w", command=lambda r=row: select(r)
            ).pack(fill="x", pady=2)
        status.configure(text=f"{len(rows)} record(s) found" if rows else "No records found")

    def read_form():
        name = " ".join(name_entry.get().split())
        try:
            salary = Decimal(salary_entry.get()).quantize(Decimal("0.01"), ROUND_HALF_UP)
            if not salary.is_finite():
                raise ValueError
        except (ValueError, InvalidOperation):
            salary = -1
        if not name or len(name) > 100 or not 0 < salary < 100_000_000:
            messagebox.showwarning(
                "Check input", "Enter a name and a salary above 0."
            )
            return None
        return name, departments[dept_menu.get()], salary

    def save(edit=False):
        target = selected["id"] if edit else None
        if edit and target is None:
            return messagebox.showwarning("Select", "Select an employee first.")
        data = read_form()
        if not data:
            return
        try:
            matches = run_query(
                "SELECT emp_id FROM employee WHERE name=%s AND dept_id=%s", data[:2], True
            )
            ids = {r["emp_id"] for r in matches if r["emp_id"] != target}
            if ids and not messagebox.askyesno(
                "Possible duplicate", f"Same name and department as ID(s) {sorted(ids)}. "
                "Confirm this is a different person?"
            ):
                return
            run_query.transaction(
                lambda q: save_employee(q, data, target, ids), "payroll_tracker.employee"
            )
        except (ValueError, mysql.connector.Error) as e:
            return messagebox.showerror("Save failed", str(e))
        refresh()
        messagebox.showinfo("Success", "Employee updated." if edit else "Employee saved.")

    def delete():
        if user["role"] != "Admin":
            return
        target = selected["id"]
        if target is None:
            return messagebox.showwarning("Select", "Select an employee first.")
        if not messagebox.askyesno(
            "Confirm delete", f"Delete {selected['name']} (ID {target}) permanently?\n"
            "Employees with linked history cannot be deleted."
        ):
            return
        try:
            run_query.transaction(lambda q: delete_employee(q, target), admin_only=True)
        except (ValueError, mysql.connector.Error) as e:
            return messagebox.showerror("Delete blocked", str(e))
        refresh()
        messagebox.showinfo("Success", "Employee deleted.")

    actions = []
    for text, command in [
        ("Add", save),
        ("Update", lambda: save(True)),
        ("Delete", delete),
        ("Clear", clear),
    ]:
        button = ctk.CTkButton(form, text=text, command=command, width=220)
        button.pack(pady=6)
        if text in ("Update", "Delete"):
            actions.append(button)
        if text == "Delete":
            button.configure(fg_color="#b3261e", hover_color="#8c1d18")
            if user["role"] != "Admin":
                button.configure(state="disabled")

    if user["role"] == "Admin":
        ctk.CTkButton(
            form, text="Create staff account", command=manage_accounts, width=220
        ).pack(pady=6)

    pending = None

    def search(*_):
        nonlocal pending
        clear()
        status.configure(text="Searching...")
        if pending:
            search_entry.after_cancel(pending)
        pending = search_entry.after(250, refresh)

    search_text.trace_add("write", search)
    filter_menu.configure(command=refresh)
    refresh()