import os
import re
import ssl
import sqlite3
import secrets
import smtplib

from datetime import date, datetime
from functools import wraps
from email.message import EmailMessage

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, jsonify, flash
)
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY"
) or secrets.token_hex(32)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("FLASK_COOKIE_SECURE") == "1"
)

DATABASE = os.environ.get("DATABASE_PATH", "parksmart.db")

# Email configuration is read from environment variables.
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = os.environ.get("SMTP_PORT", "587")
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD")
SUPPORT_EMAIL = os.environ.get(
    "SUPPORT_EMAIL", "gumatammoulidhar123@gmail.com"
)


# ==========================================
# EMAIL HELPERS
# ==========================================

def send_email(subject, body, reply_to=None):
    """Send an email using the configured SMTP account."""
    try:
        port = int(os.environ.get("SMTP_PORT", "465"))
        smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
        smtp_user = os.environ.get("SMTP_USER")
        smtp_password = os.environ.get("SMTP_PASSWORD")
        recipient = os.environ.get(
            "SUPPORT_EMAIL", "gumatammoulidhar123@gmail.com"
        )

        if not all([smtp_host, smtp_user, smtp_password, recipient]):
            app.logger.error(
                "Email not sent: SMTP_HOST, SMTP_USER, SMTP_PASSWORD "
                "or SUPPORT_EMAIL is missing."
            )
            return False

        email_message = EmailMessage()
        email_message["Subject"] = subject
        email_message["From"] = smtp_user
        email_message["To"] = recipient

        if reply_to:
            email_message["Reply-To"] = reply_to

        email_message.set_content(body)

        if port == 465:
            # Gmail implicit TLS on port 465.
            with smtplib.SMTP_SSL(
                smtp_host,
                port,
                timeout=20,
                context=ssl.create_default_context()
            ) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(email_message)
        else:
            # STARTTLS on port 587 (or another configured SMTP port).
            with smtplib.SMTP(smtp_host, port, timeout=20) as server:
                server.ehlo()
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(email_message)

        app.logger.info("Email sent successfully: %s", subject)
        return True

    except (smtplib.SMTPException, OSError, ValueError):
        app.logger.exception("ParkSmart email could not be sent.")
        return False


def send_contact_email(name, email, subject, message):
    """Send a message submitted through the Contact Us form."""
    body = (
        "New message from the ParkSmart Contact Us form.\n\n"
        f"Name: {name}\n"
        f"Email: {email}\n"
        f"Subject: {subject}\n\n"
        f"Message:\n{message}\n"
    )
    return send_email(
        subject=f"ParkSmart Contact: {subject}",
        body=body,
        reply_to=email
    )


def send_login_notification(user_name, user_email):
    """Notify the site owner after a successful user login."""
    login_time = datetime.now().astimezone().strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )
    body = (
        "A user successfully logged in to ParkSmart.\n\n"
        f"Username: {user_name}\n"
        f"User email: {user_email}\n"
        f"Login time: {login_time}\n\n"
        "This is an automated notification. No password is included."
    )

    # Email failure must not prevent the user from logging in.
    send_email(
        subject="ParkSmart - Successful User Login",
        body=body
    )


ADMIN_USERNAME = os.environ.get(
    "PARKSMART_ADMIN_USERNAME", "admin"
)
ADMIN_PASSWORD = os.environ.get(
    "PARKSMART_ADMIN_PASSWORD", "ChangeThisPassword123!"
)

PARKING_AREAS = [
    {
        "id": 1,
        "name": "City Center Parking",
        "location": "City Center",
        "total_slots": 20,
        "available_slots": 12
    },
    {
        "id": 2,
        "name": "Bus Stand Parking",
        "location": "Near Bus Stand",
        "total_slots": 15,
        "available_slots": 5
    },
    {
        "id": 3,
        "name": "Shopping Mall Parking",
        "location": "Shopping Mall",
        "total_slots": 30,
        "available_slots": 0
    }
]


# ==========================================
# DATABASE
# ==========================================

def get_db_connection():
    conn = sqlite3.connect(DATABASE, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def generate_booking_id(conn):
    while True:
        booking_id = (
            f"PS-{date.today().strftime('%Y%m%d')}-"
            f"{secrets.token_hex(3).upper()}"
        )
        existing = conn.execute(
            "SELECT 1 FROM bookings WHERE booking_id = ?",
            (booking_id,)
        ).fetchone()
        if existing is None:
            return booking_id


def init_db():
    with get_db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id TEXT UNIQUE,
                name TEXT NOT NULL,
                vehicle TEXT NOT NULL,
                location TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                booking_time TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(bookings)"
            ).fetchall()
        }

        # Migrate older databases without deleting existing records.
        if "booking_id" not in columns:
            conn.execute(
                "ALTER TABLE bookings ADD COLUMN booking_id TEXT"
            )

        if "user_id" not in columns:
            conn.execute(
                "ALTER TABLE bookings ADD COLUMN user_id INTEGER"
            )

        if "status" not in columns:
            conn.execute("""
                ALTER TABLE bookings
                ADD COLUMN status TEXT NOT NULL
                DEFAULT 'Confirmed'
            """)

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_bookings_booking_id
            ON bookings (booking_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_bookings_user_id
            ON bookings (user_id)
        """)

        old_bookings = conn.execute("""
            SELECT id FROM bookings
            WHERE booking_id IS NULL OR booking_id = ''
        """).fetchall()

        for row in old_bookings:
            conn.execute("""
                UPDATE bookings SET booking_id = ?
                WHERE id = ?
            """, (generate_booking_id(conn), row["id"]))


# ==========================================
# AUTHENTICATION HELPERS
# ==========================================

def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None

    with get_db_connection() as conn:
        return conn.execute("""
            SELECT id, name, email
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()


def login_required(view_function):
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))

        if get_current_user() is None:
            session.clear()
            return redirect(url_for("login"))

        return view_function(*args, **kwargs)
    return wrapped_view


def admin_required(view_function):
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view_function(*args, **kwargs)
    return wrapped_view


@app.context_processor
def inject_user_details():
    return {
        "current_user": get_current_user(),
        "is_admin": bool(session.get("is_admin"))
    }


# ==========================================
# REGISTRATION
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("home"))

    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            error = "Please fill in all fields."
        elif len(name) > 100:
            error = "Name must be 100 characters or fewer."
        elif len(email) > 254 or not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", email
        ):
            error = "Please enter a valid email address."
        elif len(password) < 8:
            error = "Password must contain at least 8 characters."
        elif len(password) > 128:
            error = "Password is too long."
        elif password != confirm_password:
            error = "Passwords do not match."
        else:
            password_hash = generate_password_hash(password)
            try:
                with get_db_connection() as conn:
                    conn.execute("""
                        INSERT INTO users (name, email, password_hash)
                        VALUES (?, ?, ?)
                    """, (name, email, password_hash))
                return redirect(url_for("login", registered="1"))
            except sqlite3.IntegrityError:
                error = "An account with this email already exists."
            except sqlite3.Error:
                app.logger.exception("Registration failed")
                error = "Could not create your account. Please try again."

    return render_template("register.html", error=error)


# ==========================================
# LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("home"))

    error = None
    registered = request.args.get("registered") == "1"

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with get_db_connection() as conn:
            user = conn.execute("""
                SELECT id, name, email, password_hash
                FROM users WHERE email = ?
            """, (email,)).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]

            # Send notification only after successful authentication.
            # A mail failure is logged but does not block login.
            send_login_notification(user["name"], user["email"])

            return redirect(url_for("home"))

        error = "Invalid email or password."

    return render_template(
        "login.html", error=error, registered=registered
    )


# ==========================================
# LOGOUT
# ==========================================

@app.route("/logout", methods=["POST", "GET"])
def logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)
    return redirect(url_for("home"))


# ==========================================
# HOME AND PARKING AVAILABILITY
# ==========================================

@app.route("/")
def home():
    selected_date = request.args.get(
        "booking_date", date.today().isoformat()
    )
    selected_time = request.args.get("booking_time", "10:00")

    try:
        parsed_date = datetime.strptime(
            selected_date, "%Y-%m-%d"
        ).date()
        datetime.strptime(selected_time, "%H:%M")
        if parsed_date < date.today():
            raise ValueError
    except ValueError:
        selected_date = date.today().isoformat()
        selected_time = "10:00"

    parking_areas = []

    with get_db_connection() as conn:
        for area in PARKING_AREAS:
            booked_count = conn.execute("""
                SELECT COUNT(*) FROM bookings
                WHERE TRIM(location) = TRIM(?)
                  AND booking_date = ?
                  AND booking_time = ?
                  AND status != 'Cancelled'
            """, (
                area["location"], selected_date, selected_time
            )).fetchone()[0]

            parking_areas.append({
                **area,
                "available_slots": max(
                    0, area["total_slots"] - booked_count
                )
            })

    return render_template(
        "index.html",
        parking_areas=parking_areas,
        selected_date=selected_date,
        selected_time=selected_time
    )


# ==========================================
# LIVE PARKING AVAILABILITY API
# ==========================================

@app.route("/api/parking-availability")
def parking_availability_api():
    selected_date = request.args.get(
        "booking_date", date.today().isoformat()
    )
    selected_time = request.args.get("booking_time", "10:00")

    try:
        parsed_date = datetime.strptime(
            selected_date, "%Y-%m-%d"
        ).date()
        datetime.strptime(selected_time, "%H:%M")

        if parsed_date < date.today():
            raise ValueError

    except ValueError:
        return jsonify({
            "error": "Please select a valid date and time."
        }), 400

    results = []

    try:
        with get_db_connection() as conn:
            for area in PARKING_AREAS:
                booked_count = conn.execute("""
                    SELECT COUNT(*)
                    FROM bookings
                    WHERE TRIM(location) = TRIM(?)
                      AND booking_date = ?
                      AND booking_time = ?
                      AND status != 'Cancelled'
                """, (
                    area["location"],
                    selected_date,
                    selected_time
                )).fetchone()[0]

                occupied_slots = min(
                    booked_count, area["total_slots"]
                )
                available_slots = (
                    area["total_slots"] - occupied_slots
                )

                results.append({
                    "id": area["id"],
                    "name": area["name"],
                    "location": area["location"],
                    "total_slots": area["total_slots"],
                    "occupied_slots": occupied_slots,
                    "available_slots": available_slots,
                    "status": (
                        "Full"
                        if available_slots == 0
                        else "Available"
                    )
                })

    except sqlite3.Error:
        app.logger.exception(
            "Could not retrieve parking availability"
        )
        return jsonify({
            "error": "Could not load parking availability."
        }), 500

    response = jsonify({
        "booking_date": selected_date,
        "booking_time": selected_time,
        "parking_areas": results
    })
    response.headers["Cache-Control"] = "no-store"
    return response


# ==========================================
# CREATE BOOKING
# ==========================================

@app.route("/bookings", methods=["GET", "POST"])
def bookings():
    if request.method == "POST":
        user = get_current_user()

        if user is None:
            session.pop("user_id", None)
            return redirect(url_for("login"))

        name = request.form.get("name", "").strip()
        vehicle = request.form.get("vehicle", "").strip()
        location = request.form.get("location", "").strip()
        booking_date = request.form.get("booking_date", "")
        booking_time = request.form.get("booking_time", "")

        if not all([
            name, vehicle, location, booking_date, booking_time
        ]):
            return "Please fill in all booking fields.", 400

        try:
            selected_day = datetime.strptime(
                booking_date, "%Y-%m-%d"
            ).date()
            datetime.strptime(booking_time, "%H:%M")
            if selected_day < date.today():
                return "Please select today or a future date.", 400
        except ValueError:
            return "Please select a valid date and time.", 400

        area = next(
            (item for item in PARKING_AREAS
             if item["location"] == location),
            None
        )
        if area is None:
            return "Please select a valid parking location.", 400
        if vehicle not in ("Car", "Bike"):
            return "Please select a valid vehicle type.", 400

        try:
            with get_db_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")

                booked_count = conn.execute("""
                    SELECT COUNT(*) FROM bookings
                    WHERE TRIM(location) = TRIM(?)
                      AND booking_date = ?
                      AND booking_time = ?
                      AND status != 'Cancelled'
                """, (
                    location, booking_date, booking_time
                )).fetchone()[0]

                if booked_count >= area["total_slots"]:
                    return (
                        "Sorry, this parking area is full "
                        "for the selected date and time.",
                        409
                    )

                booking_reference = generate_booking_id(conn)
                conn.execute("""
                    INSERT INTO bookings (
                        booking_id, user_id, name, vehicle,
                        location, booking_date, booking_time
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    booking_reference, user["id"], name, vehicle,
                    location, booking_date, booking_time
                ))

        except sqlite3.Error:
            app.logger.exception("Could not save booking")
            return "A database error occurred. Please try again.", 500

        return redirect(url_for("my_bookings"))

    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))
    if session.get("user_id"):
        return redirect(url_for("my_bookings"))
    return redirect(url_for("login"))


# ==========================================
# MY BOOKINGS
# ==========================================

@app.route("/my-bookings")
@login_required
def my_bookings():
    user_id = session["user_id"]

    with get_db_connection() as conn:
        records = conn.execute("""
            SELECT id, booking_id, name, vehicle, location,
                   booking_date, booking_time, status
            FROM bookings
            WHERE user_id = ?
            ORDER BY booking_date DESC, booking_time DESC, id DESC
        """, (user_id,)).fetchall()

    return render_template("bookings.html", bookings=records)


# ==========================================
# CANCEL BOOKING — POST ONLY, OWNER ONLY
# ==========================================

@app.route("/cancel-booking/<int:booking_id>", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    user_id = session["user_id"]

    try:
        with get_db_connection() as conn:
            cursor = conn.execute("""
                UPDATE bookings
                SET status = 'Cancelled'
                WHERE id = ?
                  AND user_id = ?
                  AND status != 'Cancelled'
            """, (booking_id, user_id))

            if cursor.rowcount == 0:
                record = conn.execute("""
                    SELECT status FROM bookings
                    WHERE id = ? AND user_id = ?
                """, (booking_id, user_id)).fetchone()

                if record is None:
                    return (
                        "Booking not found or you do not have permission "
                        "to cancel it.",
                        404
                    )

    except sqlite3.Error:
        app.logger.exception("Booking cancellation failed")
        return "Could not cancel this booking. Please try again.", 500

    return redirect(url_for("my_bookings"))


# ==========================================
# ADMIN LOGIN
# ==========================================

@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if (
            secrets.compare_digest(username, ADMIN_USERNAME)
            and secrets.compare_digest(password, ADMIN_PASSWORD)
        ):
            session.clear()
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))

        return render_template(
            "admin_login.html",
            error="Invalid username or password."
        ), 401

    return render_template("admin_login.html")


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    today = date.today().isoformat()
    selected_date = request.args.get("booking_date", today)
    selected_time = request.args.get("booking_time", "10:00")

    try:
        datetime.strptime(selected_date, "%Y-%m-%d")
        datetime.strptime(selected_time, "%H:%M")
    except ValueError:
        selected_date = today
        selected_time = "10:00"

    parking_areas = []

    with get_db_connection() as conn:
        total_bookings = conn.execute(
            "SELECT COUNT(*) FROM bookings"
        ).fetchone()[0]

        todays_bookings = conn.execute("""
            SELECT COUNT(*) FROM bookings
            WHERE booking_date = ?
        """, (today,)).fetchone()[0]

        recent_bookings = conn.execute("""
            SELECT b.*, u.email AS user_email
            FROM bookings b
            LEFT JOIN users u ON u.id = b.user_id
            ORDER BY b.id DESC LIMIT 10
        """).fetchall()

        for area in PARKING_AREAS:
            total_slots = area["total_slots"]

            occupied_slots = conn.execute("""
                SELECT COUNT(*) FROM bookings
                WHERE TRIM(location) = TRIM(?)
                  AND booking_date = ?
                  AND booking_time = ?
                  AND status != 'Cancelled'
            """, (
                area["location"], selected_date, selected_time
            )).fetchone()[0]

            occupied_slots = min(occupied_slots, total_slots)

            parking_areas.append({
                **area,
                "occupied_slots": occupied_slots,
                "available_slots": total_slots - occupied_slots,
                "occupancy_percent": (
                    round(occupied_slots / total_slots * 100)
                    if total_slots else 0
                )
            })

    return render_template(
        "admin_dashboard.html",
        total_bookings=total_bookings,
        todays_bookings=todays_bookings,
        total_areas=len(PARKING_AREAS),
        parking_areas=parking_areas,
        today_display=date.today().strftime("%d %b %Y"),
        selected_date=selected_date,
        selected_time=selected_time,
        bookings=recent_bookings
    )


# ==========================================
# ADMIN LOGOUT
# ==========================================

@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin_login"))


# ==========================================
# PARKING MAP
# ==========================================

@app.route("/parking-map")
def parking_map():
    return render_template(
        "parking_map.html",
        parking_areas=PARKING_AREAS
    )


# ==========================================
# CONTACT US
# ==========================================

@app.route("/contact", methods=["GET", "POST"])
def contact():
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not all([name, email, subject, message]):
            error = "Please complete all fields."

        elif len(name) > 100:
            error = "Name must be 100 characters or fewer."

        elif len(email) > 254 or not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", email
        ):
            error = "Please enter a valid email address."

        elif len(subject) > 150:
            error = "Subject must be 150 characters or fewer."

        elif len(message) > 5000:
            error = "Message must be 5000 characters or fewer."

        else:
            sent = send_contact_email(
                name, email, subject, message
            )

            if sent:
                flash(
                    "Your message has been sent successfully!",
                    "success"
                )
                return redirect(url_for("contact"))

            error = (
                "We could not send your message. "
                "Please try again later."
            )

    return render_template("contact.html", error=error)


# Initialize tables and safely migrate older databases.
init_db()


if __name__ == "__main__":
    app.run(debug=True)
