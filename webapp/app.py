# app.py - Flask application (slice 3: students list with search, add and edit)
import os
from functools import wraps
import psycopg2  # pyright: ignore[reportMissingModuleSource]
from psycopg2 import errors  # pyright: ignore[reportMissingModuleSource]
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import check_password_hash

from database import query_all, query_one, run_in_transaction   # (also loads the .env file)

app = Flask(__name__)
# The secret key signs the login cookie. Put a long random value in .env.
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")

GENDERS = ["Male", "Female", "Other"]
STATUSES = ["Active", "Withdrawn", "Transferred"]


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
            if session["role"] not in roles:
                return "You do not have permission to open this page.", 403
            return view(*args, **kwargs)
        return wrapped
    return decorator


def clean(value):
    """Trim spaces. An empty text becomes None (NULL in the database)."""
    value = (value or "").strip()
    return value or None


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

        user = query_one(
            """SELECT user_id, username, password_hash, role, teacher_id, is_active
               FROM app_user WHERE username = %s""",
            (username,),
        )

        # same message for "no such user" and "wrong password", so nobody can guess usernames
        if user is None or not check_password_hash(user["password_hash"], password):
            error = "Wrong username or password."
        elif not user["is_active"]:
            error = "This account is deactivated. Please contact the administrator."
        else:
            session.clear()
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
    if session["role"] == "teacher":
        # a teacher sees only the students of the sections assigned to him or her (BR-08)
        conditions.append("""EXISTS (SELECT 1 FROM teaching_assignment ta
                                     WHERE ta.teacher_id = %s
                                       AND ta.section_id = e.section_id
                                       AND ta.session_id = e.session_id)""")
        params.append(session["teacher_id"])

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = query_all(
        """SELECT s.student_id, s.admission_no, s.name, s.status,
                  cl.name AS class_name, sec.name AS section_name, e.roll_no
           FROM student s
           JOIN enrollment e ON e.student_id = s.student_id
           JOIN section sec  ON sec.section_id = e.section_id
           JOIN class cl     ON cl.class_id = sec.class_id"""
        + where + " ORDER BY cl.name, sec.name, e.roll_no",
        params,
    )
    return render_template("students.html", students=rows, q=q)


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


if __name__ == "__main__":
    app.run(debug=True)
