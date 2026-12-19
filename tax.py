import csv
import os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from tkinter import filedialog, messagebox

import customtkinter as ctk
import pandas as pd

from report import calculate_pay

TAX_FIELDS = [
    "calculation_time",
    "employee",
    "base_salary",
    "overtime_hours",
    "overtime_pay",
    "gross_salary",
    "tax_rate",
    "tax_deduction",
    "net_salary",
]

DEFAULT_TAX_CSV = "tax_calculations.csv"


def to_decimal(text):
    """Return a finite, non-negative Decimal, or None if the text is invalid."""
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        return None
    return value if value.is_finite() and value >= 0 else None


def append_tax_csv(row_dict, path):
    """Append a tax what-if simulation row to CSV (creates header if new/empty)."""
    out_path = os.path.abspath(path)
    cleaned = {
        k: ("" if row_dict.get(k) is None else row_dict.get(k))
        for k in TAX_FIELDS
    }
    df = pd.DataFrame([cleaned], columns=TAX_FIELDS)
    file_exists_and_non_empty = (
        os.path.exists(out_path) and os.path.getsize(out_path) > 0
    )

    with open(out_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=TAX_FIELDS,
            extrasaction="ignore",
            restval="",
        )
        if not file_exists_and_non_empty:
            writer.writeheader()
        writer.writerows(df.to_dict(orient="records"))
    return out_path


def open_tax(app, run_query):
    people = {
        f"{r['emp_id']} - {r['name']}": r["base_salary"]
        for r in run_query(
            "SELECT emp_id, name, base_salary FROM employee "
            "ORDER BY emp_id",
            fetch=True,
        )
    }
    brackets = run_query(
        "SELECT * FROM tax_bracket ORDER BY min_income", fetch=True
    )

    win = ctk.CTkToplevel(app)
    win.title("Tax calculator (What-if Simulation)")
    win.geometry("560x580")
    win.after(200, win.lift)

    last_calc = {"row": None}

    ctk.CTkLabel(
        win, text="Tax calculator", font=("Arial", 20, "bold")
    ).pack(pady=(15, 5))
    person = ctk.CTkOptionMenu(
        win, values=["Type salary manually"] + list(people), width=300
    )
    person.pack(pady=6)
    salary = ctk.CTkEntry(win, placeholder_text="Base salary (RM)", width=300)
    salary.pack(pady=6)
    hours = ctk.CTkEntry(
        win, placeholder_text="Overtime hours in the month", width=300
    )
    hours.pack(pady=6)
    output = ctk.CTkTextbox(win, font=("Courier New", 13), height=250)

    def pick(choice):
        salary.delete(0, "end")
        if choice in people:
            salary.insert(0, str(people[choice]))

    def calculate():
        base = to_decimal(salary.get())
        overtime = to_decimal(hours.get() or "0")
        if base is None or base <= 0 or base >= 100_000_000:
            messagebox.showwarning(
                "Check input", "Enter a salary above 0.", parent=win
            )
            return False
        if overtime is None or overtime > 300:
            messagebox.showwarning(
                "Check input", "Overtime hours must be 0 to 300.", parent=win
            )
            return False

        result = calculate_pay(base, overtime, brackets)
        output.delete("1.0", "end")
        if result is None:
            last_calc["row"] = None
            output.insert("end", "No tax bracket matches this income.\n")
            return False

        tax_id, overtime_pay, gross, tax, net = result
        rate = next(
            b["tax_rate"] for b in brackets if b["tax_id"] == tax_id
        )
        selected_name = person.get()
        calc_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        last_calc["row"] = {
            "calculation_time": calc_time,
            "employee": selected_name,
            "base_salary": f"{base:.2f}",
            "overtime_hours": f"{overtime:.2f}",
            "overtime_pay": f"{overtime_pay:.2f}",
            "gross_salary": f"{gross:.2f}",
            "tax_rate": f"{rate:.2f}",
            "tax_deduction": f"{tax:.2f}",
            "net_salary": f"{net:.2f}",
        }

        lines = [
            f"Simulated at : {calc_time}",
            f"Employee     : {selected_name}",
            f"Base salary  : RM {base:>10.2f}",
            f"Overtime pay : RM {overtime_pay:>10.2f}",
            f"Gross salary : RM {gross:>10.2f}",
            f"Tax rate     :    {rate:>10.2f} %",
            f"Tax          : RM {tax:>10.2f}",
            f"Net salary   : RM {net:>10.2f}",
            "",
            "Overtime = hours x (base / 26 / 8) x 1.5",
            "Tax = gross x rate of the matching bracket",
        ]
        output.insert("end", "\n".join(lines) + "\n")
        return True

    def export_csv():
        current_base = to_decimal(salary.get())
        current_ot = to_decimal(hours.get() or "0")
        need_recalc = (
            last_calc["row"] is None
            or last_calc["row"]["employee"] != person.get()
            or (
                current_base is not None
                and last_calc["row"]["base_salary"] != f"{current_base:.2f}"
            )
            or (
                current_ot is not None
                and last_calc["row"]["overtime_hours"] != f"{current_ot:.2f}"
            )
        )
        if need_recalc and not calculate():
            return
        if not last_calc["row"]:
            messagebox.showwarning(
                "Export CSV", "Calculate tax first before exporting.", parent=win
            )
            return

        path = filedialog.asksaveasfilename(
            parent=win,
            defaultextension=".csv",
            initialdir=os.path.abspath("."),
            initialfile=DEFAULT_TAX_CSV,
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return
        try:
            out_path = append_tax_csv(last_calc["row"], path)
        except OSError as e:
            messagebox.showerror("Export failed", str(e), parent=win)
            return
        messagebox.showinfo(
            "Export success",
            f"CSV exported successfully.\nSaved to: {out_path}",
            parent=win,
        )

    person.configure(command=pick)
    btn_row = ctk.CTkFrame(win, fg_color="transparent")
    btn_row.pack(pady=8)
    ctk.CTkButton(
        btn_row, text="Calculate", width=145, command=calculate
    ).pack(side="left", padx=5)
    ctk.CTkButton(
        btn_row, text="Export CSV", width=145, command=export_csv
    ).pack(side="left", padx=5)

    output.pack(fill="x", padx=20, pady=6)
    ctk.CTkLabel(
        win,
        text="Brackets: "
        + "   ".join(
            f"RM{b['min_income']:.0f}+ = {b['tax_rate']:.0f}%"
            for b in brackets
        ),
        wraplength=500,
        text_color="gray",
    ).pack(pady=4)