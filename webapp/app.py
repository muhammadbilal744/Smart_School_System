# app.py - Flask application (slice 4: students, attendance sheet and monthly report)
import os
from datetime import date
from functools import wraps

import psycopg2
from psycopg2 import errors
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
            # Present and Late count as attended. Absent and Leave do not.
            rows = query_all(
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
                (int(section_id), month_start, month_start),
            )

    return render_template("attendance_report.html", sections=sections, section_id=section_id,
                           month=month, section=section, rows=rows, error=error)


if __name__ == "__main__":
    app.run(debug=True)
