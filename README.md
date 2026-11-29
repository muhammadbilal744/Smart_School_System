# Smart_School_System
## Smart School Management System

A web-based school management system built as a DBMS semester project.
It manages students, teachers, attendance, fees, exams and results for one school.

**Status:** In progress. The database is ready. The Flask web application is the next step.

### Features (Version 1)
- Two roles: Administrator and Teacher
- Student and teacher records, classes, sections, subjects
- Enrollment per academic session
- Daily attendance (Present, Absent, Late, Leave)
- Fee invoices, partial payments and outstanding balances
- Exams with subject-wise marks and configurable grading policies
- Reports: fee defaulters, attendance percentage, results with grades, class toppers
- Audit log for payment and result changes

### Tech Stack
- Database: PostgreSQL
- Backend: Python and Flask
- Frontend: HTML, CSS and JavaScript

### Database Design
- 21 tables, designed for one school per installation
- Rules are enforced by the database: primary keys, foreign keys, UNIQUE and CHECK constraints
- Grades are never stored. They are calculated from the grading policy linked to each exam
- Fee balance and payment status are calculated from invoices and payments, never typed in

### Project Structure
```
database/
  schema.sql     21 tables and constraints
  seed.sql       sample data for one school (36 students)
  views.sql      3 views (invoice balance, student result, monthly attendance)
  queries.sql    10 report queries
docs/            ER diagram
app.py           Flask application (in progress)
templates/       HTML pages
static/          CSS and JavaScript
```

### How to Set Up the Database
1. Install PostgreSQL.
2. Create a database named `school_db`.
3. Run the files in this order:
```
psql -U postgres -d school_db -f database/schema.sql
psql -U postgres -d school_db -f database/seed.sql
psql -U postgres -d school_db -f database/views.sql
```
4. Open `database/queries.sql` and run the queries one by one.

Sample logins (sample data only): `admin` / `admin123`, `teacher1` / `teacher123`.

### Roadmap
- [x] Requirements (SRS)
- [x] ER diagram
- [x] Database schema
- [x] Sample data
- [x] Views and report queries
- [ ] Triggers (payment balance, result validation, audit log)
- [ ] Flask backend and login
- [ ] Web pages
- [ ] Testing

## Author
Muhammad Bilal, BS Data Science, The Islamia University of Bahawalpur
