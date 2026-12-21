# Smart School Management System

A web-based school management system built as a Database Management Systems (DBMS) semester project.
It manages students, attendance, fees, exams, marks and results for **one school per installation**.

**Status:** Version 1 is complete. The database, the Flask web application and the database test plan are finished.
Version 2 ideas are listed under [Future Work](#future-work).

---

## Features (Version 1)

- **Two roles:** Administrator and Teacher. A teacher sees only the sections and subjects assigned to him or her.
- **Students:** search, add and edit. A new student is enrolled in a section with the next free roll number.
- **Setup:** manage teachers and logins, classes, sections, subjects and teaching assignments.
- **Academic sessions and promotion:** create sessions and promote selected Active students into a later session; already-enrolled students are skipped.
- **Attendance:** daily sheet (Present, Absent, Late, Leave) and a monthly attendance report per section.
- **Fees:** generate invoices per month, record full or partial payments, print receipts, see defaulters and a collection report.
- **Exams and marks:** create exams with subject-wise total marks, enter marks (or mark a student absent), see results and printable result cards.
- **Grading:** grades are calculated from the grading policy linked to each exam.
- **Audit log:** every payment and result change is recorded with the user, time, old values and new values.
- **CSV exports:** download the full filtered invoice list, students in the current session, fee report, monthly attendance report and results. Exports use a UTF-8 BOM for Excel and neutralize formula-like cell values.
- **Account and request protections:** hashed passwords, password changes, CSRF protection and an in-memory login attempt limit.
- **Pagination:** long lists show 25 rows per page; active filters are preserved while paging.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Database | PostgreSQL 14 or newer (`trigger.sql` uses `CREATE OR REPLACE TRIGGER`) |
| Backend | Python, Flask, psycopg2 |
| Frontend | HTML, CSS, JavaScript (helpers only; the server checks everything again) |

---

## Database Design

- **21 tables**, designed for one school per installation (there is no `school_id` column anywhere).
- **3 views:** invoice balance, student result with grade, monthly attendance percentage.
- **10 report queries** (joins, GROUP BY, HAVING, subqueries, window functions).
- **5 triggers:**
  - a payment cannot be more than the invoice balance (the invoice row is locked, so two payments at the same moment cannot cross the balance);
  - marks cannot be more than the total marks, and a student can only get marks in an exam of his or her own class and session;
  - every payment and result change is written to the audit log;
  - audit log rows can never be changed or deleted.
- Rules are enforced by the database itself: primary keys, foreign keys, UNIQUE, CHECK and EXCLUDE constraints (grade ranges in one policy cannot overlap).
- **Nothing that can be calculated is stored:**
  - grades are worked out from the grading policy;
  - invoice balance and payment status are worked out from invoices and payments.
- The design is in 3NF. Known, documented exceptions: guardian details inside `student`, `fee_invoice.amount` (a copy of the category amount, so old invoices never change), and JSON values in `audit_log`.

---

## Project Structure

```
Database/
  schema.sql      21 tables, constraints and indexes
  seed.sql        sample data for one school (36 students, 3 classes, 6 sections)
  views.sql       3 views
  trigger.sql     5 triggers
  queries.sql     10 report queries
  tests.sql       database tests (they change data, see the warning below)
docs/
  relationships.md  Shows the relationships between the entities
  normalization.md  Explains 1NF, 2NF, 3NF and the documented exceptions
  new_tests.md      Manual test cases for added features
ER_Diagram/
  ER_Diagram.png  ER diagram
  school_db.dbml  diagram source (paste into https://dbdiagram.io)
  ER_Diagram.sql  SQL exported from the diagram
webapp/
  app.py          Flask application and page/API routes
  database.py     the only file that talks to PostgreSQL
  requirements.txt
  .env.example    copy this to .env and fill in your values
  templates/      HTML pages
  static/         CSS and JavaScript
```

---

## How to Set Up

### 1. Create the database

Install PostgreSQL, then create an empty database:

```
psql -U postgres -c "CREATE DATABASE school_db;"
```

### 2. Load the database files (in this order)

Run these from the project folder:

```
psql -U postgres -d school_db -f Database/schema.sql
psql -U postgres -d school_db -f Database/seed.sql
psql -U postgres -d school_db -f Database/views.sql
psql -U postgres -d school_db -f Database/trigger.sql
```

The order matters. `views.sql` needs the tables, and `trigger.sql` must run **after** `seed.sql`
because the audit trigger needs a logged-in user, and the seed data loads the users first.

### 3. Start the web application

```
cd webapp
pip install -r requirements.txt
copy .env.example .env
```

(On Linux or macOS use `cp .env.example .env`.)

Open `.env` and set `DB_PASSWORD` to your PostgreSQL password and `SECRET_KEY` to a long random text. Then:

```
python app.py
```

Open http://127.0.0.1:5000 in your browser.

### Sample logins (sample data only)

| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `admin123` |
| Teacher | `teacher1` to `teacher5` | `teacher123` |

---

## Reset to a Fresh Database

Use this before a demonstration, so the numbers are the same every time.
Close pgAdmin query tabs and stop the Flask app first, then run:

```
psql -U postgres -c "DROP DATABASE IF EXISTS school_db;"
psql -U postgres -c "CREATE DATABASE school_db;"
psql -U postgres -d school_db -f Database/schema.sql
psql -U postgres -d school_db -f Database/seed.sql
psql -U postgres -d school_db -f Database/views.sql
psql -U postgres -d school_db -f Database/trigger.sql
```

---

## Database Tests

`Database/tests.sql` checks the triggers: an overpayment, marks above the total, deleting the audit trail,
and a change with no logged-in user. Run **one test at a time** and compare it with the line that says `EXPECTED`.

> **Warning:** these tests **change data** and add audit rows.
> Do not run them right before a demonstration. Reset the database afterwards (see above).

---

## Pages

| Page | Who can open it |
|---|---|
| Login, logout, dashboard | Admin, Teacher |
| Students (search, CSV export) | Admin, Teacher (teacher sees only own sections) |
| Add and edit student | Admin |
| Teachers and login accounts | Admin |
| Classes, sections, subjects and teaching assignments | Admin |
| Academic sessions and student promotion | Admin |
| Attendance sheet and monthly report (CSV export) | Admin, Teacher (teacher only own sections) |
| Marks entry | Admin, Teacher (teacher only own section and subject) |
| Results and result cards (CSV export) | Admin, Teacher (teacher only own sections) |
| Exams (list and create) | Admin |
| Fees: invoices (CSV export), generate, payment, receipt, reports (CSV export) | Admin |
| Audit log | Admin |

---

## Future Work

These are planned for Version 2 and are not part of Version 1:

- Student and parent portal (a third role)
- Payment correction with a reason, discounts and late fees
- Separate guardian table
- Dashboard charts, timetable, announcements, SMS or WhatsApp fee reminders

---

## Author

Muhammad Bilal, BS Data Science, The Islamia University of Bahawalpur
