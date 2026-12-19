from datetime import date, datetime
from tkinter import messagebox

import customtkinter as ctk
import mysql.connector


def open_leave(app, run_query):
    people = {
        f"{r['emp_id']} - {r['name']}": r["emp_id"]
        for r in run_query(
            "SELECT emp_id, name FROM employee ORDER BY emp_id", fetch=True
        )
    }
    if not people:
        messagebox.showwarning("No employees", "Add an employee first.")
        return

    win = ctk.CTkToplevel(app)
    win.title("Attendance & leave")
    win.geometry("760x560")
    win.after(200, win.lift)

    person = ctk.CTkOptionMenu(win, values=list(people), width=280)
    person.pack(pady=10)

    def make_row(buttons=False):
        frame = ctk.CTkFrame(win, fg_color="transparent")
        frame.pack(pady=4)
        return frame

    def make_entry(parent, hint, value="", width=130):
        box = ctk.CTkEntry(parent, placeholder_text=hint, width=width)
        if value:
            box.insert(0, value)
        box.pack(side="left", padx=4)
        return box

    def make_button(parent, text, command):
        ctk.CTkButton(
            parent, text=text, command=command, width=130
        ).pack(side="left", padx=4)

    today = date.today().isoformat()
    row1 = make_row()
    day = make_entry(row1, "Date YYYY-MM-DD", today)
    state = ctk.CTkOptionMenu(
        row1, values=["Present", "Absent", "Late", "On Leave"], width=120
    )
    state.pack(side="left", padx=4)
    overtime = make_entry(row1, "OT hours", "0", 80)

    row2 = make_row()
    start = make_entry(row2, "Leave start", today)
    end = make_entry(row2, "Leave end", today)
    leave_id = make_entry(row2, "Leave ID", width=80)

    row3 = make_row()
    row4 = make_row()
    output = ctk.CTkTextbox(win, font=("Courier New", 13))
    output.pack(fill="both", expand=True, padx=10, pady=10)

    def warn(text):
        messagebox.showwarning("Check input", text, parent=win)

    def done(text):
        messagebox.showinfo("Success", text, parent=win)
        refresh()

    def parse(text):
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()

    def refresh(*_):
        emp = (people[person.get()],)
        try:
            balance_rows = run_query(
                "SELECT leave_balance FROM employee WHERE emp_id = %s",
                emp,
                True,
            )
            if not balance_rows:
                return
            balance = balance_rows[0]["leave_balance"]
            lines = [f"Leave balance: {balance} days", "", "Leave requests"]
            for r in run_query(
                "SELECT * FROM leave_request WHERE emp_id = %s "
                "ORDER BY start_date DESC",
                emp,
                True,
            ):
                lines.append(
                    f"ID {r['leave_id']}: {r['start_date']} to "
                    f"{r['end_date']}  {r['status']}"
                )
            lines += ["", "Recent attendance"]
            for r in run_query(
                "SELECT * FROM attendance_log WHERE emp_id = %s "
                "ORDER BY log_date DESC LIMIT 10",
                emp,
                True,
            ):
                lines.append(
                    f"{r['log_date']}  {r['status']:<10}"
                    f"OT {r['overtime_hours']}"
                )
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e), parent=win)
            return
        output.delete("1.0", "end")
        output.insert("end", "\n".join(lines))

    def save_attendance():
        try:
            when, hours = parse(day.get()), float(overtime.get())
            if not 0 <= hours <= 12:
                raise ValueError
        except ValueError:
            return warn("Use YYYY-MM-DD and 0 to 12 overtime hours.")
        run_query(
            "INSERT INTO attendance_log "
            "(emp_id, log_date, status, overtime_hours) "
            "VALUES (%s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
            "status = VALUES(status), overtime_hours = VALUES(overtime_hours)",
            (people[person.get()], when, state.get(), hours),
        )
        done("Attendance saved.")

    def request_leave():
        try:
            first, last = parse(start.get()), parse(end.get())
        except ValueError:
            return warn("Use YYYY-MM-DD.")
        if last < first:
            return warn("End date is before start date.")
        emp = people[person.get()]
        if run_query(
            "SELECT 1 FROM leave_request WHERE emp_id = %s AND "
            "status <> 'Rejected' AND start_date <= %s "
            "AND end_date >= %s",
            (emp, last, first),
            True,
        ):
            return warn("These dates overlap another request.")
        run_query(
            "INSERT INTO leave_request (emp_id, start_date, end_date) "
            "VALUES (%s, %s, %s)",
            (emp, first, last),
        )
        done("Leave request saved as Pending.")

    def decide(status):
        number = leave_id.get().strip()
        key = (number, people[person.get()])
        find = (
            "SELECT status FROM leave_request "
            "WHERE leave_id = %s AND emp_id = %s"
        )
        found = run_query(find, key, True) if number.isdecimal() else []
        if not found or found[0]["status"] != "Pending":
            return warn("Enter the ID of a Pending request shown below.")
        if status == "Approved":
            run_query(
                "UPDATE leave_request l JOIN employee e ON e.emp_id = l.emp_id "
                "SET l.status = 'Approved', e.leave_balance = e.leave_balance "
                "- (DATEDIFF(l.end_date, l.start_date) + 1) "
                "WHERE l.leave_id = %s AND l.status = 'Pending' AND "
                "e.leave_balance >= DATEDIFF(l.end_date, l.start_date) + 1",
                (number,),
            )
        else:
            run_query(
                "UPDATE leave_request SET status = 'Rejected' "
                "WHERE leave_id = %s",
                (number,),
            )
        if run_query(find, key, True)[0]["status"] != status:
            return warn("Not enough leave balance.")
        done(f"Leave {status.lower()}.")

    def safely(action):
        def run():
            try:
                action()
            except mysql.connector.Error as e:
                messagebox.showerror("Database error", str(e), parent=win)

        return run

    make_button(row3, "Save attendance", safely(save_attendance))
    make_button(row3, "Request leave", safely(request_leave))
    make_button(row4, "Approve", safely(lambda: decide("Approved")))
    make_button(row4, "Reject", safely(lambda: decide("Rejected")))
    person.configure(command=refresh)
    refresh()