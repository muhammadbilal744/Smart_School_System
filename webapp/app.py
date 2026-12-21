# app.py - Flask application (students, attendance, fees, exams, marks, results, audit log)
import csv
import hmac
import io
import math
import os
import re
import secrets
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

import psycopg2
from psycopg2 import errors
from flask import (Flask, Response, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import check_password_hash, generate_password_hash

from database import query_all, query_one, run_in_transaction   # (also loads the .env file)

app = Flask(__name__)

# The secret key signs the login cookie. It must be set in .env (a long random text).
# There is no fallback value on purpose: a known key would let anyone forge a login cookie.
_secret = os.getenv("SECRET_KEY", "").strip()
if not _secret or _secret == "put_a_long_random_text_here":
    raise RuntimeError(
        "SECRET_KEY is missing. Copy .env.example to .env and set SECRET_KEY to a long random text.\n"
        "You can make one with:  python -c \"import secrets; print(secrets.token_hex(32))\""
    )
app.secret_key = _secret

# Safer login cookie
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,                 # JavaScript cannot read the cookie
    SESSION_COOKIE_SAMESITE="Lax",                # the browser does not send it on cross-site POSTs
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE") == "1",   # set COOKIE_SECURE=1 when the site uses https
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)


# ------------------------------------------------------------
# CSRF protection
# Every POST form carries a hidden random token that is also kept in the session.
# A page on another website cannot read the token, so it cannot send a valid POST.
# ------------------------------------------------------------
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token      # templates call {{ csrf_token() }}


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not hmac.compare_digest(sent.encode(), expected.encode()):
            abort(400, description="Invalid or missing security token. Reload the page and try again.")


# ------------------------------------------------------------
# Login attempt limit
# After 5 wrong passwords the login is blocked for 5 minutes. The counter is kept in the
# memory of the running app (one counter per computer address and username), so it needs
# no database table. It starts again from zero when the app restarts.
# ------------------------------------------------------------
LOGIN_MAX_FAILS = 5          # wrong passwords allowed
LOGIN_LOCK_SECONDS = 300     # 5 minutes of waiting after that
LOGIN_FORGET_SECONDS = 900   # old mistakes are forgotten after 15 quiet minutes
_login_failures = {}         # key -> {"count": n, "last": time, "locked_until": time}


def login_wait_seconds(key):
    """How many seconds this key must still wait (0 means it may try)."""
    record = _login_failures.get(key)
    if record and record["locked_until"] > time.time():
        return math.ceil(record["locked_until"] - time.time())
    return 0


def register_failed_login(key):
    """Count one wrong password. Returns the seconds to wait (0 if not blocked yet)."""
    now = time.time()
    if len(_login_failures) > 1000:            # keep the memory small
        for k in [k for k, r in _login_failures.items() if now - r["last"] > LOGIN_FORGET_SECONDS]:
            del _login_failures[k]
    record = _login_failures.get(key)
    if record is None or now - record["last"] > LOGIN_FORGET_SECONDS or 0 < record["locked_until"] <= now:
        record = {"count": 0, "last": now, "locked_until": 0}
    record["count"] += 1
    record["last"] = now
    if record["count"] >= LOGIN_MAX_FAILS:
        record["locked_until"] = now + LOGIN_LOCK_SECONDS
    _login_failures[key] = record
    return login_wait_seconds(key)


def too_many_attempts_text(seconds):
    minutes = max(1, -(-seconds // 60))        # round up to whole minutes
    return f"Too many wrong attempts. Please wait {minutes} minute(s) and try again."

GENDERS = ["Male", "Female", "Other"]
STATUSES = ["Active", "Withdrawn", "Transferred"]
PAYMENT_METHODS = [("Cash", "Cash"), ("Bank_Transfer", "Bank transfer"), ("Cheque", "Cheque")]


class PromotionError(Exception):
    pass


# ------------------------------------------------------------
# Small helpers
# ------------------------------------------------------------
def role_required(*roles):
    """Put this above a route. Only the listed roles may open it."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            # check the account on every page, so "deactivate" works at once and not after 8 hours
            account = query_one("SELECT is_active FROM app_user WHERE user_id = %s",
                                (session["user_id"],))
            if account is None or not account["is_active"]:
                session.clear()
                flash("This account is deactivated. Please contact the administrator.")
                return redirect(url_for("login"))
            if session["role"] not in roles:
                return "You do not have permission to open this page.", 403
            return view(*args, **kwargs)
        return wrapped
    return decorator


def clean(value):
    """Trim spaces. An empty text becomes None (NULL in the database)."""
    value = (value or "").strip()
    return value or None


def csv_response(filename, rows):
    """Build a UTF-8 CSV download safe to open in spreadsheet applications."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    for row in rows:
        safe_row = []
        for value in row:
            text = "" if value is None else str(value)
            if text.startswith(("=", "+", "-", "@")):
                text = "'" + text
            safe_row.append(text)
        writer.writerow(safe_row)
    response = Response("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def current_session_id():
    """The academic session that includes today, or else the latest one."""
    row = query_one("""
        SELECT session_id FROM academic_session
        ORDER BY (CURRENT_DATE BETWEEN start_date AND end_date) DESC, start_date DESC
        LIMIT 1
    """)
    return row["session_id"] if row else None


def section_choices():
    return query_all("""
        SELECT sec.section_id, cl.name AS class_name, sec.name AS section_name
        FROM section sec
        JOIN class cl ON cl.class_id = sec.class_id
        ORDER BY cl.name, sec.name
    """)


# ------------------------------------------------------------
# Pagination: long lists are shown 25 rows per page (?page=2 ...)
# The database does the work (LIMIT and OFFSET), so the page stays fast with thousands of rows.
# ------------------------------------------------------------
PER_PAGE = 25


def make_pager(total):
    """Read ?page= from the address and work out which rows this page needs."""
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1
    pages = max(1, -(-total // PER_PAGE))          # round up
    page = min(max(page, 1), pages)                # keep the page number inside 1..pages
    # the other filters (q, status, month) are kept in the Previous and Next links
    args = {k: v for k, v in request.args.items() if k != "page" and v}
    return {"page": page, "pages": pages, "total": total, "args": args,
            "limit": PER_PAGE, "offset": (page - 1) * PER_PAGE}


# ------------------------------------------------------------
# Login and logout (FR-01.1, FR-01.5, BR-09)
# ------------------------------------------------------------
@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        key = (request.remote_addr, username.lower())

        wait = login_wait_seconds(key)
        if wait:
            # blocked: the password is not even checked
            return render_template("login.html", error=too_many_attempts_text(wait))

        user = query_one(
            """SELECT user_id, username, password_hash, role, teacher_id, is_active
               FROM app_user WHERE username = %s""",
            (username,),
        )

        # same message for "no such user" and "wrong password", so nobody can guess usernames
        if user is None or not check_password_hash(user["password_hash"], password):
            wait = register_failed_login(key)
            error = too_many_attempts_text(wait) if wait else "Wrong username or password."
        elif not user["is_active"]:
            error = "This account is deactivated. Please contact the administrator."
        else:
            _login_failures.pop(key, None)       # a correct login clears the counter
            session.clear()
            session.permanent = True
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["teacher_id"] = user["teacher_id"]
            return redirect(url_for("dashboard"))

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/account/password", methods=["GET", "POST"])
@role_required("admin", "teacher")
def change_password():
    """Every user (admin or teacher) can change his or her own password."""
    error = None
    if request.method == "POST":
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        key = ("password", session["user_id"])

        wait = login_wait_seconds(key)
        user = query_one("SELECT password_hash FROM app_user WHERE user_id = %s", (session["user_id"],))
        if wait:
            error = too_many_attempts_text(wait)
        elif user is None or not check_password_hash(user["password_hash"], current):
            wait = register_failed_login(key)
            error = too_many_attempts_text(wait) if wait else "The current password is wrong."
        elif len(new) < MIN_PASSWORD:
            error = f"The new password must be at least {MIN_PASSWORD} characters."
        elif new != confirm:
            error = "The two new passwords do not match."
        elif new == current:
            error = "The new password must be different from the current one."
        else:
            run_in_transaction(
                lambda cur: cur.execute("UPDATE app_user SET password_hash = %s WHERE user_id = %s",
                                        (generate_password_hash(new), session["user_id"])),
                user_id=session["user_id"],
            )
            _login_failures.pop(key, None)
            flash("Your password was changed.")
            return redirect(url_for("dashboard"))

    return render_template("change_password.html", error=error)


# ------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------
@app.route("/dashboard")
@role_required("admin", "teacher")
def dashboard():
    counts = query_one("""
        SELECT (SELECT count(*) FROM student) AS students,
               (SELECT count(*) FROM teacher) AS teachers,
               (SELECT count(*) FROM section) AS sections
    """)
    return render_template("dashboard.html", counts=counts)


# ------------------------------------------------------------
# Students: list and search (FR-03.5), add (FR-03.1), edit (FR-03.4)
# ------------------------------------------------------------
@app.route("/students")
@role_required("admin", "teacher")
def students():
    q = (request.args.get("q") or "").strip()

    conditions = []
    params = []                      # the order of params must match the order of conditions
    if q:
        conditions.append("(s.name ILIKE %s OR s.admission_no ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    # only the current academic session, so a student never appears twice after promotion
    session_id = current_session_id()
    if session_id:
        conditions.append("e.session_id = %s")
        params.append(session_id)
    if session["role"] == "teacher":
        # a teacher sees only the students of the sections assigned to him or her (BR-08)
        conditions.append("""EXISTS (SELECT 1 FROM teaching_assignment ta
                                     WHERE ta.teacher_id = %s
                                       AND ta.section_id = e.section_id
                                       AND ta.session_id = e.session_id)""")
        params.append(session["teacher_id"])

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    total = query_one(
        "SELECT COUNT(*) AS n FROM student s JOIN enrollment e ON e.student_id = s.student_id" + where,
        params,
    )["n"]
    pager = make_pager(total)

    rows = query_all(
        """SELECT s.student_id, s.admission_no, s.name, s.status,
                  cl.name AS class_name, sec.name AS section_name, e.roll_no
           FROM student s
           JOIN enrollment e ON e.student_id = s.student_id
           JOIN section sec  ON sec.section_id = e.section_id
           JOIN class cl     ON cl.class_id = sec.class_id"""
        + where + " ORDER BY cl.name, sec.name, e.roll_no, s.student_id LIMIT %s OFFSET %s",
        params + [pager["limit"], pager["offset"]],
    )
    return render_template("students.html", students=rows, q=q, pager=pager)


@app.route("/students/export")
@role_required("admin", "teacher")
def students_export():
    q = (request.args.get("q") or "").strip()
    conditions = []
    params = []
    if q:
        conditions.append("(s.name ILIKE %s OR s.admission_no ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    session_id = current_session_id()
    if session_id:
        conditions.append("e.session_id = %s")
        params.append(session_id)
    if session["role"] == "teacher":
        conditions.append("""EXISTS (SELECT 1 FROM teaching_assignment ta
                                     WHERE ta.teacher_id = %s
                                       AND ta.section_id = e.section_id
                                       AND ta.session_id = e.session_id)""")
        params.append(session["teacher_id"])
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    rows = query_all(
        """SELECT s.admission_no, s.name, cl.name AS class_name, sec.name AS section_name,
                  e.roll_no, s.status
           FROM student s
           JOIN enrollment e ON e.student_id = s.student_id
           JOIN section sec ON sec.section_id = e.section_id
           JOIN class cl ON cl.class_id = sec.class_id"""
        + where + " ORDER BY cl.name, sec.name, e.roll_no, s.student_id",
        params,
    )
    return csv_response("students.csv", [
        ["Admission No", "Name", "Class", "Section", "Roll No", "Status"],
        *[[r["admission_no"], r["name"], r["class_name"], r["section_name"],
           r["roll_no"], r["status"]] for r in rows],
    ])


@app.route("/students/add", methods=["GET", "POST"])
@role_required("admin")
def add_student():
    error = None
    values = {}
    if request.method == "POST":
        values = request.form
        admission_no = (values.get("admission_no") or "").strip()
        name = (values.get("name") or "").strip()
        section_id = (values.get("section_id") or "").strip()
        gender = clean(values.get("gender"))
        session_id = current_session_id()

        if not admission_no or not name or not section_id.isdigit():
            error = "Admission number, name and section are required."
        elif gender and gender not in GENDERS:
            error = "Please choose a valid gender."
        elif session_id is None:
            error = "There is no academic session yet. Create one first."
        else:
            def work(cur):
                # step 1: the student
                cur.execute(
                    """INSERT INTO student (admission_no, name, father_name, dob, gender,
                                            guardian_name, guardian_phone, address, admission_date)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       RETURNING student_id""",
                    (admission_no, name, clean(values.get("father_name")), clean(values.get("dob")),
                     gender, clean(values.get("guardian_name")), clean(values.get("guardian_phone")),
                     clean(values.get("address")), clean(values.get("admission_date"))),
                )
                student_id = cur.fetchone()["student_id"]
                # step 2: the next free roll number in that section
                cur.execute(
                    """SELECT COALESCE(MAX(roll_no), 0) + 1 AS next_roll
                       FROM enrollment WHERE section_id = %s AND session_id = %s""",
                    (int(section_id), session_id),
                )
                roll_no = cur.fetchone()["next_roll"]
                # step 3: enroll the student in the section
                cur.execute(
                    """INSERT INTO enrollment (student_id, section_id, session_id, roll_no)
                       VALUES (%s, %s, %s, %s)""",
                    (student_id, int(section_id), session_id, roll_no),
                )
                return roll_no

            try:
                roll_no = run_in_transaction(work, user_id=session["user_id"])
                flash(f"Student {name} was added with roll number {roll_no}.")
                return redirect(url_for("students"))
            except errors.UniqueViolation as e:
                if "admission_no" in (e.diag.constraint_name or ""):
                    error = "This admission number is already used by another student."
                else:
                    error = "Could not give a roll number. Please try again."
            except errors.ForeignKeyViolation:
                error = "The selected section does not exist."
            except psycopg2.DataError:
                error = "Please check the dates and the other values."

    return render_template("student_form.html", mode="add", error=error, v=values,
                           sections=section_choices(), genders=GENDERS, statuses=STATUSES)


@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_student(student_id):
    student = query_one("SELECT * FROM student WHERE student_id = %s", (student_id,))
    if student is None:
        abort(404)

    error = None
    values = student
    if request.method == "POST":
        values = request.form
        name = (values.get("name") or "").strip()
        gender = clean(values.get("gender"))
        status = values.get("status")

        if not name:
            error = "Name is required."
        elif gender and gender not in GENDERS:
            error = "Please choose a valid gender."
        elif status not in STATUSES:
            error = "Please choose a valid status."
        else:
            def work(cur):
                cur.execute(
                    """UPDATE student
                       SET name = %s, father_name = %s, dob = %s, gender = %s,
                           guardian_name = %s, guardian_phone = %s, address = %s, status = %s
                       WHERE student_id = %s""",
                    (name, clean(values.get("father_name")), clean(values.get("dob")), gender,
                     clean(values.get("guardian_name")), clean(values.get("guardian_phone")),
                     clean(values.get("address")), status, student_id),
                )

            try:
                run_in_transaction(work, user_id=session["user_id"])
                flash(f"Student {name} was updated.")
                return redirect(url_for("students"))
            except psycopg2.DataError:
                error = "Please check the dates and the other values."

    return render_template("student_form.html", mode="edit", error=error, v=values,
                           student=student, sections=[], genders=GENDERS, statuses=STATUSES)


# ------------------------------------------------------------
# Teachers and their logins (admin only)
# ------------------------------------------------------------
TEACHER_STATUSES = ("Active", "Resigned")
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")
MIN_PASSWORD = 8


def check_login_fields(username, password):
    """Return an error text, or None when the username and password are acceptable."""
    if not USERNAME_RE.match(username):
        return "Username must be 3 to 50 letters, digits, dot, dash or underscore."
    if len(password) < MIN_PASSWORD:
        return f"Password must be at least {MIN_PASSWORD} characters."
    return None


@app.route("/teachers")
@role_required("admin")
def teachers():
    rows = query_all(
        """SELECT t.teacher_id, t.name, t.phone, t.joining_date, t.status,
                  u.username, u.is_active,
                  (SELECT COUNT(*) FROM teaching_assignment ta
                   WHERE ta.teacher_id = t.teacher_id) AS assignments
           FROM teacher t
           LEFT JOIN app_user u ON u.teacher_id = t.teacher_id
           ORDER BY t.status, t.name, t.teacher_id"""
    )
    return render_template("teachers.html", teachers=rows)


@app.route("/teachers/add", methods=["GET", "POST"])
@role_required("admin")
def add_teacher():
    error = None
    values = {}
    if request.method == "POST":
        values = request.form
        name = (values.get("name") or "").strip()
        username = (values.get("username") or "").strip()
        password = values.get("password") or ""

        if not name:
            error = "Teacher name is required."
        elif username or password:                 # a login was asked for
            error = check_login_fields(username, password)

        if error is None:
            def work(cur):
                cur.execute(
                    """INSERT INTO teacher (name, phone, joining_date)
                       VALUES (%s, %s, %s) RETURNING teacher_id""",
                    (name, clean(values.get("phone")), clean(values.get("joining_date"))),
                )
                teacher_id = cur.fetchone()["teacher_id"]
                if username:
                    cur.execute(
                        """INSERT INTO app_user (username, password_hash, role, teacher_id)
                           VALUES (%s, %s, 'teacher', %s)""",
                        (username, generate_password_hash(password), teacher_id),
                    )

            try:
                run_in_transaction(work, user_id=session["user_id"])
                flash(f"Teacher {name} was added" + (f" with the login {username}." if username else "."))
                return redirect(url_for("teachers"))
            except errors.UniqueViolation:
                error = "This username is already used by another account."
            except psycopg2.DataError:
                error = "Please check the date and the other values."

    return render_template("teacher_form.html", mode="add", error=error, v=values,
                           statuses=TEACHER_STATUSES, login=None, login_active=True)


@app.route("/teachers/<int:teacher_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_teacher(teacher_id):
    teacher = query_one("SELECT * FROM teacher WHERE teacher_id = %s", (teacher_id,))
    if teacher is None:
        abort(404)
    login = query_one(
        "SELECT user_id, username, is_active FROM app_user WHERE teacher_id = %s", (teacher_id,)
    )

    error = None
    values = teacher
    login_active = bool(login and login["is_active"])
    if request.method == "POST":
        values = request.form
        name = (values.get("name") or "").strip()
        status = values.get("status")
        username = (values.get("username") or "").strip()
        password = values.get("password") or ""
        login_active = values.get("login_active") == "on"

        if not name:
            error = "Teacher name is required."
        elif status not in TEACHER_STATUSES:
            error = "Please choose a valid status."
        elif login is None and (username or password):        # create a login now
            if status != "Active":
                error = "A resigned teacher cannot get a login."
            else:
                error = check_login_fields(username, password)
        elif login is not None and password and len(password) < MIN_PASSWORD:
            error = f"Password must be at least {MIN_PASSWORD} characters."

        if error is None:
            def work(cur):
                cur.execute(
                    "UPDATE teacher SET name = %s, phone = %s, joining_date = %s, status = %s "
                    "WHERE teacher_id = %s",
                    (name, clean(values.get("phone")), clean(values.get("joining_date")),
                     status, teacher_id),
                )
                if login is not None:
                    # a resigned teacher can never log in
                    active = login_active and status == "Active"
                    if password:
                        cur.execute(
                            "UPDATE app_user SET is_active = %s, password_hash = %s WHERE user_id = %s",
                            (active, generate_password_hash(password), login["user_id"]),
                        )
                    else:
                        cur.execute("UPDATE app_user SET is_active = %s WHERE user_id = %s",
                                    (active, login["user_id"]))
                elif username:
                    cur.execute(
                        """INSERT INTO app_user (username, password_hash, role, teacher_id)
                           VALUES (%s, %s, 'teacher', %s)""",
                        (username, generate_password_hash(password), teacher_id),
                    )

            try:
                run_in_transaction(work, user_id=session["user_id"])
                flash(f"Teacher {name} was updated.")
                return redirect(url_for("teachers"))
            except errors.UniqueViolation:
                error = "This username is already used by another account."
            except psycopg2.DataError:
                error = "Please check the date and the other values."

    return render_template("teacher_form.html", mode="edit", error=error, v=values,
                           teacher=teacher, statuses=TEACHER_STATUSES,
                           login=login, login_active=login_active)


# ------------------------------------------------------------
# Setup: classes, sections, subjects and teaching assignments (admin only)
# Every change is a POST that ends with a redirect and a message (success or error).
# ------------------------------------------------------------
def setup_change(work, success, duplicate="That already exists.",
                 in_use="It is used by other records, so the database does not allow this."):
    """Run one setup change and show the result as a message.
    The database itself refuses duplicates (UNIQUE) and records that are still in use (FOREIGN KEY)."""
    try:
        run_in_transaction(work, user_id=session["user_id"])
        flash(success)
    except errors.UniqueViolation:
        flash(duplicate, "error")
    except errors.ForeignKeyViolation:
        flash(in_use, "error")
    except psycopg2.DataError:
        flash("Please check the values and try again.", "error")


@app.route("/setup")
@role_required("admin")
def setup_home():
    counts = query_one(
        """SELECT (SELECT count(*) FROM teacher) AS teachers,
                  (SELECT count(*) FROM class) AS classes,
                  (SELECT count(*) FROM section) AS sections,
                  (SELECT count(*) FROM subject) AS subjects,
                  (SELECT count(*) FROM teaching_assignment WHERE session_id = %s) AS assignments,
                  (SELECT count(*) FROM academic_session) AS sessions""",
        (current_session_id(),),
    )
    return render_template("setup.html", counts=counts)


@app.route("/setup/sessions", methods=["GET", "POST"])
@role_required("admin")
def setup_sessions():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        start_text = (request.form.get("start_date") or "").strip()
        end_text = (request.form.get("end_date") or "").strip()
        try:
            start_date = date.fromisoformat(start_text)
            end_date = date.fromisoformat(end_text)
        except ValueError:
            flash("Enter valid session start and end dates.", "error")
        else:
            if not name or len(name) > 20:
                flash("Session name is required and must be at most 20 characters.", "error")
            elif end_date <= start_date:
                flash("The session end date must be later than its start date.", "error")
            else:
                setup_change(
                    lambda cur: cur.execute(
                        "INSERT INTO academic_session (name, start_date, end_date) VALUES (%s, %s, %s)",
                        (name, start_date, end_date),
                    ),
                    f"Academic session {name} was created.",
                    duplicate="An academic session with that name already exists.",
                )
        return redirect(url_for("setup_sessions"))

    sessions = query_all(
        "SELECT session_id, name, start_date, end_date FROM academic_session ORDER BY start_date DESC, session_id DESC"
    )
    return render_template("academic_sessions.html", sessions=sessions,
                           current_session_id=current_session_id())


@app.route("/setup/promote", methods=["GET", "POST"])
@role_required("admin")
def promote_students():
    if request.method == "POST":
        fields = [request.form.get(k, "").strip() for k in (
            "source_session_id", "source_section_id", "target_session_id", "target_section_id"
        )]
        student_text_ids = request.form.getlist("student_ids")
        if not all(value.isdigit() for value in fields):
            flash("Choose a source session and section, and a later target session and section.", "error")
        elif not student_text_ids or any(not value.isdigit() for value in student_text_ids):
            flash("Select at least one active student to promote.", "error")
        elif len(set(student_text_ids)) != len(student_text_ids):
            flash("The selected student list is invalid. Reload the page and try again.", "error")
        else:
            source_session_id, source_section_id, target_session_id, target_section_id = (
                int(value) for value in fields
            )
            student_ids = [int(value) for value in student_text_ids]

            def work(cur):
                cur.execute(
                    "SELECT start_date FROM academic_session WHERE session_id = %s",
                    (source_session_id,),
                )
                source_session = cur.fetchone()
                cur.execute(
                    "SELECT start_date FROM academic_session WHERE session_id = %s",
                    (target_session_id,),
                )
                target_session = cur.fetchone()
                if (source_session is None or target_session is None
                        or target_session["start_date"] <= source_session["start_date"]):
                    raise PromotionError("The target session must start later than the source session.")

                cur.execute("SELECT section_id FROM section WHERE section_id = %s",
                            (source_section_id,))
                if cur.fetchone() is None:
                    raise PromotionError("The selected source section no longer exists.")
                cur.execute("SELECT section_id FROM section WHERE section_id = %s FOR UPDATE",
                            (target_section_id,))
                if cur.fetchone() is None:
                    raise PromotionError("The selected target section no longer exists.")

                cur.execute(
                    """SELECT e.student_id, e.roll_no
                       FROM enrollment e
                       JOIN student s ON s.student_id = e.student_id
                       WHERE e.session_id = %s AND e.section_id = %s
                         AND s.status = 'Active' AND e.student_id = ANY(%s)
                       ORDER BY e.roll_no NULLS LAST, e.student_id
                       FOR UPDATE OF s""",
                    (source_session_id, source_section_id, student_ids),
                )
                selected_students = cur.fetchall()
                if len(selected_students) != len(student_ids):
                    raise PromotionError(
                        "Only active students enrolled in the chosen source section can be promoted."
                    )

                cur.execute(
                    "SELECT student_id FROM enrollment "
                    "WHERE session_id = %s AND student_id = ANY(%s)",
                    (target_session_id, student_ids),
                )
                already_enrolled = {row["student_id"] for row in cur.fetchall()}
                cur.execute(
                    """SELECT COALESCE(MAX(roll_no), 0) + 1 AS next_roll
                       FROM enrollment WHERE section_id = %s AND session_id = %s""",
                    (target_section_id, target_session_id),
                )
                next_roll = cur.fetchone()["next_roll"]
                promoted = 0
                for student in selected_students:
                    if student["student_id"] in already_enrolled:
                        continue
                    cur.execute(
                        """INSERT INTO enrollment (student_id, section_id, session_id, roll_no)
                           VALUES (%s, %s, %s, %s)""",
                        (student["student_id"], target_section_id, target_session_id, next_roll),
                    )
                    next_roll += 1
                    promoted += 1
                return promoted, len(already_enrolled)

            try:
                promoted, skipped = run_in_transaction(work, user_id=session["user_id"])
                flash(
                    f"Promoted {promoted} student(s); skipped {skipped} already enrolled in the target session."
                )
            except PromotionError as exc:
                flash(str(exc), "error")
            except errors.UniqueViolation:
                flash(
                    "A target enrollment or roll number changed during promotion. "
                    "No students were promoted; reload and try again.",
                    "error",
                )
            except errors.ForeignKeyViolation:
                flash("A selected section or session no longer exists.", "error")
            except psycopg2.DataError:
                flash("The promotion could not be saved because one of the selected values is invalid.", "error")
        return redirect(url_for("promote_students", **{
            key: value for key, value in zip(
                ("source_session_id", "source_section_id", "target_session_id", "target_section_id"),
                fields,
            ) if value.isdigit()
        }))

    sessions = query_all(
        "SELECT session_id, name, start_date, end_date FROM academic_session ORDER BY start_date, session_id"
    )
    source_session_id = (request.args.get("source_session_id") or "").strip()
    if not source_session_id:
        current_id = current_session_id()
        source_session_id = str(current_id) if current_id is not None else ""
    source_session = next(
        (row for row in sessions if str(row["session_id"]) == source_session_id), None
    )
    source_section_id = (request.args.get("source_section_id") or "").strip()
    target_session_id = (request.args.get("target_session_id") or "").strip()
    target_section_id = (request.args.get("target_section_id") or "").strip()
    sections = section_choices()
    target_sessions = []
    students = []

    if source_session:
        target_sessions = query_all(
            """SELECT session_id, name, start_date, end_date FROM academic_session
               WHERE start_date > %s ORDER BY start_date, session_id""",
            (source_session["start_date"],),
        )
        if not any(str(row["session_id"]) == target_session_id for row in target_sessions):
            target_session_id = ""

    valid_source_section = any(str(row["section_id"]) == source_section_id for row in sections)
    valid_target_section = any(str(row["section_id"]) == target_section_id for row in sections)
    if (source_session and target_session_id and valid_source_section and valid_target_section):
        students = query_all(
            """SELECT s.student_id, s.admission_no, s.name, e.roll_no,
                      cl.name AS class_name, sec.name AS section_name,
                      EXISTS (SELECT 1 FROM enrollment target
                              WHERE target.student_id = s.student_id
                                AND target.session_id = %s) AS already_enrolled
               FROM enrollment e
               JOIN student s ON s.student_id = e.student_id
               JOIN section sec ON sec.section_id = e.section_id
               JOIN class cl ON cl.class_id = sec.class_id
               WHERE e.session_id = %s AND e.section_id = %s AND s.status = 'Active'
               ORDER BY e.roll_no NULLS LAST, s.name, s.student_id""",
            (int(target_session_id), source_session["session_id"], int(source_section_id)),
        )

    return render_template(
        "promote_students.html", sessions=sessions, source_session=source_session,
        source_session_id=source_session_id, source_section_id=source_section_id,
        target_session_id=target_session_id, target_section_id=target_section_id,
        sections=sections, target_sessions=target_sessions, students=students,
    )


# ---------- classes and sections ----------
@app.route("/setup/classes")
@role_required("admin")
def setup_classes():
    classes = query_all(
        """SELECT cl.class_id, cl.name,
                  (SELECT count(*) FROM section s WHERE s.class_id = cl.class_id) AS sections
           FROM class cl ORDER BY cl.name"""
    )
    sections = query_all(
        """SELECT sec.section_id, sec.name AS section_name, cl.name AS class_name,
                  (SELECT count(*) FROM enrollment e
                   WHERE e.section_id = sec.section_id AND e.session_id = %s) AS students
           FROM section sec JOIN class cl ON cl.class_id = sec.class_id
           ORDER BY cl.name, sec.name""",
        (current_session_id(),),
    )
    return render_template("setup_classes.html", classes=classes, sections=sections)


@app.route("/setup/classes/add", methods=["POST"])
@role_required("admin")
def add_class():
    name = (request.form.get("name") or "").strip()
    if not name or len(name) > 50:
        flash("Class name is required (up to 50 characters).", "error")
    else:
        setup_change(lambda cur: cur.execute("INSERT INTO class (name) VALUES (%s)", (name,)),
                     f"Class {name} was added.", duplicate="A class with this name already exists.")
    return redirect(url_for("setup_classes"))


@app.route("/setup/classes/<int:class_id>/delete", methods=["POST"])
@role_required("admin")
def delete_class(class_id):
    setup_change(lambda cur: cur.execute("DELETE FROM class WHERE class_id = %s", (class_id,)),
                 "Class was deleted.",
                 in_use="This class still has sections or exams, so it cannot be deleted.")
    return redirect(url_for("setup_classes"))


@app.route("/setup/sections/add", methods=["POST"])
@role_required("admin")
def add_section():
    class_id = (request.form.get("class_id") or "").strip()
    name = (request.form.get("name") or "").strip()
    if not class_id.isdigit() or not name or len(name) > 20:
        flash("Choose a class and type a section name (up to 20 characters).", "error")
    else:
        setup_change(
            lambda cur: cur.execute("INSERT INTO section (class_id, name) VALUES (%s, %s)",
                                    (int(class_id), name)),
            f"Section {name} was added.",
            duplicate="This class already has a section with that name.",
            in_use="The selected class does not exist.")
    return redirect(url_for("setup_classes"))


@app.route("/setup/sections/<int:section_id>/delete", methods=["POST"])
@role_required("admin")
def delete_section(section_id):
    setup_change(lambda cur: cur.execute("DELETE FROM section WHERE section_id = %s", (section_id,)),
                 "Section was deleted.",
                 in_use="This section still has students or teaching assignments, so it cannot be deleted.")
    return redirect(url_for("setup_classes"))


# ---------- subjects ----------
@app.route("/setup/subjects")
@role_required("admin")
def setup_subjects():
    subjects = query_all(
        """SELECT sub.subject_id, sub.name,
                  (SELECT count(*) FROM teaching_assignment ta
                   WHERE ta.subject_id = sub.subject_id) AS assignments
           FROM subject sub ORDER BY sub.name"""
    )
    return render_template("setup_subjects.html", subjects=subjects)


@app.route("/setup/subjects/add", methods=["POST"])
@role_required("admin")
def add_subject():
    name = (request.form.get("name") or "").strip()
    if not name or len(name) > 100:
        flash("Subject name is required (up to 100 characters).", "error")
    else:
        setup_change(lambda cur: cur.execute("INSERT INTO subject (name) VALUES (%s)", (name,)),
                     f"Subject {name} was added.", duplicate="A subject with this name already exists.")
    return redirect(url_for("setup_subjects"))


@app.route("/setup/subjects/<int:subject_id>/delete", methods=["POST"])
@role_required("admin")
def delete_subject(subject_id):
    setup_change(lambda cur: cur.execute("DELETE FROM subject WHERE subject_id = %s", (subject_id,)),
                 "Subject was deleted.",
                 in_use="This subject is used by teaching assignments or exams, so it cannot be deleted.")
    return redirect(url_for("setup_subjects"))


# ---------- teaching assignments: which teacher teaches which subject in which section ----------
@app.route("/assignments")
@role_required("admin")
def assignments():
    session_id = current_session_id()
    total = query_one("SELECT COUNT(*) AS n FROM teaching_assignment WHERE session_id = %s",
                      (session_id,))["n"]
    pager = make_pager(total)
    rows = query_all(
        """SELECT ta.assignment_id, cl.name AS class_name, sec.name AS section_name,
                  sub.name AS subject_name, t.name AS teacher_name, t.status AS teacher_status
           FROM teaching_assignment ta
           JOIN section sec ON sec.section_id = ta.section_id
           JOIN class cl    ON cl.class_id = sec.class_id
           JOIN subject sub ON sub.subject_id = ta.subject_id
           JOIN teacher t   ON t.teacher_id = ta.teacher_id
           WHERE ta.session_id = %s
           ORDER BY cl.name, sec.name, sub.name, ta.assignment_id
           LIMIT %s OFFSET %s""",
        (session_id, pager["limit"], pager["offset"]),
    )
    teachers_active = query_all("SELECT teacher_id, name FROM teacher WHERE status = 'Active' ORDER BY name")
    subjects_all = query_all("SELECT subject_id, name FROM subject ORDER BY name")
    session_row = (query_one("SELECT name FROM academic_session WHERE session_id = %s", (session_id,))
                   if session_id else None)
    return render_template("assignments.html", assignments=rows, pager=pager,
                           teachers=teachers_active, subjects=subjects_all,
                           sections=section_choices(),
                           session_name=session_row["name"] if session_row else None)


@app.route("/assignments/add", methods=["POST"])
@role_required("admin")
def add_assignment():
    ids = [request.form.get(k, "").strip() for k in ("teacher_id", "subject_id", "section_id")]
    session_id = current_session_id()
    if not all(i.isdigit() for i in ids):
        flash("Choose a teacher, a subject and a section.", "error")
    elif session_id is None:
        flash("There is no academic session yet.", "error")
    else:
        teacher_id, subject_id, section_id = (int(i) for i in ids)
        teacher = query_one("SELECT status FROM teacher WHERE teacher_id = %s", (teacher_id,))
        if teacher is None or teacher["status"] != "Active":
            flash("Only an active teacher can be assigned.", "error")
        else:
            setup_change(
                lambda cur: cur.execute(
                    """INSERT INTO teaching_assignment (teacher_id, subject_id, section_id, session_id)
                       VALUES (%s, %s, %s, %s)""",
                    (teacher_id, subject_id, section_id, session_id)),
                "Assignment was added.",
                duplicate="This subject already has a teacher in that section for this session. "
                          "Remove the old assignment first.",
                in_use="The teacher, subject or section does not exist.")
    return redirect(url_for("assignments"))


@app.route("/assignments/<int:assignment_id>/delete", methods=["POST"])
@role_required("admin")
def delete_assignment(assignment_id):
    setup_change(
        lambda cur: cur.execute("DELETE FROM teaching_assignment WHERE assignment_id = %s",
                                (assignment_id,)),
        "Assignment was removed. The teacher can no longer enter marks or attendance for it.")
    return redirect(url_for("assignments"))


# ------------------------------------------------------------
# Attendance: daily sheet (FR-06.1 to FR-06.4) and monthly report (FR-06.5)
# ------------------------------------------------------------
def allowed_sections():
    """Sections this user may work with.
    Admin: every section.  Teacher: only the sections assigned to him or her (BR-08)."""
    if session["role"] == "admin":
        return section_choices()
    return query_all(
        """SELECT DISTINCT sec.section_id, cl.name AS class_name, sec.name AS section_name
           FROM teaching_assignment ta
           JOIN section sec ON sec.section_id = ta.section_id
           JOIN class cl    ON cl.class_id = sec.class_id
           WHERE ta.teacher_id = %s AND ta.session_id = %s
           ORDER BY cl.name, sec.name""",
        (session["teacher_id"], current_session_id()),
    )


def find_section(section_id):
    """Return the section row if this user may use it, otherwise None."""
    for sec in allowed_sections():
        if sec["section_id"] == section_id:
            return sec
    return None


@app.route("/attendance", methods=["GET", "POST"])
@role_required("admin", "teacher")
def attendance():
    sections = allowed_sections()
    statuses = query_all("SELECT status_id, name FROM attendance_status ORDER BY status_id")
    section_id = (request.values.get("section_id") or "").strip()
    day_text = (request.values.get("day") or date.today().isoformat()).strip()

    error = None
    section = None
    sheet = None

    if section_id.isdigit():
        section = find_section(int(section_id))
        if section is None:
            return "You are not assigned to this section.", 403     # BR-08

        try:
            day = date.fromisoformat(day_text)
        except ValueError:
            day = None
            error = "Please choose a valid date."

        if day is not None and day > date.today():
            error = "Attendance cannot be marked for a future date."

        if error is None:
            session_id = current_session_id()
            # only active students of this section in the current session
            students_now = query_all(
                """SELECT e.enrollment_id, e.roll_no, s.name, s.admission_no, a.status_id
                   FROM enrollment e
                   JOIN student s ON s.student_id = e.student_id
                   LEFT JOIN attendance a ON a.enrollment_id = e.enrollment_id
                                         AND a.attendance_date = %s
                   WHERE e.section_id = %s AND e.session_id = %s AND s.status = 'Active'
                   ORDER BY e.roll_no""",
                (day, int(section_id), session_id),
            )

            if request.method == "POST":
                valid_status_ids = {str(st["status_id"]) for st in statuses}
                chosen = []
                for stu in students_now:
                    value = request.form.get(f"status_{stu['enrollment_id']}")
                    if value not in valid_status_ids:
                        error = "Please choose a status for every student."
                        break
                    chosen.append((stu["enrollment_id"], day, int(value)))

                if error is None:
                    def work(cur):
                        for enrollment_id, the_day, status_id in chosen:
                            # BR-04: one record per student per date.
                            # If a record already exists, it is corrected instead of duplicated.
                            cur.execute(
                                """INSERT INTO attendance (enrollment_id, attendance_date, status_id)
                                   VALUES (%s, %s, %s)
                                   ON CONFLICT (enrollment_id, attendance_date)
                                   DO UPDATE SET status_id = EXCLUDED.status_id""",
                                (enrollment_id, the_day, status_id),
                            )
                    run_in_transaction(work, user_id=session["user_id"])
                    flash(f"Attendance saved for {section['class_name']} - {section['section_name']} "
                          f"on {day.isoformat()} ({len(chosen)} students).")
                    return redirect(url_for("attendance", section_id=section_id, day=day.isoformat()))

            sheet = students_now

    return render_template("attendance.html", sections=sections, statuses=statuses,
                           section_id=section_id, day=day_text, section=section,
                           sheet=sheet, error=error,
                           has_saved=bool(sheet and any(r["status_id"] for r in sheet)))


@app.route("/attendance/report")
@role_required("admin", "teacher")
def attendance_report():
    sections = allowed_sections()
    section_id = (request.args.get("section_id") or "").strip()
    month = (request.args.get("month") or date.today().strftime("%Y-%m")).strip()

    error = None
    section = None
    rows = None

    if section_id.isdigit():
        section = find_section(int(section_id))
        if section is None:
            return "You are not assigned to this section.", 403     # BR-08
        try:
            month_start = date.fromisoformat(month + "-01")
        except ValueError:
            error = "Please choose a valid month."
        else:
            rows = attendance_report_rows(int(section_id), month_start)

    return render_template("attendance_report.html", sections=sections, section_id=section_id,
                           month=month, section=section, rows=rows, error=error)


def attendance_report_rows(section_id, month_start):
    return query_all(
        """SELECT s.admission_no, s.name, e.roll_no,
                  COUNT(*) AS school_days,
                  COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late')) AS days_attended,
                  ROUND(100.0 * COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late'))
                        / COUNT(*), 1) AS attendance_percent
           FROM attendance a
           JOIN attendance_status st ON st.status_id = a.status_id
           JOIN enrollment e ON e.enrollment_id = a.enrollment_id
           JOIN student s    ON s.student_id = e.student_id
           WHERE e.section_id = %s
             AND a.attendance_date >= %s
             AND a.attendance_date < (%s::date + interval '1 month')
           GROUP BY e.enrollment_id, s.admission_no, s.name, e.roll_no
           ORDER BY e.roll_no""",
        (section_id, month_start, month_start),
    )


@app.route("/attendance/report/export")
@role_required("admin", "teacher")
def attendance_report_export():
    section_id = (request.args.get("section_id") or "").strip()
    month = (request.args.get("month") or "").strip()
    if not section_id.isdigit():
        abort(400, description="Choose a section before exporting the report.")
    section = find_section(int(section_id))
    if section is None:
        return "You are not assigned to this section.", 403
    month_start = month_to_date(month)
    if month_start is None:
        abort(400, description="Choose a valid month before exporting the report.")
    rows = attendance_report_rows(int(section_id), month_start)
    return csv_response("monthly-attendance.csv", [
        ["Roll No", "Admission No", "Name", "School Days", "Attended",
         "Attendance Percent"],
        *[[r["roll_no"], r["admission_no"], r["name"], r["school_days"],
           r["days_attended"], r["attendance_percent"]] for r in rows],
    ])


# ------------------------------------------------------------
# Fees: invoice list, generate invoices, payments, receipt, reports (FR-07)
# Only the administrator does fee work.
# Balance and status are never stored. They come from the view v_invoice_balance.
# The rule "a payment must not be more than the balance" (BR-07) is enforced by a
# trigger in the database. This app only shows the trigger's message.
# ------------------------------------------------------------
def parse_amount(text):
    """Return a Decimal with at most 2 decimals and more than 0, or None."""
    try:
        value = Decimal((text or "").strip())
    except InvalidOperation:
        return None
    if not value.is_finite() or value <= 0 or value != value.quantize(Decimal("0.01")):
        return None
    return value


def month_to_date(text):
    """'2026-11' -> date(2026, 11, 1). Returns None if the text is not a month."""
    try:
        return date.fromisoformat((text or "").strip() + "-01")
    except ValueError:
        return None


@app.route("/fees")
@role_required("admin")
def fees():
    status = (request.args.get("status") or "").strip()
    month = (request.args.get("month") or "").strip()
    q = (request.args.get("q") or "").strip()

    conditions = []
    params = []
    if status in ("Unpaid", "Partial", "Paid"):
        conditions.append("status = %s")
        params.append(status)
    if month and month_to_date(month):
        conditions.append("billing_month = %s")
        params.append(month_to_date(month))
    if q:
        conditions.append("(student_name ILIKE %s OR admission_no ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    # totals cover every invoice that matches the filters, not only the rows on this page
    summary = query_one(
        "SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS amount, "
        "COALESCE(SUM(paid), 0) AS paid, COALESCE(SUM(balance), 0) AS balance "
        "FROM v_invoice_balance" + where,
        params,
    )
    pager = make_pager(summary["n"])
    totals = {"amount": summary["amount"], "paid": summary["paid"], "balance": summary["balance"]}

    rows = query_all(
        "SELECT * FROM v_invoice_balance" + where +
        " ORDER BY billing_month DESC, student_name, invoice_id LIMIT %s OFFSET %s",
        params + [pager["limit"], pager["offset"]],
    )
    return render_template("fees.html", invoices=rows, totals=totals, pager=pager,
                           status=status, month=month, q=q)


@app.route("/fees/export")
@role_required("admin")
def fees_export():
    status = (request.args.get("status") or "").strip()
    month = (request.args.get("month") or "").strip()
    q = (request.args.get("q") or "").strip()
    conditions = []
    params = []
    if status in ("Unpaid", "Partial", "Paid"):
        conditions.append("status = %s")
        params.append(status)
    if month and month_to_date(month):
        conditions.append("billing_month = %s")
        params.append(month_to_date(month))
    if q:
        conditions.append("(student_name ILIKE %s OR admission_no ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    rows = query_all(
        "SELECT invoice_id, admission_no, student_name, fee_category, billing_month, "
        "amount, paid, balance, status FROM v_invoice_balance" + where +
        " ORDER BY billing_month DESC, student_name, invoice_id",
        params,
    )
    return csv_response("fee-invoices.csv", [
        ["Invoice", "Admission No", "Student", "Fee", "Billing Month",
         "Amount", "Paid", "Balance", "Status"],
        *[[r["invoice_id"], r["admission_no"], r["student_name"], r["fee_category"],
           r["billing_month"], r["amount"], r["paid"], r["balance"], r["status"]]
          for r in rows],
    ])


@app.route("/fees/generate", methods=["GET", "POST"])
@role_required("admin")
def generate_invoices():
    categories = query_all(
        "SELECT fee_category_id, name, default_amount FROM fee_category ORDER BY name")
    sections = section_choices()
    error = None
    values = request.form if request.method == "POST" else {}

    if request.method == "POST":
        category_id = (values.get("fee_category_id") or "").strip()
        month_start = month_to_date(values.get("billing_month"))
        due_text = (values.get("due_date") or "").strip()
        section_text = (values.get("section_id") or "all").strip()
        session_id = current_session_id()

        try:
            due_date = date.fromisoformat(due_text)
        except ValueError:
            due_date = None

        if not category_id.isdigit() or month_start is None or due_date is None:
            error = "Please choose a fee category, a month and a due date."
        elif due_date < month_start:
            error = "The due date cannot be before the billing month."
        elif section_text != "all" and not section_text.isdigit():
            error = "Please choose a valid section."
        elif session_id is None:
            error = "There is no academic session yet. Create one first."
        else:
            section_filter = "" if section_text == "all" else " AND e.section_id = %s"
            extra = [] if section_text == "all" else [int(section_text)]

            def work(cur):
                cur.execute(
                    """SELECT count(*) AS n FROM enrollment e
                       JOIN student s ON s.student_id = e.student_id
                       WHERE e.session_id = %s AND s.status = 'Active'""" + section_filter,
                    [session_id] + extra)
                eligible = cur.fetchone()["n"]
                # The invoice amount is COPIED from the category now (BR-14).
                # ON CONFLICT DO NOTHING skips invoices that already exist (no duplicates).
                cur.execute(
                    """INSERT INTO fee_invoice (enrollment_id, fee_category_id, billing_month, amount, due_date)
                       SELECT e.enrollment_id, c.fee_category_id, %s, c.default_amount, %s
                       FROM enrollment e
                       JOIN student s ON s.student_id = e.student_id
                       JOIN fee_category c ON c.fee_category_id = %s
                       WHERE e.session_id = %s AND s.status = 'Active'""" + section_filter + """
                       ON CONFLICT (enrollment_id, fee_category_id, billing_month) DO NOTHING""",
                    [month_start, due_date, int(category_id), session_id] + extra)
                return cur.rowcount, eligible

            try:
                created, eligible = run_in_transaction(work, user_id=session["user_id"])
                if eligible == 0:
                    error = "No active enrolled students were found for this choice."
                else:
                    flash(f"{created} invoices created. {eligible - created} already existed.")
                    return redirect(url_for("fees", month=month_start.strftime("%Y-%m")))
            except errors.CheckViolation:
                error = "The fee category amount must be more than 0."
            except errors.ForeignKeyViolation:
                error = "The selected fee category does not exist."
            except psycopg2.DataError:
                error = "Please check the month and the date."

    return render_template("fees_generate.html", categories=categories, sections=sections,
                           error=error, v=values)


@app.route("/fees/invoice/<int:invoice_id>", methods=["GET", "POST"])
@role_required("admin")
def invoice_detail(invoice_id):
    invoice = query_one("SELECT * FROM v_invoice_balance WHERE invoice_id = %s", (invoice_id,))
    if invoice is None:
        abort(404)

    error = None
    values = {}
    if request.method == "POST":
        values = request.form
        amount = parse_amount(values.get("amount_paid"))
        method = values.get("method")
        try:
            paid_date = date.fromisoformat((values.get("paid_date") or "").strip())
        except ValueError:
            paid_date = None

        if amount is None:
            error = "Please enter an amount above 0 with at most 2 decimals."
        elif paid_date is None:
            error = "Please choose a valid payment date."
        elif paid_date > date.today():
            error = "The payment date cannot be in the future."
        elif method not in [m[0] for m in PAYMENT_METHODS]:
            error = "Please choose a payment method."
        else:
            def work(cur):
                cur.execute(
                    """INSERT INTO payment (invoice_id, amount_paid, paid_date, method)
                       VALUES (%s, %s, %s, %s) RETURNING payment_id""",
                    (invoice_id, amount, paid_date, method))
                return cur.fetchone()["payment_id"]

            try:
                payment_id = run_in_transaction(work, user_id=session["user_id"])
                flash(f"Payment of {amount} recorded. Receipt number {payment_id}.")
                return redirect(url_for("invoice_detail", invoice_id=invoice_id))
            except errors.RaiseException as e:
                # the trigger refused the payment (for example: more than the balance)
                error = e.diag.message_primary
            except psycopg2.DataError:
                error = "Please check the amount and the date."

    where_is = query_one(
        """SELECT cl.name AS class_name, sec.name AS section_name
           FROM fee_invoice i
           JOIN enrollment e ON e.enrollment_id = i.enrollment_id
           JOIN section sec  ON sec.section_id = e.section_id
           JOIN class cl     ON cl.class_id = sec.class_id
           WHERE i.invoice_id = %s""", (invoice_id,))
    payments = query_all(
        """SELECT payment_id, amount_paid, paid_date, method
           FROM payment WHERE invoice_id = %s ORDER BY paid_date, payment_id""", (invoice_id,))
    return render_template("invoice.html", invoice=invoice, where_is=where_is, payments=payments,
                           error=error, v=values, methods=PAYMENT_METHODS,
                           today=date.today().isoformat())


@app.route("/payments/<int:payment_id>/receipt")
@role_required("admin")
def receipt(payment_id):
    row = query_one(
        """SELECT p.payment_id, p.amount_paid, p.paid_date, p.method,
                  i.invoice_id, i.amount AS invoice_amount, i.billing_month,
                  c.name AS fee_category, s.name AS student_name, s.admission_no,
                  cl.name AS class_name, sec.name AS section_name
           FROM payment p
           JOIN fee_invoice i  ON i.invoice_id = p.invoice_id
           JOIN fee_category c ON c.fee_category_id = i.fee_category_id
           JOIN enrollment e   ON e.enrollment_id = i.enrollment_id
           JOIN student s      ON s.student_id = e.student_id
           JOIN section sec    ON sec.section_id = e.section_id
           JOIN class cl       ON cl.class_id = sec.class_id
           WHERE p.payment_id = %s""", (payment_id,))
    if row is None:
        abort(404)
    balance = query_one("SELECT balance FROM v_invoice_balance WHERE invoice_id = %s",
                        (row["invoice_id"],))["balance"]
    school = query_one("SELECT name, address, phone FROM school_profile")
    return render_template("receipt.html", p=row, balance=balance, school=school)


@app.route("/fees/report")
@role_required("admin")
def fees_report():
    month = (request.args.get("month") or "").strip()
    summary = query_all(
        """SELECT i.billing_month, c.name AS fee_category, COUNT(*) AS invoices,
                  SUM(i.amount) AS invoiced,
                  COALESCE(SUM(pp.paid), 0) AS collected,
                  SUM(i.amount) - COALESCE(SUM(pp.paid), 0) AS outstanding
           FROM fee_invoice i
           JOIN fee_category c ON c.fee_category_id = i.fee_category_id
           LEFT JOIN (SELECT invoice_id, SUM(amount_paid) AS paid
                      FROM payment GROUP BY invoice_id) pp ON pp.invoice_id = i.invoice_id
           GROUP BY i.billing_month, c.name
           ORDER BY i.billing_month DESC, c.name""")

    where = " WHERE status <> 'Paid'"
    params = []
    if month and month_to_date(month):
        where += " AND billing_month = %s"
        params.append(month_to_date(month))
    defaulters = query_all(
        "SELECT * FROM v_invoice_balance" + where + " ORDER BY balance DESC, student_name LIMIT 300",
        params)
    total_due = sum(r["balance"] for r in defaulters)
    return render_template("fees_report.html", summary=summary, defaulters=defaulters,
                           total_due=total_due, month=month)


@app.route("/fees/report/export")
@role_required("admin")
def fees_report_export():
    month = (request.args.get("month") or "").strip()
    summary = query_all(
        """SELECT i.billing_month, c.name AS fee_category, COUNT(*) AS invoices,
                  SUM(i.amount) AS invoiced,
                  COALESCE(SUM(pp.paid), 0) AS collected,
                  SUM(i.amount) - COALESCE(SUM(pp.paid), 0) AS outstanding
           FROM fee_invoice i
           JOIN fee_category c ON c.fee_category_id = i.fee_category_id
           LEFT JOIN (SELECT invoice_id, SUM(amount_paid) AS paid
                      FROM payment GROUP BY invoice_id) pp ON pp.invoice_id = i.invoice_id
           GROUP BY i.billing_month, c.name
           ORDER BY i.billing_month DESC, c.name""")
    where = " WHERE status <> 'Paid'"
    params = []
    if month and month_to_date(month):
        where += " AND billing_month = %s"
        params.append(month_to_date(month))
    defaulters = query_all(
        "SELECT admission_no, student_name, fee_category, billing_month, amount, paid, balance, status "
        "FROM v_invoice_balance" + where + " ORDER BY balance DESC, student_name",
        params,
    )
    csv_rows = [
        ["Collection by month"],
        ["Month", "Fee", "Invoices", "Invoiced", "Collected", "Outstanding"],
    ]
    csv_rows.extend([
        [r["billing_month"], r["fee_category"], r["invoices"], r["invoiced"],
         r["collected"], r["outstanding"]] for r in summary
    ])
    csv_rows.extend([
        [],
        ["Fee defaulters"],
        ["Admission No", "Student", "Fee", "Month", "Amount", "Paid", "Balance", "Status"],
    ])
    csv_rows.extend([
        [r["admission_no"], r["student_name"], r["fee_category"], r["billing_month"],
         r["amount"], r["paid"], r["balance"], r["status"]] for r in defaulters
    ])
    return csv_response("fee-report.csv", csv_rows)


# ------------------------------------------------------------
# Exams (admin), marks entry (teacher or admin) and results (FR-08)
# Grades are never stored. They are worked out from the grading policy that is
# linked to the exam, so old exams keep their old grading (BR-11, BR-13).
# ------------------------------------------------------------
EXAM_TYPES = ["Monthly", "Midterm", "Final"]


def parse_marks(text, total):
    """Return a Decimal from 0 to total with at most 2 decimals, or None."""
    try:
        value = Decimal((text or "").strip())
    except InvalidOperation:
        return None
    if (not value.is_finite() or value < 0 or value > total
            or value != value.quantize(Decimal("0.01"))):
        return None
    return value


def current_exams(session_id):
    return query_all(
        """SELECT x.exam_id, x.name, x.class_id, cl.name AS class_name
           FROM exam x JOIN class cl ON cl.class_id = x.class_id
           WHERE x.session_id = %s ORDER BY cl.name, x.name""", (session_id,))


def results_for_section(exam_id, section_id, session_id):
    subject_count = query_one(
        "SELECT count(*) AS n FROM exam_subject WHERE exam_id = %s", (exam_id,)
    )["n"]
    rows = query_all(
        """SELECT e.enrollment_id, e.roll_no, s.name, s.admission_no,
                  r.marks_obtained, r.total_marks, r.percentage, r.grade, r.position, r.papers
           FROM enrollment e
           JOIN student s ON s.student_id = e.student_id
           LEFT JOIN (
               SELECT t.enrollment_id, t.marks_obtained, t.total_marks, t.percentage, t.grade,
                      RANK() OVER (ORDER BY t.percentage DESC) AS position,
                      (SELECT count(*) FROM result r2
                       JOIN exam_subject es2 ON es2.exam_subject_id = r2.exam_subject_id
                       WHERE r2.enrollment_id = t.enrollment_id
                         AND es2.exam_id = t.exam_id) AS papers
               FROM v_student_result t
               WHERE t.exam_id = %s
           ) r ON r.enrollment_id = e.enrollment_id
           WHERE e.section_id = %s AND e.session_id = %s AND s.status = 'Active'
           ORDER BY r.position NULLS LAST, e.roll_no""",
        (exam_id, section_id, session_id),
    )
    return subject_count, rows


def allowed_assignments(session_id):
    """(section, subject) pairs this user may enter marks for.
    Admin: every assignment.  Teacher: only his or her own (BR-08)."""
    sql = """SELECT DISTINCT sec.section_id, sec.class_id, sub.subject_id,
                    cl.name AS class_name, sec.name AS section_name, sub.name AS subject_name
             FROM teaching_assignment ta
             JOIN section sec ON sec.section_id = ta.section_id
             JOIN class cl    ON cl.class_id = sec.class_id
             JOIN subject sub ON sub.subject_id = ta.subject_id
             WHERE ta.session_id = %s"""
    params = [session_id]
    if session["role"] == "teacher":
        sql += " AND ta.teacher_id = %s"
        params.append(session["teacher_id"])
    return query_all(sql + " ORDER BY cl.name, sec.name, sub.name", params)


@app.route("/exams")
@role_required("admin")
def exams():
    rows = query_all(
        """SELECT x.exam_id, x.name, x.exam_type, cl.name AS class_name, ses.name AS session_name,
                  gp.name AS policy_name, COUNT(es.exam_subject_id) AS subjects,
                  COALESCE(SUM(es.total_marks), 0) AS total_marks
           FROM exam x
           JOIN class cl            ON cl.class_id = x.class_id
           JOIN academic_session ses ON ses.session_id = x.session_id
           JOIN grading_policy gp   ON gp.policy_id = x.policy_id
           LEFT JOIN exam_subject es ON es.exam_id = x.exam_id
           GROUP BY x.exam_id, x.name, x.exam_type, cl.name, ses.name, ses.start_date, gp.name
           ORDER BY ses.start_date DESC, cl.name, x.name""")
    return render_template("exams.html", exams=rows)


@app.route("/exams/create", methods=["GET", "POST"])
@role_required("admin")
def create_exam():
    classes = query_all("SELECT class_id, name FROM class ORDER BY name")
    policies = query_all("SELECT policy_id, name FROM grading_policy ORDER BY created_date DESC, policy_id DESC")
    subjects = query_all("SELECT subject_id, name FROM subject ORDER BY subject_id")
    error = None
    values = request.form if request.method == "POST" else {}

    if request.method == "POST":
        name = (values.get("name") or "").strip()
        exam_type = clean(values.get("exam_type"))
        class_id = (values.get("class_id") or "").strip()
        policy_id = (values.get("policy_id") or "").strip()
        session_id = current_session_id()

        chosen = []                      # (subject_id, total_marks)
        for sub in subjects:
            if values.get(f"subject_{sub['subject_id']}"):
                total = (values.get(f"total_{sub['subject_id']}") or "").strip()
                if not total.isdigit() or int(total) <= 0:
                    error = f"Total marks of {sub['name']} must be a whole number above 0."
                    break
                chosen.append((sub["subject_id"], int(total)))

        if error is None:
            if not name or not class_id.isdigit() or not policy_id.isdigit():
                error = "Exam name, class and grading policy are required."
            elif exam_type and exam_type not in EXAM_TYPES:
                error = "Please choose a valid exam type."
            elif not chosen:
                error = "Choose at least one subject."
            elif session_id is None:
                error = "There is no academic session yet. Create one first."

        if error is None:
            def work(cur):
                cur.execute(
                    """INSERT INTO exam (name, exam_type, session_id, class_id, policy_id)
                       VALUES (%s, %s, %s, %s, %s) RETURNING exam_id""",
                    (name, exam_type, session_id, int(class_id), int(policy_id)))
                new_id = cur.fetchone()["exam_id"]
                for subject_id, total in chosen:
                    cur.execute(
                        "INSERT INTO exam_subject (exam_id, subject_id, total_marks) VALUES (%s, %s, %s)",
                        (new_id, subject_id, total))
            try:
                run_in_transaction(work, user_id=session["user_id"])
                flash(f"Exam {name} was created with {len(chosen)} subjects.")
                return redirect(url_for("exams"))
            except errors.UniqueViolation:
                error = "An exam with this name already exists for this class in this session."
            except errors.ForeignKeyViolation:
                error = "Please choose a valid class and grading policy."

    return render_template("exam_create.html", classes=classes, policies=policies,
                           subjects=subjects, types=EXAM_TYPES, error=error, v=values)


@app.route("/marks", methods=["GET", "POST"])
@role_required("admin", "teacher")
def marks():
    session_id = current_session_id()
    assignments = allowed_assignments(session_id)
    exam_list = current_exams(session_id)
    chosen = (request.values.get("assignment") or "").strip()
    exam_id = (request.values.get("exam_id") or "").strip()

    error = None
    sheet = None
    match = None
    es = None
    posted = request.form if request.method == "POST" else {}

    if chosen and exam_id.isdigit():
        match = next((a for a in assignments
                      if f"{a['section_id']}-{a['subject_id']}" == chosen), None)
        if match is None:
            return "You are not assigned to this section and subject.", 403     # BR-08

        exam = query_one("SELECT exam_id, name, class_id, session_id FROM exam WHERE exam_id = %s",
                         (int(exam_id),))
        if exam is None or exam["session_id"] != session_id or exam["class_id"] != match["class_id"]:
            error = "This exam is not for the class of the chosen section."
        else:
            es = query_one("""SELECT exam_subject_id, total_marks FROM exam_subject
                              WHERE exam_id = %s AND subject_id = %s""",
                           (exam["exam_id"], match["subject_id"]))
            if es is None:
                error = f"This exam has no {match['subject_name']} paper. Ask the administrator to add it."

        if error is None:
            sheet = query_all(
                """SELECT e.enrollment_id, e.roll_no, s.name, s.admission_no,
                          r.result_id, r.marks_obtained, r.is_absent
                   FROM enrollment e
                   JOIN student s ON s.student_id = e.student_id
                   LEFT JOIN result r ON r.enrollment_id = e.enrollment_id
                                     AND r.exam_subject_id = %s
                   WHERE e.section_id = %s AND e.session_id = %s AND s.status = 'Active'
                   ORDER BY e.roll_no""",
                (es["exam_subject_id"], match["section_id"], session_id))

            if request.method == "POST":
                total = es["total_marks"]
                changes = []
                problems = []
                for stu in sheet:
                    eid = stu["enrollment_id"]
                    absent = request.form.get(f"absent_{eid}") == "on"
                    text = (request.form.get(f"marks_{eid}") or "").strip()
                    if absent:
                        new_marks, new_absent = None, True
                    elif text == "":
                        continue                      # nothing entered: leave as it is
                    else:
                        new_marks = parse_marks(text, total)
                        if new_marks is None:
                            problems.append(f"{stu['name']}: marks must be from 0 to {total}")
                            continue
                        new_absent = False
                    # write only what really changed, so the audit log stays clean
                    if (stu["result_id"] is None or stu["is_absent"] != new_absent
                            or stu["marks_obtained"] != new_marks):
                        changes.append((es["exam_subject_id"], eid, new_marks, new_absent))

                if problems:
                    error = "Nothing was saved. " + "; ".join(problems) + "."
                elif not changes:
                    flash("There were no changes to save.")
                    return redirect(url_for("marks", assignment=chosen, exam_id=exam_id))
                else:
                    def work(cur):
                        for exam_subject_id, eid, m, a in changes:
                            cur.execute(
                                """INSERT INTO result (exam_subject_id, enrollment_id, marks_obtained, is_absent)
                                   VALUES (%s, %s, %s, %s)
                                   ON CONFLICT (exam_subject_id, enrollment_id)
                                   DO UPDATE SET marks_obtained = EXCLUDED.marks_obtained,
                                                 is_absent = EXCLUDED.is_absent""",
                                (exam_subject_id, eid, m, a))
                    try:
                        run_in_transaction(work, user_id=session["user_id"])
                        flash(f"Marks saved for {len(changes)} students.")
                        return redirect(url_for("marks", assignment=chosen, exam_id=exam_id))
                    except errors.RaiseException as e:
                        error = "Nothing was saved. " + e.diag.message_primary   # database trigger (BR-05, BR-12)
                    except (errors.CheckViolation, psycopg2.DataError):
                        error = "Nothing was saved. Please check the marks."

    return render_template("marks.html", assignments=assignments, exams=exam_list,
                           chosen=chosen, exam_id=exam_id, match=match, es=es,
                           sheet=sheet, posted=posted, error=error)


@app.route("/results")
@role_required("admin", "teacher")
def results():
    session_id = current_session_id()
    sections = allowed_sections()
    exam_list = current_exams(session_id)
    exam_id = (request.args.get("exam_id") or "").strip()
    section_id = (request.args.get("section_id") or "").strip()

    error = None
    rows = None
    section = None
    exam = None
    subject_count = 0

    if exam_id.isdigit() and section_id.isdigit():
        section = find_section(int(section_id))
        if section is None:
            return "You are not assigned to this section.", 403                # BR-08
        exam = query_one("SELECT exam_id, name, class_id, session_id FROM exam WHERE exam_id = %s",
                         (int(exam_id),))
        sec_row = query_one("SELECT class_id FROM section WHERE section_id = %s", (section["section_id"],))
        if exam is None or exam["session_id"] != session_id or exam["class_id"] != sec_row["class_id"]:
            error = "This exam is not for the class of the chosen section."
            exam = None
        else:
            subject_count, rows = results_for_section(
                exam["exam_id"], section["section_id"], session_id
            )

    return render_template("results.html", sections=sections, exams=exam_list,
                           exam_id=exam_id, section_id=section_id, section=section,
                           exam=exam, rows=rows, subject_count=subject_count, error=error)


@app.route("/results/export")
@role_required("admin", "teacher")
def results_export():
    session_id = current_session_id()
    exam_id = (request.args.get("exam_id") or "").strip()
    section_id = (request.args.get("section_id") or "").strip()
    if not exam_id.isdigit() or not section_id.isdigit():
        abort(400, description="Choose an exam and section before exporting results.")
    section = find_section(int(section_id))
    if section is None:
        return "You are not assigned to this section.", 403
    exam = query_one(
        "SELECT exam_id, class_id, session_id FROM exam WHERE exam_id = %s",
        (int(exam_id),),
    )
    sec_row = query_one("SELECT class_id FROM section WHERE section_id = %s",
                        (section["section_id"],))
    if (exam is None or exam["session_id"] != session_id
            or exam["class_id"] != sec_row["class_id"]):
        abort(400, description="This exam is not for the class and current session of the chosen section.")
    subject_count, rows = results_for_section(
        exam["exam_id"], section["section_id"], session_id
    )
    csv_rows = [[
        "Position", "Roll No", "Admission No", "Name", "Marks", "Total Marks",
        "Percentage", "Grade", "Papers", "Paper Count", "Completion",
    ]]
    csv_rows.extend([
        [r["position"], r["roll_no"], r["admission_no"], r["name"],
         r["marks_obtained"], r["total_marks"], r["percentage"], r["grade"],
         r["papers"] or 0, subject_count,
         "Incomplete" if r["papers"] is None or r["papers"] < subject_count else "Complete"]
        for r in rows
    ])
    return csv_response("results.csv", csv_rows)


@app.route("/results/card")
@role_required("admin", "teacher")
def result_card():
    exam_id = (request.args.get("exam_id") or "").strip()
    enrollment_id = (request.args.get("enrollment_id") or "").strip()
    if not exam_id.isdigit() or not enrollment_id.isdigit():
        abort(404)

    enr = query_one(
        """SELECT e.enrollment_id, e.section_id, e.roll_no, sec.class_id,
                  s.name AS student_name, s.admission_no,
                  cl.name AS class_name, sec.name AS section_name
           FROM enrollment e
           JOIN student s   ON s.student_id = e.student_id
           JOIN section sec ON sec.section_id = e.section_id
           JOIN class cl    ON cl.class_id = sec.class_id
           WHERE e.enrollment_id = %s""", (int(enrollment_id),))
    if enr is None:
        abort(404)
    if find_section(enr["section_id"]) is None:
        return "You are not assigned to this section.", 403                    # BR-08

    exam = query_one(
        """SELECT x.exam_id, x.name, x.class_id, gp.policy_id, gp.name AS policy_name
           FROM exam x JOIN grading_policy gp ON gp.policy_id = x.policy_id
           WHERE x.exam_id = %s""", (int(exam_id),))
    if exam is None or exam["class_id"] != enr["class_id"]:
        abort(404)

    lines = query_all(
        """SELECT sub.name AS subject, es.total_marks, r.marks_obtained, r.is_absent, g.grade_name AS grade
           FROM exam_subject es
           JOIN subject sub ON sub.subject_id = es.subject_id
           LEFT JOIN result r ON r.exam_subject_id = es.exam_subject_id AND r.enrollment_id = %s
           LEFT JOIN grade_scale g ON g.policy_id = %s
                                  AND r.marks_obtained IS NOT NULL
                                  AND ROUND(100.0 * r.marks_obtained / es.total_marks, 2)
                                      BETWEEN g.min_percent AND g.max_percent
           WHERE es.exam_id = %s
           ORDER BY sub.subject_id""",
        (enr["enrollment_id"], exam["policy_id"], exam["exam_id"]))
    overall = query_one(
        """SELECT * FROM (
               SELECT enrollment_id, marks_obtained, total_marks, percentage, grade,
                      RANK() OVER (ORDER BY percentage DESC) AS position
               FROM v_student_result WHERE exam_id = %s
           ) ranked WHERE enrollment_id = %s""", (exam["exam_id"], enr["enrollment_id"]))
    entered = sum(1 for ln in lines if ln["marks_obtained"] is not None or ln["is_absent"])
    school = query_one("SELECT name, address FROM school_profile")
    return render_template("result_card.html", enr=enr, exam=exam, lines=lines, overall=overall,
                           entered=entered, school=school)


# ------------------------------------------------------------
# Audit log (FR-09.3, FR-09.4): who changed which payment or result, and when
# ------------------------------------------------------------
@app.route("/audit")
@role_required("admin")
def audit():
    rows = query_all(
        """SELECT a.audit_id, a.changed_at, u.username, a.table_name, a.record_id,
                  a.action, a.old_values, a.new_values
           FROM audit_log a
           JOIN app_user u ON u.user_id = a.user_id
           ORDER BY a.audit_id DESC LIMIT 50""")
    return render_template("audit.html", rows=rows)


if __name__ == "__main__":
    # Debug mode shows detailed errors and lets visitors run code if the app is public.
    # It is OFF by default. To turn it on while developing, set FLASK_DEBUG=1 in .env.
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
