"-- ============================================================
-- Smart School Management System - queries.sql  (Step 7)
-- Run views.sql FIRST (Q5 and Q10 use the views).
-- Run one query at a time: select it, then press F5.
-- ============================================================

-- ------------------------------------------------------------
-- Q1. Fee defaulters: October tuition, with the balance still due
--     (JOIN, LEFT JOIN, GROUP BY, HAVING)
-- ------------------------------------------------------------
SELECT s.admission_no,
       s.name,
       cl.name  AS class,
       sec.name AS section,
       i.amount,
       COALESCE(SUM(p.amount_paid), 0)            AS paid,
       i.amount - COALESCE(SUM(p.amount_paid), 0) AS balance
FROM fee_invoice i
JOIN enrollment e   ON e.enrollment_id = i.enrollment_id
JOIN student s      ON s.student_id = e.student_id
JOIN section sec    ON sec.section_id = e.section_id
JOIN class cl       ON cl.class_id = sec.class_id
JOIN fee_category c ON c.fee_category_id = i.fee_category_id
LEFT JOIN payment p ON p.invoice_id = i.invoice_id
WHERE c.name = 'Monthly Tuition'
  AND i.billing_month = '2026-10-01'
GROUP BY i.invoice_id, s.admission_no, s.name, cl.name, sec.name
HAVING i.amount - COALESCE(SUM(p.amount_paid), 0) > 0
ORDER BY balance DESC, s.name;

-- ------------------------------------------------------------
-- Q2. Students whose November attendance is below 90 percent
--     (GROUP BY, FILTER, HAVING)
-- ------------------------------------------------------------
SELECT s.admission_no,
       s.name,
       cl.name  AS class,
       sec.name AS section,
       COUNT(*) AS school_days,
       COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late')) AS days_attended,
       ROUND(100.0 * COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late')) / COUNT(*), 1) AS attendance_percent
FROM attendance a
JOIN attendance_status st ON st.status_id = a.status_id
JOIN enrollment e         ON e.enrollment_id = a.enrollment_id
JOIN student s            ON s.student_id = e.student_id
JOIN section sec          ON sec.section_id = e.section_id
JOIN class cl             ON cl.class_id = sec.class_id
WHERE a.attendance_date BETWEEN '2026-11-01' AND '2026-11-30'
GROUP BY e.enrollment_id, s.admission_no, s.name, cl.name, sec.name
HAVING 100.0 * COUNT(*) FILTER (WHERE st.name IN ('Present', 'Late')) / COUNT(*) < 90
ORDER BY attendance_percent, s.name;

-- ------------------------------------------------------------
-- Q3. Daily attendance summary for every section on 10 Nov 2026
-- ------------------------------------------------------------
SELECT cl.name  AS class,
       sec.name AS section,
       COUNT(*) FILTER (WHERE st.name = 'Present') AS present,
       COUNT(*) FILTER (WHERE st.name = 'Absent')  AS absent,
       COUNT(*) FILTER (WHERE st.name = 'Late')    AS late,
       COUNT(*) FILTER (WHERE st.name = 'Leave')   AS on_leave
FROM attendance a
JOIN attendance_status st ON st.status_id = a.status_id
JOIN enrollment e         ON e.enrollment_id = a.enrollment_id
JOIN section sec          ON sec.section_id = e.section_id
JOIN class cl             ON cl.class_id = sec.class_id
WHERE a.attendance_date = '2026-11-10'
GROUP BY cl.name, sec.name
ORDER BY cl.name, sec.name;

-- ------------------------------------------------------------
-- Q4. Result card of one student (subject-wise marks and grade)
--     Change the admission number to see another student.
-- ------------------------------------------------------------
SELECT sub.name AS subject,
       CASE WHEN r.is_absent THEN 'Absent' ELSE r.marks_obtained::text END AS marks,
       es.total_marks,
       g.grade_name AS grade
FROM result r
JOIN exam_subject es ON es.exam_subject_id = r.exam_subject_id
JOIN exam x          ON x.exam_id = es.exam_id
JOIN subject sub     ON sub.subject_id = es.subject_id
JOIN enrollment e    ON e.enrollment_id = r.enrollment_id
JOIN student s       ON s.student_id = e.student_id
LEFT JOIN grade_scale g
       ON g.policy_id = x.policy_id
      AND NOT r.is_absent
      AND ROUND(100.0 * r.marks_obtained / es.total_marks, 2) BETWEEN g.min_percent AND g.max_percent
WHERE s.admission_no = 'S-2026-001'
  AND x.name = 'Midterm 2026'
ORDER BY sub.subject_id;

-- ------------------------------------------------------------
-- Q5. Top 3 students of every class in the Midterm
--     (window function RANK, subquery, view)
-- ------------------------------------------------------------
SELECT class_name, position, student_name, section_name, marks_obtained, total_marks, percentage, grade
FROM (
    SELECT class_name, section_name, student_name, marks_obtained, total_marks, percentage, grade,
           RANK() OVER (PARTITION BY class_name ORDER BY percentage DESC) AS position
    FROM v_student_result
) ranked
WHERE position <= 3
ORDER BY class_name, position;

-- ------------------------------------------------------------
-- Q6. Which classes does each teacher teach?
-- ------------------------------------------------------------
SELECT t.name AS teacher,
       sub.name AS subject,
       cl.name  AS class,
       sec.name AS section
FROM teaching_assignment ta
JOIN teacher t        ON t.teacher_id = ta.teacher_id
JOIN subject sub      ON sub.subject_id = ta.subject_id
JOIN section sec      ON sec.section_id = ta.section_id
JOIN class cl         ON cl.class_id = sec.class_id
JOIN academic_session ses ON ses.session_id = ta.session_id
WHERE ses.name = '2026-2027'
ORDER BY t.name, sub.name, cl.name, sec.name;

-- ------------------------------------------------------------
-- Q7. Fee collection report by month: invoiced, collected, outstanding
--     (subquery in the FROM clause)
-- ------------------------------------------------------------
SELECT i.billing_month,
       SUM(i.amount)                                   AS invoiced,
       COALESCE(SUM(pp.paid), 0)                       AS collected,
       SUM(i.amount) - COALESCE(SUM(pp.paid), 0)       AS outstanding
FROM fee_invoice i
LEFT JOIN (SELECT invoice_id, SUM(amount_paid) AS paid
           FROM payment
           GROUP BY invoice_id) pp ON pp.invoice_id = i.invoice_id
GROUP BY i.billing_month
ORDER BY i.billing_month;

-- ------------------------------------------------------------
-- Q8. Average marks per subject in every class (absent students left out)
-- ------------------------------------------------------------
SELECT cl.name  AS class,
       sub.name AS subject,
       es.total_marks,
       ROUND(AVG(r.marks_obtained), 1) AS average_marks,
       MAX(r.marks_obtained)           AS highest,
       MIN(r.marks_obtained)           AS lowest
FROM result r
JOIN exam_subject es ON es.exam_subject_id = r.exam_subject_id
JOIN exam x          ON x.exam_id = es.exam_id
JOIN class cl        ON cl.class_id = x.class_id
JOIN subject sub     ON sub.subject_id = es.subject_id
WHERE NOT r.is_absent
GROUP BY cl.name, sub.name, es.total_marks, sub.subject_id
ORDER BY cl.name, sub.subject_id;

-- ------------------------------------------------------------
-- Q9. Academic history of one student (all sessions)  (FR-03.7)
-- ------------------------------------------------------------
SELECT s.admission_no, s.name, ses.name AS session, cl.name AS class, sec.name AS section, e.roll_no
FROM student s
JOIN enrollment e        ON e.student_id = s.student_id
JOIN academic_session ses ON ses.session_id = e.session_id
JOIN section sec         ON sec.section_id = e.section_id
JOIN class cl            ON cl.class_id = sec.class_id
WHERE s.admission_no = 'S-2026-001'
ORDER BY ses.start_date;

-- ------------------------------------------------------------
-- Q10. Students who have unpaid or partly paid fees in more than one month
--      (view + subquery with IN)
-- ------------------------------------------------------------
SELECT s.admission_no, s.name
FROM student s
WHERE s.student_id IN (
    SELECT student_id
    FROM v_invoice_balance
    WHERE fee_category = 'Monthly Tuition'
      AND status <> 'Paid'
    GROUP BY student_id
    HAVING COUNT(DISTINCT billing_month) > 1
)
ORDER BY s.name;
