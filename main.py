import hashlib
import hmac
import os
from pathlib import Path
from datetime import datetime, timedelta
from tkinter import messagebox

import customtkinter as ctk
import mysql.connector

password_file = Path(os.getenv("LOCALAPPDATA", Path.home())) / "PayrollTracker" / "app-password"
DB_CONFIG = {
    "host": "localhost",
    "user": os.getenv("PAYROLL_DB_USER", "payroll_app"),
    "password": os.getenv("PAYROLL_DB_PASSWORD") if "PAYROLL_DB_PASSWORD" in os.environ
    else (password_file.read_text(encoding="utf8").rstrip("\r\n") if password_file.exists() else None),
    "database": "payroll_tracker",
}
MAX_ATTEMPTS = 3
LOCK_MINUTES = 5
MIN_PASSWORD_LEN = 8


def transaction(action, lock=None):
    """Execute one work unit. A named lock serializes competing desktop clients."""
    if DB_CONFIG["password"] is None:
        raise mysql.connector.Error("Set PAYROLL_DB_USER and PAYROLL_DB_PASSWORD before signing in.")
    conn = mysql.connector.connect(**DB_CONFIG, connection_timeout=5)
    try:
        cur = conn.cursor(dictionary=True)

        def query(sql, values=(), fetch=False):
            cur.execute(sql, values)
            return cur.fetchall() if fetch else cur.rowcount

        if lock:
            acquired = query("SELECT GET_LOCK(%s, 5) AS acquired", (lock,), True)
            if acquired[0]["acquired"] != 1:
                raise mysql.connector.Error("Another save is in progress. Please retry.")
        result = action(query)
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def run_query(sql, values=(), fetch=False):
    return transaction(lambda query: query(sql, values, fetch))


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
    # Serialize first-run windows, including those on different computers.
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor()
        cur.execute("SELECT GET_LOCK('payroll_tracker.first_admin', 5)")
        if cur.fetchone()[0] != 1:
            raise mysql.connector.Error("Account setup is busy. Please retry.")
        cur.execute("SELECT user_id FROM users LIMIT 1")
        if cur.fetchone():
            messagebox.showwarning("Setup complete", "An account already exists. Please log in.")
            return False
        cur.execute(
            "INSERT INTO users (username, password_hash, role) "
            "VALUES (%s, %s, 'Admin')",
            (username, hash_password(password)),
        )
        conn.commit()
    finally:
        conn.close()  # Closing the dedicated connection releases the named lock.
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


def require_access(user, admin_only=False):
    allowed = ("Admin",) if admin_only else ("Admin", "HR Staff")
    if user and user.get("role") in allowed:
        rows = run_query(
            "SELECT role FROM users WHERE user_id = %s", (user["user_id"],), True
        )
        if rows and rows[0]["role"] == user["role"]:
            return
    raise mysql.connector.Error("Access denied. Please sign in with an authorized account.")


def provision_account(user, username, password, role):
    require_access(user, admin_only=True)
    username = username.strip()
    if role not in ("HR Staff", "Admin"):
        raise ValueError("Choose HR Staff or Admin.")
    if not 3 <= len(username) <= 50 or len(password) <= MIN_PASSWORD_LEN:
        raise ValueError("Use 3-50 characters for the username and at least 9 for the password.")
    run_query(
        "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
        (username, hash_password(password), role),
    )


def show_dashboard(app, user):
    import dashboard

    def authorized_query(sql, values=(), fetch=False):
        require_access(user, admin_only=sql.lstrip().upper().startswith("DELETE"))
        return run_query(sql, values, fetch)

    def authorized_transaction(action, lock=None, admin_only=False):
        require_access(user, admin_only)
        return transaction(action, lock)

    authorized_query.transaction = authorized_transaction

    def manage_accounts():
        try:
            require_access(user, admin_only=True)
        except mysql.connector.Error as e:
            messagebox.showerror("Access denied", str(e))
            return
        show_register(app, user)

    dashboard.open_dashboard(
        app, user, authorized_query, lambda: show_login(app), manage_accounts
    )


def show_register(app, user):
    for widget in app.winfo_children():
        widget.destroy()
    app.geometry("500x440")

    def entry(text, hidden=""):
        box = ctk.CTkEntry(app, placeholder_text=text, show=hidden, width=320)
        box.pack(pady=5)
        return box

    def back():
        show_dashboard(app, user)

    ctk.CTkLabel(app, text="Create staff account", font=("Arial", 20, "bold")).pack(
        pady=15
    )
    ctk.CTkLabel(app, text="Admin access only  |  Choose a role for the new account").pack(pady=4)
    name = entry("New username")
    password = entry("New password (more than 8 characters)", "*")
    role = ctk.CTkOptionMenu(app, values=["HR Staff", "Admin"], width=320)
    role.pack(pady=5)
    role.set("HR Staff")

    def save():
        try:
            provision_account(user, name.get(), password.get(), role.get())
        except ValueError as e:
            messagebox.showwarning("Check input", str(e))
            return
        except mysql.connector.IntegrityError:
            messagebox.showwarning("Duplicate", "Username already exists.")
            return
        except mysql.connector.Error as e:
            messagebox.showerror("Database error", str(e))
            return
        messagebox.showinfo("Saved", "Account created. The new user can now sign in.")
        back()

    ctk.CTkButton(app, text="Create account", width=320, command=save).pack(pady=8)
    ctk.CTkButton(app, text="Back to dashboard", fg_color="transparent", text_color="#22568a", width=320, command=back).pack()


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
                if create_admin(username, password) or run_query("SELECT user_id FROM users LIMIT 1", fetch=True):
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