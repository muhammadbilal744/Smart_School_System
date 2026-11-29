-- ============================================================
-- Smart School Management System - schema.sql  (Step 5)
-- Database: PostgreSQL.  Run this INSIDE the school_db database.
-- 21 tables. One school per installation (no school_id anywhere).
-- Triggers (payment, result, audit) come later in triggers.sql.
-- ============================================================

-- Needed for the grade_scale overlap rule (EXCLUDE constraint)
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ------------------------------------------------------------
-- School and users
-- ------------------------------------------------------------
CREATE TABLE school_profile (
    id          INT PRIMARY KEY DEFAULT 1,
    name        VARCHAR(150) NOT NULL,
    address     VARCHAR(255),
    phone       VARCHAR(20),
    email       VARCHAR(100),
    CONSTRAINT chk_single_school CHECK (id = 1)            -- BR-01
);

CREATE TABLE teacher (
    teacher_id   SERIAL PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    phone        VARCHAR(20),
    joining_date DATE,
    status       VARCHAR(10) NOT NULL DEFAULT 'Active',
    CONSTRAINT chk_teacher_status CHECK (status IN ('Active', 'Resigned'))
);

CREATE TABLE app_user (
    user_id       SERIAL PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,                   -- store a hash, never the password
    role          VARCHAR(10)  NOT NULL,
    teacher_id    INT UNIQUE REFERENCES teacher(teacher_id),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,           -- BR-09
    CONSTRAINT chk_user_role CHECK (role IN ('admin', 'teacher')),
    -- a teacher account must point to a teacher, an admin account must not
    CONSTRAINT chk_user_teacher_link CHECK (
        (role = 'teacher' AND teacher_id IS NOT NULL) OR
        (role = 'admin'   AND teacher_id IS NULL)
    )
);

-- ------------------------------------------------------------
-- Students
-- ------------------------------------------------------------
CREATE TABLE student (
    student_id     SERIAL PRIMARY KEY,
    admission_no   VARCHAR(20)  NOT NULL UNIQUE,           -- BR-02
    name           VARCHAR(100) NOT NULL,
    father_name    VARCHAR(100),
    dob            DATE,
    gender         VARCHAR(10),
    guardian_name  VARCHAR(100),
    guardian_phone VARCHAR(20),
    address        VARCHAR(255),
    admission_date DATE,
    status         VARCHAR(12) NOT NULL DEFAULT 'Active',
    CONSTRAINT chk_student_gender CHECK (gender IN ('Male', 'Female', 'Other')),
    CONSTRAINT chk_student_status CHECK (status IN ('Active', 'Withdrawn', 'Transferred'))
);

-- ------------------------------------------------------------
-- Academic structure
-- ------------------------------------------------------------
CREATE TABLE academic_session (
    session_id SERIAL PRIMARY KEY,
    name       VARCHAR(20) NOT NULL UNIQUE,                -- example: 2026-2027
    start_date DATE NOT NULL,
    end_date   DATE NOT NULL,
    CONSTRAINT chk_session_dates CHECK (end_date > start_date)
);

CREATE TABLE class (
    class_id SERIAL PRIMARY KEY,
    name     VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE section (
    section_id SERIAL PRIMARY KEY,
    class_id   INT NOT NULL REFERENCES class(class_id),
    name       VARCHAR(20) NOT NULL,
    UNIQUE (class_id, name)
);

CREATE TABLE subject (
    subject_id SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE enrollment (
    enrollment_id SERIAL PRIMARY KEY,
    student_id    INT NOT NULL REFERENCES student(student_id),
    section_id    INT NOT NULL REFERENCES section(section_id),
    session_id    INT NOT NULL REFERENCES academic_session(session_id),
    roll_no       INT,
    UNIQUE (student_id, session_id),                       -- BR-03
    UNIQUE (section_id, session_id, roll_no)
);

CREATE TABLE teaching_assignment (
    assignment_id SERIAL PRIMARY KEY,
    teacher_id    INT NOT NULL REFERENCES teacher(teacher_id),
    subject_id    INT NOT NULL REFERENCES subject(subject_id),
    section_id    INT NOT NULL REFERENCES section(section_id),
    session_id    INT NOT NULL REFERENCES academic_session(session_id),
    -- one teacher per subject, per section, per session
    UNIQUE (subject_id, section_id, session_id)
);

-- ------------------------------------------------------------
-- Attendance
-- ------------------------------------------------------------
CREATE TABLE attendance_status (
    status_id SERIAL PRIMARY KEY,
    name      VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE attendance (
    attendance_id   SERIAL PRIMARY KEY,
    enrollment_id   INT  NOT NULL REFERENCES enrollment(enrollment_id),
    attendance_date DATE NOT NULL,
    status_id       INT  NOT NULL REFERENCES attendance_status(status_id),
    UNIQUE (enrollment_id, attendance_date)                -- BR-04
);

-- ------------------------------------------------------------
-- Fees
-- ------------------------------------------------------------
CREATE TABLE fee_category (
    fee_category_id SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL UNIQUE,
    default_amount  NUMERIC(10,2) NOT NULL,
    CONSTRAINT chk_fee_default CHECK (default_amount >= 0)
);

CREATE TABLE fee_invoice (
    invoice_id      SERIAL PRIMARY KEY,
    enrollment_id   INT NOT NULL REFERENCES enrollment(enrollment_id),
    fee_category_id INT NOT NULL REFERENCES fee_category(fee_category_id),
    billing_month   DATE NOT NULL,                         -- always the 1st of the month
    amount          NUMERIC(10,2) NOT NULL,                -- copied at creation, never follows default_amount (BR-14)
    due_date        DATE NOT NULL,
    CONSTRAINT chk_invoice_amount CHECK (amount > 0),
    CONSTRAINT chk_billing_first_day CHECK (EXTRACT(DAY FROM billing_month) = 1),
    UNIQUE (enrollment_id, fee_category_id, billing_month) -- no duplicate invoices
);

CREATE TABLE payment (
    payment_id  SERIAL PRIMARY KEY,
    invoice_id  INT NOT NULL REFERENCES fee_invoice(invoice_id),   -- BR-06
    amount_paid NUMERIC(10,2) NOT NULL,
    paid_date   DATE NOT NULL,
    method      VARCHAR(15) NOT NULL,
    CONSTRAINT chk_payment_amount CHECK (amount_paid > 0),
    CONSTRAINT chk_payment_method CHECK (method IN ('Cash', 'Bank_Transfer', 'Cheque'))
    -- BR-07 (payment must not exceed balance) is done by a trigger in triggers.sql
);

-- ------------------------------------------------------------
-- Grading and exams
-- ------------------------------------------------------------
CREATE TABLE grading_policy (
    policy_id    SERIAL PRIMARY KEY,
    name         VARCHAR(100) NOT NULL UNIQUE,
    created_date DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE TABLE grade_scale (
    grade_id    SERIAL PRIMARY KEY,
    policy_id   INT NOT NULL REFERENCES grading_policy(policy_id),
    grade_name  VARCHAR(5) NOT NULL,
    min_percent NUMERIC(5,2) NOT NULL,
    max_percent NUMERIC(5,2) NOT NULL,
    UNIQUE (policy_id, grade_name),
    CONSTRAINT chk_grade_range CHECK (
        min_percent >= 0 AND max_percent <= 100 AND min_percent <= max_percent
    ),
    -- ranges inside one policy must not overlap.
    -- Tip: use A+ = 90-100, A = 80-89.99, B = 70-79.99 so there are no gaps.
    CONSTRAINT excl_grade_overlap EXCLUDE USING gist (
        policy_id WITH =,
        numrange(min_percent, max_percent, '[]') WITH &&
    )
);

CREATE TABLE exam (
    exam_id    SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    exam_type  VARCHAR(30),
    session_id INT NOT NULL REFERENCES academic_session(session_id),
    class_id   INT NOT NULL REFERENCES class(class_id),
    policy_id  INT NOT NULL REFERENCES grading_policy(policy_id),  -- BR-13
    UNIQUE (session_id, class_id, name)
);

CREATE TABLE exam_subject (
    exam_subject_id SERIAL PRIMARY KEY,
    exam_id         INT NOT NULL REFERENCES exam(exam_id),
    subject_id      INT NOT NULL REFERENCES subject(subject_id),
    total_marks     INT NOT NULL,
    CONSTRAINT chk_total_marks CHECK (total_marks > 0),
    UNIQUE (exam_id, subject_id)
);

CREATE TABLE result (
    result_id       SERIAL PRIMARY KEY,
    exam_subject_id INT NOT NULL REFERENCES exam_subject(exam_subject_id),
    enrollment_id   INT NOT NULL REFERENCES enrollment(enrollment_id),
    marks_obtained  NUMERIC(6,2),                          -- NULL when absent
    is_absent       BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (exam_subject_id, enrollment_id),
    CONSTRAINT chk_result_marks CHECK (
        (is_absent = TRUE  AND marks_obtained IS NULL) OR
        (is_absent = FALSE AND marks_obtained IS NOT NULL AND marks_obtained >= 0)
    )
    -- marks <= total_marks and "student belongs to this exam's class and session"
    -- need a trigger (they look at other tables). See triggers.sql.
);

-- ------------------------------------------------------------
-- Audit
-- ------------------------------------------------------------
CREATE TABLE audit_log (
    audit_id   BIGSERIAL PRIMARY KEY,
    user_id    INT NOT NULL REFERENCES app_user(user_id),  -- NOT NULL so a missing user fails loudly
    table_name VARCHAR(50) NOT NULL,
    record_id  INT NOT NULL,
    action     VARCHAR(6) NOT NULL,
    old_values JSONB,
    new_values JSONB,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_audit_action CHECK (action IN ('INSERT', 'UPDATE', 'DELETE'))
);

-- ------------------------------------------------------------
-- Indexes for common searches (NFR-03)
-- ------------------------------------------------------------
CREATE INDEX idx_student_name       ON student(name);
CREATE INDEX idx_enrollment_section ON enrollment(section_id, session_id);
CREATE INDEX idx_payment_invoice    ON payment(invoice_id);
CREATE INDEX idx_result_enrollment  ON result(enrollment_id);

-- ------------------------------------------------------------
-- Fixed reference data
-- ------------------------------------------------------------
INSERT INTO attendance_status (name) VALUES
    ('Present'), ('Absent'), ('Late'), ('Leave');

select *from section;