import csv
import os
from tkinter import messagebox

import customtkinter as ctk
import mysql.connector

import leave
import report
import tax

EMPLOYEE_FIELDS = [
    "emp_id",
    "name",
    "dept_id",
    "base_salary",
    "leave_balance",
]


def save_local(run_query):
    """Save a snapshot of the employee table to employees_copy.csv."""
    rows = run_query("SELECT * FROM employee", fetch=True)
    out_path = os.path.abspath("employees_copy.csv")
    cleaned_rows = []
    for r in rows or []:
        cleaned_rows.append(
            {
                k: ("" if r.get(k) is None else r.get(k))
                for k in EMPLOYEE_FIELDS
            }
        )
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=EMPLOYEE_FIELDS,
            extrasaction="ignore",
            restval="",
        )
        writer.writeheader()
        if cleaned_rows:
            writer.writerows(cleaned_rows)
    return out_path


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
    search_entry = ctk.CTkEntry(bar, placeholder_text="Search name", width=230)
    search_entry.pack(side="left")
    filter_menu = ctk.CTkOptionMenu(bar, values=["All"] + names, width=140)
    filter_menu.pack(side="left", padx=8)
    listing = ctk.CTkScrollableFrame(right)
    listing.pack(fill="both", expand=True, padx=8)
    status = ctk.CTkLabel(right, text="")
    status.pack(pady=4)

    def clear():
        selected["id"] = None
        name_entry.delete(0, "end")
        salary_entry.delete(0, "end")

    def select(row):
        clear()
        selected["id"] = row["emp_id"]
        name_entry.insert(0, row["name"])
        salary_entry.insert(0, str(row["base_salary"]))
        dept_menu.set(row["dept_name"])
        status.configure(text=f"Selected: {row['name']} (ID {row['emp_id']})")

    def refresh(*_):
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
                f"{row['emp_id']}  |  {row['name']}  |  "
                f"{row['dept_name']}  |  RM {row['base_salary']:,.2f}"
            )
            ctk.CTkButton(
                listing, text=text, anchor="w", command=lambda r=row: select(r)
            ).pack(fill="x", pady=2)
        status.configure(text=f"{len(rows)} record(s) found")

    def read_form():
        name = " ".join(name_entry.get().split())
        try:
            salary = round(float(salary_entry.get()), 2)
        except ValueError:
            salary = -1
        if not name or len(name) > 100 or not 0 < salary < 100_000_000:
            messagebox.showwarning(
                "Check input", "Enter a name and a salary above 0."
            )
            return None
        return name, departments[dept_menu.get()], salary

    def change(sql, values, success):
        try:
            run_query(sql, values)
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e))
            return
        clear()
        refresh()
        try:
            out_path = save_local(run_query)
            messagebox.showinfo(
                "Success", f"{success}\nSaved CSV: {out_path}"
            )
        except (OSError, mysql.connector.Error) as e:
            messagebox.showinfo("Success", success)
            messagebox.showwarning("CSV copy not saved", str(e))

    def is_duplicate(data):
        rows = run_query(
            "SELECT emp_id FROM employee WHERE name = %s AND dept_id = %s",
            data[:2],
            True,
        )
        if any(r["emp_id"] != selected["id"] for r in rows):
            messagebox.showwarning(
                "Duplicate", "This employee is already in that department."
            )
            return True
        return False

    def add():
        selected["id"] = None
        data = read_form()
        if data and not is_duplicate(data):
            change(
                "INSERT INTO employee (name, dept_id, base_salary) "
                "VALUES (%s, %s, %s)",
                data,
                "Employee saved.",
            )

    def update():
        if selected["id"] is None:
            messagebox.showwarning("Select", "Select an employee first.")
            return
        data = read_form()
        if data and not is_duplicate(data):
            change(
                "UPDATE employee SET name = %s, dept_id = %s, "
                "base_salary = %s WHERE emp_id = %s",
                data + (selected["id"],),
                "Employee updated.",
            )

    def delete():
        if user["role"] != "Admin":
            return
        if selected["id"] is None:
            messagebox.showwarning("Select", "Select an employee first.")
            return
        if messagebox.askyesno(
            "Confirm delete",
            f"Delete employee ID {selected['id']}?\nTheir attendance, "
            "leave and payroll records will also be deleted.",
        ):
            change(
                "DELETE FROM employee WHERE emp_id = %s",
                (selected["id"],),
                "Employee deleted.",
            )

    for text, command in [
        ("Add", add),
        ("Update", update),
        ("Delete", delete),
        ("Clear", clear),
    ]:
        button = ctk.CTkButton(form, text=text, command=command, width=220)
        button.pack(pady=6)
        if text == "Delete":
            button.configure(fg_color="#b3261e", hover_color="#8c1d18")
            if user["role"] != "Admin":
                button.configure(state="disabled")

    if user["role"] == "Admin":
        ctk.CTkButton(
            form, text="Create staff account", command=manage_accounts, width=220
        ).pack(pady=6)

    search_entry.bind("<KeyRelease>", refresh)
    filter_menu.configure(command=refresh)
    refresh()