# app.py - Flask application (slice 2: login, roles, dashboard, students)
import os
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import check_password_hash

from database import query_all, query_one   # (importing database.py also loads the .env file)

app = Flask(__name__)
# The secret key signs the login cookie. Put a long random value in .env.
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")


# ------------------------------------------------------------
# Access control (FR-01.3, FR-01.4)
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
# Pages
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


@app.route("/students")
@role_required("admin", "teacher")
def students():
    base_sql = """
        SELECT s.admission_no, s.name, cl.name AS class_name,
               sec.name AS section_name, e.roll_no
        FROM student s
        JOIN enrollment e ON e.student_id = s.student_id
        JOIN section sec  ON sec.section_id = e.section_id
        JOIN class cl     ON cl.class_id = sec.class_id
    """
    order_sql = " ORDER BY cl.name, sec.name, e.roll_no"

    if session["role"] == "admin":
        rows = query_all(base_sql + order_sql)
    else:
        # a teacher sees only the students of the sections assigned to him or her (BR-08)
        rows = query_all(
            base_sql + """
            WHERE EXISTS (SELECT 1 FROM teaching_assignment ta
                          WHERE ta.teacher_id = %s
                            AND ta.section_id = e.section_id
                            AND ta.session_id = e.session_id)
            """ + order_sql,
            (session["teacher_id"],),
        )
    return render_template("students.html", students=rows)


if __name__ == "__main__":
    app.run(debug=True)
