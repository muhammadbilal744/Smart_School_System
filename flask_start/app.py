# app.py - Flask application (first slice: browser -> Flask -> PostgreSQL)
from flask import Flask, render_template
from database import query_all

app = Flask(__name__)


@app.route("/")
def home():
    return "Smart School Management System is running"


@app.route("/students")
def students():
    rows = query_all("""
        SELECT s.admission_no, s.name, cl.name AS class_name,
               sec.name AS section_name, e.roll_no
        FROM student s
        JOIN enrollment e ON e.student_id = s.student_id
        JOIN section sec  ON sec.section_id = e.section_id
        JOIN class cl     ON cl.class_id = sec.class_id
        ORDER BY cl.name, sec.name, e.roll_no
    """)
    return render_template("students.html", students=rows)


if __name__ == "__main__":
    app.run(debug=True)
