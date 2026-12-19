import hashlib
import hmac
import os
from pathlib import Path
from datetime import datetime, timedelta
from tkinter import messagebox

import customtkinter as ctk
import mysql.connector

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": os.getenv("PAYROLL_DB_PASSWORD") if "PAYROLL_DB_PASSWORD" in os.environ
    else Path(__file__).with_name(".payroll-password").read_text(encoding="utf8").rstrip("\r\n"),
    "database": "payroll_tracker",
}
MAX_ATTEMPTS = 3
LOCK_MINUTES = 5
MIN_PASSWORD_LEN = 8


def run_query(sql, values=(), fetch=False):
    """Run one parameterised query (protects against SQL injection)."""
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, values)
        if fetch:
            return cur.fetchall()
        conn.commit()
    finally:
        conn.close()


def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + ":" + digest.hex()


def check_password(password, stored):
    if not stored or ":" not in stored:
        return False
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def create_admin(username, password):
    if len(username) < 3 or len(password) <= MIN_PASSWORD_LEN:
        messagebox.showwarning(
            "Check input",
            f"Username needs 3+ characters, password must be more than {MIN_PASSWORD_LEN} characters.",
        )
        return False
    run_query(
        "INSERT INTO users (username, password_hash, role) "
        "VALUES (%s, %s, 'Admin')",
        (username, hash_password(password)),
    )
    messagebox.showinfo("Saved", "Admin account created. Please log in.")
    return True


def login(username, password):
    """Return (user, message). user is None if login fails."""
    rows = run_query(
        "SELECT * FROM users WHERE username = %s", (username,), fetch=True
    )
    if not rows:
        return None, "Invalid username or password."
    user = rows[0]
    locked = user.get("locked_until")
    if locked and locked > datetime.now():
        seconds = int((locked - datetime.now()).total_seconds())
        return None, f"Account locked. Try again in {seconds // 60 + 1} min."

    if check_password(password, user["password_hash"]):
        run_query(
            "UPDATE users SET failed_attempts = 0, locked_until = NULL "
            "WHERE user_id = %s",
            (user["user_id"],),
        )
        return user, ""

    attempts = (user.get("failed_attempts") or 0) + 1
    if attempts >= MAX_ATTEMPTS:
        until = datetime.now() + timedelta(minutes=LOCK_MINUTES)
        run_query(
            "UPDATE users SET failed_attempts = 0, locked_until = %s "
            "WHERE user_id = %s",
            (until, user["user_id"]),
        )
        return None, f"Too many attempts. Locked for {LOCK_MINUTES} min."
    run_query(
        "UPDATE users SET failed_attempts = %s WHERE user_id = %s",
        (attempts, user["user_id"]),
    )
    return None, f"Invalid username or password. {MAX_ATTEMPTS - attempts} left."


def show_dashboard(app, user):
    import dashboard

    dashboard.open_dashboard(app, user, run_query, lambda: show_login(app))


def show_register(app):
    for widget in app.winfo_children():
        widget.destroy()
    app.geometry("500x520")

    def entry(text, hidden=""):
        box = ctk.CTkEntry(app, placeholder_text=text, show=hidden, width=260)
        box.pack(pady=5)
        return box

    def back():
        app.geometry("500x400")
        show_login(app)

    ctk.CTkLabel(app, text="Register account", font=("Arial", 20, "bold")).pack(
        pady=15
    )
    name = entry("New username")
    password = entry("New password (more than 8 characters)", "*")
    role = ctk.CTkOptionMenu(app, values=["HR Staff", "Admin"], width=260)
    role.pack(pady=5)
    ctk.CTkLabel(app, text="For Admin only: existing admin approval").pack()
    boss = entry("Admin username")
    boss_password = entry("Admin password", "*")

    def save():
        username = name.get().strip()
        if not 3 <= len(username) <= 50 or len(password.get()) <= MIN_PASSWORD_LEN:
            messagebox.showwarning(
                "Check input",
                f"Username: 3-50 characters, password: more than {MIN_PASSWORD_LEN} characters.",
            )
            return
        try:
            if role.get() == "Admin":
                admin, error = login(boss.get().strip(), boss_password.get())
                if not admin or admin["role"] != "Admin":
                    messagebox.showerror(
                        "Not approved", error or "That user is not an admin."
                    )
                    return
            run_query(
                "INSERT INTO users (username, password_hash, role) "
                "VALUES (%s, %s, %s)",
                (username, hash_password(password.get()), role.get()),
            )
        except mysql.connector.IntegrityError:
            messagebox.showwarning("Duplicate", "Username already exists.")
            return
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e))
            return
        messagebox.showinfo("Saved", "Account created. Please log in.")
        back()

    ctk.CTkButton(app, text="Register", width=260, command=save).pack(pady=8)
    ctk.CTkButton(app, text="Back to login", width=260, command=back).pack()


def show_login(app):
    for widget in app.winfo_children():
        widget.destroy()
    first_run = not run_query("SELECT user_id FROM users LIMIT 1", fetch=True)

    frame = ctk.CTkFrame(app)
    frame.pack(expand=True, padx=40, pady=30)
    title = "Create first admin" if first_run else "Payroll & Leave Tracker"
    ctk.CTkLabel(frame, text=title, font=("Arial", 20, "bold")).pack(
        padx=30, pady=(25, 15)
    )
    user_entry = ctk.CTkEntry(frame, placeholder_text="Username", width=240)
    user_entry.pack(pady=6)
    pass_entry = ctk.CTkEntry(
        frame, placeholder_text="Password", show="*", width=240
    )
    pass_entry.pack(pady=6)
    message = ctk.CTkLabel(frame, text="", text_color="red")
    message.pack(pady=4)

    def submit(event=None):
        username = user_entry.get().strip()
        password = pass_entry.get()
        if not username or not password:
            message.configure(text="Enter both username and password.")
            return
        try:
            if first_run:
                if create_admin(username, password):
                    show_login(app)
                return
            user, error = login(username, password)
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e))
            return
        if user:
            show_dashboard(app, user)
        else:
            message.configure(text=error)
            pass_entry.delete(0, "end")

    ctk.CTkButton(
        frame,
        text="Create account" if first_run else "Log in",
        width=240,
        command=submit,
    ).pack(pady=(6, 25))
    pass_entry.bind("<Return>", submit)
    if not first_run:
        ctk.CTkButton(
            frame,
            text="Register new account",
            width=240,
            command=lambda: show_register(app),
        ).pack(pady=(0, 20))


def main():
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    app = ctk.CTk()
    app.title("Payroll & Leave Tracker")
    app.geometry("500x400")
    try:
        show_login(app)
    except mysql.connector.Error as e:
        messagebox.showerror("Database error", str(e))
        app.destroy()
        return
    app.mainloop()


if __name__ == "__main__":
    main()