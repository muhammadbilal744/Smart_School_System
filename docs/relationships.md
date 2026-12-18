# Table Relationships

This document lists every relationship in the Smart School Management System database.
It was written from the foreign keys in `Database/schema.sql`: **23 foreign keys** in total,
made up of **1 one-to-one** and **22 one-to-many** relationships.
There is **no direct many-to-many** relationship. Each many-to-many is broken into two
one-to-many relationships by a junction table (see section 3).

## 1. How to read the ER diagram

The diagram (`ER_Diagram/ER_Diagram.png`) uses crow's foot notation. Look at both ends of a line:

| Symbols at the two ends of the line | Meaning |
|---|---|
| straight tick `\|` and three-prong crow's foot | **one-to-many (1:N)** |
| straight tick `\|` and straight tick `\|` | **one-to-one (1:1)** |
| three-prong crow's foot and three-prong crow's foot | many-to-many (M:N). Not used in this database. |

The tick is the "one" side (the parent table). The crow's foot is the "many" side
(the table that holds the foreign key).

## 2. One-to-one (1 relationship)

| Table A | Table B | How it is enforced |
|---|---|---|
| teacher | app_user | `app_user.teacher_id` is UNIQUE. A teacher has at most one login, and a login belongs to at most one teacher. An admin account has no teacher (`teacher_id` is NULL). A CHECK constraint makes sure a teacher account always has a `teacher_id` and an admin account never has one. |

## 3. One-to-many (22 relationships)

| # | One (parent) | Many (child) | Foreign key | Meaning |
|---|---|---|---|---|
| 1 | class | section | section.class_id | A class has many sections (6-A, 6-B). |
| 2 | student | enrollment | enrollment.student_id | A student has one enrollment per academic session. |
| 3 | section | enrollment | enrollment.section_id | A section has many enrolled students. |
| 4 | academic_session | enrollment | enrollment.session_id | A session has many enrollments. |
| 5 | teacher | teaching_assignment | teaching_assignment.teacher_id | A teacher has many assignments. |
| 6 | subject | teaching_assignment | teaching_assignment.subject_id | A subject is taught in many sections. |
| 7 | section | teaching_assignment | teaching_assignment.section_id | A section has many subject teachers. |
| 8 | academic_session | teaching_assignment | teaching_assignment.session_id | Assignments belong to a session. |
| 9 | enrollment | attendance | attendance.enrollment_id | One daily attendance row per student per date. |
| 10 | attendance_status | attendance | attendance.status_id | Present, Absent, Late and Leave are reused by many rows. |
| 11 | enrollment | fee_invoice | fee_invoice.enrollment_id | A student can have many invoices. |
| 12 | fee_category | fee_invoice | fee_invoice.fee_category_id | One category (for example Monthly Tuition) appears on many invoices. |
| 13 | fee_invoice | payment | payment.invoice_id | One invoice can be paid in many instalments. |
| 14 | grading_policy | grade_scale | grade_scale.policy_id | A policy has many grade ranges (A+, A, B ...). |
| 15 | academic_session | exam | exam.session_id | A session has many exams. |
| 16 | class | exam | exam.class_id | An exam is held for one class. |
| 17 | grading_policy | exam | exam.policy_id | The grading policy is fixed when the exam is created. |
| 18 | exam | exam_subject | exam_subject.exam_id | An exam has many subject papers. |
| 19 | subject | exam_subject | exam_subject.subject_id | A subject appears in many exams. |
| 20 | exam_subject | result | result.exam_subject_id | A paper has one result row per student. |
| 21 | enrollment | result | result.enrollment_id | A student has many results. |
| 22 | app_user | audit_log | audit_log.user_id | A user makes many audited changes. |

`school_profile` has no relationships. It holds exactly one row (the school itself), because the system is
designed for one school per installation.

## 4. Many-to-many relationships and their junction tables

A many-to-many relationship cannot be stored directly in a relational database.
Each one is stored in a junction table that holds two or more foreign keys.

| Many-to-many | Junction table | Why |
|---|---|---|
| student and section (per session) | **enrollment** | A student studies in different sections over the years, and a section has many students. UNIQUE (student_id, session_id) allows one enrollment per session. |
| teacher, subject and section | **teaching_assignment** | A teacher teaches many subjects and sections, and a section has many subject teachers. UNIQUE (subject_id, section_id, session_id) allows one teacher per subject per section per session. |
| exam and subject | **exam_subject** | An exam has many subjects, and a subject is in many exams. It also stores `total_marks` for that paper. |
| enrollment and exam_subject | **result** | Marks of each student in each paper. UNIQUE (exam_subject_id, enrollment_id) stops duplicate marks. |
| enrollment and fee_category | **fee_invoice** | Each student gets an invoice for each fee category and month. UNIQUE (enrollment_id, fee_category_id, billing_month) stops duplicate invoices. |

## 5. Summary for the viva

- Total relationships: 23 (1 one-to-one and 22 one-to-many).
- No direct many-to-many exists. Every many-to-many is split by a junction table into two one-to-many
  relationships: `enrollment`, `teaching_assignment`, `exam_subject`, `result` and `fee_invoice`.
- Duplicates are blocked by UNIQUE constraints on every junction table.
