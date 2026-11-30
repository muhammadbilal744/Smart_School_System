-- ============================================================
-- Smart School Management System - views.sql  (Step 7)
-- Run AFTER schema.sql and seed.sql. Run this BEFORE queries.sql.
-- A view is a saved SELECT. It stores no data, it always shows
-- the latest data from the real tables.
-- ============================================================

-- ------------------------------------------------------------
-- View 1: invoice balance and status  (FR-07.4)
-- Balance and status are NEVER stored, they are calculated here.
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW v_invoice_balance AS
SELECT i.invoice_id,
       e.student_id,
       s.admission_no,
       s.name AS student_name,
       c.name AS fee_category,
       i.billing_month,
       i.due_date,
       i.amount,
       COALESCE(SUM(p.amount_paid), 0)                AS paid,
       i.amount - COALESCE(SUM(p.amount_paid), 0)     AS balance,
       CASE
           WHEN COALESCE(SUM(p.amount_paid), 0) = 0        THEN 'Unpaid'
           WHEN COALESCE(SUM(p.amount_paid), 0) < i.amount THEN 'Partial'
           ELSE 'Paid'
       END AS status
FROM fee_invoice i
JOIN enrollment e   ON e.enrollment_id = i.enrollment_id
JOIN student s      ON s.student_id = e.student_id
JOIN fee_category c ON c.fee_category_id = i.fee_category_id
LEFT JOIN payment p ON p.invoice_id = i.invoice_id
GROUP BY i.invoice_id, e.student_id, s.admission_no, s.name, c.name;

-- ------------------------------------------------------------
-- View 2: student result with grade  (FR-08.7, FR-08.8, FR-08.9)
-- The grade is worked out here from the grading policy that is
-- linked to the exam. It is never stored in the result table.
-- An absent subject counts as 0 marks, but its total marks still count.
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW v_student_result AS
WITH totals AS (
    SELECT x.exam_id,
           x.name AS exam_name,
           x.class_id,
           x.policy_id,
           r.enrollment_id,
           SUM(COALESCE(r.marks_obtained, 0)) AS marks_obtained,
           SUM(es.total_marks)                AS total_marks
    FROM result r
    JOIN exam_subject es ON es.exam_subject_id = r.exam_subject_id
    JOIN exam x          ON x.exam_id = es.exam_id
    GROUP BY x.exam_id, x.name, x.class_id, x.policy_id, r.enrollment_id
)
SELECT t.exam_id,
       t.exam_name,
       t.enrollment_id,
       s.student_id,
       s.admission_no,
       s.name        AS student_name,
       cl.name       AS class_name,
       sec.name      AS section_name,
       t.marks_obtained,
       t.total_marks,
       ROUND(100.0 * t.marks_obtained / t.total_marks, 2) AS percentage,
       g.grade_name  AS grade
FROM totals t
JOIN enrollment e ON e.enrollment_id = t.enrollment_id
JOIN student s    ON s.student_id = e.student_id
JOIN section sec  ON sec.section_id = e.section_id
JOIN class cl     ON cl.class_id = t.class_id
LEFT JOIN grade_scale g
       ON g.policy_id = t.policy_id
      AND ROUND(100.0 * t.marks_obtained / t.total_marks, 2) BETWEEN g.min_percent AND g.max_percent;

-- ------------------------------------------------------------
-- View 3: monthly attendance percentage per student  (FR-06.5)
-- Present and Late count as attended. Absent and Leave do not.
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW v_attendance_monthly AS
SELECT e.enrollment_id,
       s.student_id,
       s.admission_no,
       s.name   AS student_name,
       cl.name  AS class_name,
       sec.name AS section_name,
       DATE_TRUNC('month', a.attendance_date)::date AS month,
       COUNT(*) AS school_days,
       COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late')) AS days_attended,
       ROUND(100.0 * COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late')) / COUNT(*), 1) AS attendance_percent
FROM attendance a
JOIN attendance_status st ON st.status_id = a.status_id
JOIN enrollment e         ON e.enrollment_id = a.enrollment_id
JOIN student s            ON s.student_id = e.student_id
JOIN section sec          ON sec.section_id = e.section_id
JOIN class cl             ON cl.class_id = sec.class_id
GROUP BY e.enrollment_id, s.student_id, s.admission_no, s.name, cl.name, sec.name,
         DATE_TRUNC('month', a.attendance_date);

-- Quick check (run these after creating the views):
-- SELECT * FROM v_invoice_balance WHERE status <> 'Paid' ORDER BY balance DESC;
-- SELECT * FROM v_student_result ORDER BY percentage DESC;
-- SELECT * FROM v_attendance_monthly ORDER BY attendance_percent;