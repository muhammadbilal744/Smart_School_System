-- ============================================================
-- Smart School Management System - seed.sql  (Step 6)
-- Sample data for ONE school. Run AFTER schema.sql, on a fresh database.
-- Run this BEFORE you create the triggers (triggers.sql), because the
-- audit trigger needs a logged-in user that does not exist yet.
--
-- Logins (passwords are real hashes, made with Flask's werkzeug):
--   admin     / admin123
--   teacher1..teacher5 / teacher123
-- ============================================================

-- ---------- School ----------
INSERT INTO school_profile (name, address, phone, email) VALUES
    ('Sample Model School', 'Model Town, Bahawalpur', '062-1234567', 'info@samplemodelschool.pk');

-- ---------- Teachers (5) ----------
INSERT INTO teacher (name, phone, joining_date) VALUES
    ('Ayesha Siddiqui',  '0300-2000001', '2020-04-01'),
    ('Imran Hussain',    '0300-2000002', '2019-04-01'),
    ('Farhan Ahmed',     '0300-2000003', '2021-08-15'),
    ('Sana Malik',       '0300-2000004', '2022-04-01'),
    ('Tariq Mehmood',    '0300-2000005', '2018-04-01');

-- ---------- Users (1 admin + 5 teachers) ----------
INSERT INTO app_user (username, password_hash, role, teacher_id) VALUES
    ('admin',    'scrypt:32768:8:1$4fbHiFbsEaZi5uPs$8f567fc4d93ac845c093769792b7966f884d6657495a2a2b5821d72c1587105c07917bfd8e766ccd742c753402e31478e814cace603feab432372a8a417eb644', 'admin', NULL),
    ('teacher1', 'scrypt:32768:8:1$as128RGMlapyc28s$b88aab0a8fdb4bbdea8e2510a359be3a891894b77c1f8ae17807437e6576a570eb8096090747e543c35c3584796045b9a2647db208c5a08ca97a9db1fa45e41b', 'teacher', 1),
    ('teacher2', 'scrypt:32768:8:1$as128RGMlapyc28s$b88aab0a8fdb4bbdea8e2510a359be3a891894b77c1f8ae17807437e6576a570eb8096090747e543c35c3584796045b9a2647db208c5a08ca97a9db1fa45e41b', 'teacher', 2),
    ('teacher3', 'scrypt:32768:8:1$as128RGMlapyc28s$b88aab0a8fdb4bbdea8e2510a359be3a891894b77c1f8ae17807437e6576a570eb8096090747e543c35c3584796045b9a2647db208c5a08ca97a9db1fa45e41b', 'teacher', 3),
    ('teacher4', 'scrypt:32768:8:1$as128RGMlapyc28s$b88aab0a8fdb4bbdea8e2510a359be3a891894b77c1f8ae17807437e6576a570eb8096090747e543c35c3584796045b9a2647db208c5a08ca97a9db1fa45e41b', 'teacher', 4),
    ('teacher5', 'scrypt:32768:8:1$as128RGMlapyc28s$b88aab0a8fdb4bbdea8e2510a359be3a891894b77c1f8ae17807437e6576a570eb8096090747e543c35c3584796045b9a2647db208c5a08ca97a9db1fa45e41b', 'teacher', 5);

-- ---------- Academic structure ----------
INSERT INTO academic_session (name, start_date, end_date) VALUES
    ('2026-2027', '2026-04-01', '2027-03-31');

INSERT INTO class (name) VALUES ('Class 6'), ('Class 7'), ('Class 8');

-- section ids will be: 1 = 6-A, 2 = 6-B, 3 = 7-A, 4 = 7-B, 5 = 8-A, 6 = 8-B
INSERT INTO section (class_id, name) VALUES
    (1, 'A'), (1, 'B'),
    (2, 'A'), (2, 'B'),
    (3, 'A'), (3, 'B');

-- subject ids: 1 English, 2 Urdu, 3 Mathematics, 4 Science, 5 Islamiyat, 6 Social Studies
INSERT INTO subject (name) VALUES
    ('English'), ('Urdu'), ('Mathematics'), ('Science'), ('Islamiyat'), ('Social Studies');

-- ---------- Students (36) ----------
INSERT INTO student (admission_no, name, father_name, dob, gender, guardian_name, guardian_phone, address, admission_date) VALUES
    ('S-2026-001', 'Ali Raza',          'Muhammad Raza',    '2014-03-14', 'Male',   'Muhammad Raza',    '0301-1000001', 'Bahawalpur', '2024-04-01'),
    ('S-2026-002', 'Fatima Noor',       'Noor Ahmed',       '2014-07-02', 'Female', 'Noor Ahmed',       '0301-1000002', 'Bahawalpur', '2024-04-01'),
    ('S-2026-003', 'Hamza Khan',        'Aslam Khan',       '2014-01-21', 'Male',   'Aslam Khan',       '0301-1000003', 'Bahawalpur', '2024-04-01'),
    ('S-2026-004', 'Zainab Bibi',       'Abdul Rehman',     '2014-09-10', 'Female', 'Abdul Rehman',     '0301-1000004', 'Bahawalpur', '2024-04-01'),
    ('S-2026-005', 'Usman Ghani',       'Ghani Ahmed',      '2014-05-25', 'Male',   'Ghani Ahmed',      '0301-1000005', 'Bahawalpur', '2024-04-01'),
    ('S-2026-006', 'Maryam Iqbal',      'Iqbal Hussain',    '2014-11-30', 'Female', 'Iqbal Hussain',    '0301-1000006', 'Bahawalpur', '2024-04-01'),
    ('S-2026-007', 'Bilal Ahmed',       'Ahmed Yar',        '2014-02-08', 'Male',   'Ahmed Yar',        '0301-1000007', 'Bahawalpur', '2024-04-01'),
    ('S-2026-008', 'Hira Fatima',       'Fayyaz Ali',       '2014-06-17', 'Female', 'Fayyaz Ali',       '0301-1000008', 'Bahawalpur', '2024-04-01'),
    ('S-2026-009', 'Saad Mehmood',      'Mehmood Alam',     '2014-08-04', 'Male',   'Mehmood Alam',     '0301-1000009', 'Bahawalpur', '2024-04-01'),
    ('S-2026-010', 'Areeba Tariq',      'Tariq Javed',      '2014-12-12', 'Female', 'Tariq Javed',      '0301-1000010', 'Bahawalpur', '2024-04-01'),
    ('S-2026-011', 'Danish Iqbal',      'Iqbal Shah',       '2014-04-19', 'Male',   'Iqbal Shah',       '0301-1000011', 'Bahawalpur', '2024-04-01'),
    ('S-2026-012', 'Laiba Aslam',       'Aslam Pervez',     '2014-10-05', 'Female', 'Aslam Pervez',     '0301-1000012', 'Bahawalpur', '2024-04-01'),
    ('S-2026-013', 'Rizwan Haider',     'Haider Ali',       '2013-03-03', 'Male',   'Haider Ali',       '0301-1000013', 'Bahawalpur', '2023-04-01'),
    ('S-2026-014', 'Sana Yousaf',       'Yousaf Raza',      '2013-07-22', 'Female', 'Yousaf Raza',      '0301-1000014', 'Bahawalpur', '2023-04-01'),
    ('S-2026-015', 'Hassan Abbas',      'Abbas Khan',       '2013-01-15', 'Male',   'Abbas Khan',       '0301-1000015', 'Bahawalpur', '2023-04-01'),
    ('S-2026-016', 'Nimra Shahid',      'Shahid Mahmood',   '2013-09-28', 'Female', 'Shahid Mahmood',   '0301-1000016', 'Bahawalpur', '2023-04-01'),
    ('S-2026-017', 'Talha Farooq',      'Farooq Ahmed',     '2013-05-11', 'Male',   'Farooq Ahmed',     '0301-1000017', 'Bahawalpur', '2023-04-01'),
    ('S-2026-018', 'Iqra Nadeem',       'Nadeem Akhtar',    '2013-11-06', 'Female', 'Nadeem Akhtar',    '0301-1000018', 'Bahawalpur', '2023-04-01'),
    ('S-2026-019', 'Junaid Anwar',      'Anwar Ali',        '2013-02-27', 'Male',   'Anwar Ali',        '0301-1000019', 'Bahawalpur', '2023-04-01'),
    ('S-2026-020', 'Mahnoor Zahid',     'Zahid Hussain',    '2013-06-09', 'Female', 'Zahid Hussain',    '0301-1000020', 'Bahawalpur', '2023-04-01'),
    ('S-2026-021', 'Kamran Latif',      'Latif Ahmed',      '2013-08-18', 'Male',   'Latif Ahmed',      '0301-1000021', 'Bahawalpur', '2023-04-01'),
    ('S-2026-022', 'Rabia Sultan',      'Sultan Mirza',     '2013-12-01', 'Female', 'Sultan Mirza',     '0301-1000022', 'Bahawalpur', '2023-04-01'),
    ('S-2026-023', 'Ahsan Riaz',        'Riaz Ahmed',       '2013-04-23', 'Male',   'Riaz Ahmed',       '0301-1000023', 'Bahawalpur', '2023-04-01'),
    ('S-2026-024', 'Eman Fatima',       'Zubair Ali',       '2013-10-14', 'Female', 'Zubair Ali',       '0301-1000024', 'Bahawalpur', '2023-04-01'),
    ('S-2026-025', 'Shahzaib Butt',     'Butt Sahib',       '2012-03-07', 'Male',   'Butt Sahib',       '0301-1000025', 'Bahawalpur', '2022-04-01'),
    ('S-2026-026', 'Anum Rashid',       'Rashid Mehmood',   '2012-07-19', 'Female', 'Rashid Mehmood',   '0301-1000026', 'Bahawalpur', '2022-04-01'),
    ('S-2026-027', 'Faizan Qureshi',    'Qureshi Ahmed',    '2012-01-30', 'Male',   'Qureshi Ahmed',    '0301-1000027', 'Bahawalpur', '2022-04-01'),
    ('S-2026-028', 'Sidra Parveen',     'Parvez Iqbal',     '2012-09-02', 'Female', 'Parvez Iqbal',     '0301-1000028', 'Bahawalpur', '2022-04-01'),
    ('S-2026-029', 'Waqas Javed',       'Javed Akhtar',     '2012-05-16', 'Male',   'Javed Akhtar',     '0301-1000029', 'Bahawalpur', '2022-04-01'),
    ('S-2026-030', 'Hafsa Naeem',       'Naeem Ullah',      '2012-11-24', 'Female', 'Naeem Ullah',      '0301-1000030', 'Bahawalpur', '2022-04-01'),
    ('S-2026-031', 'Arslan Chaudhry',   'Chaudhry Nazir',   '2012-02-13', 'Male',   'Chaudhry Nazir',   '0301-1000031', 'Bahawalpur', '2022-04-01'),
    ('S-2026-032', 'Kinza Aslam',       'Aslam Baig',       '2012-06-26', 'Female', 'Aslam Baig',       '0301-1000032', 'Bahawalpur', '2022-04-01'),
    ('S-2026-033', 'Moin Ahmad',        'Ahmad Din',        '2012-08-08', 'Male',   'Ahmad Din',        '0301-1000033', 'Bahawalpur', '2022-04-01'),
    ('S-2026-034', 'Aliza Hameed',      'Hameed Khan',      '2012-12-20', 'Female', 'Hameed Khan',      '0301-1000034', 'Bahawalpur', '2022-04-01'),
    ('S-2026-035', 'Noman Sheikh',      'Sheikh Rafiq',     '2012-04-04', 'Male',   'Sheikh Rafiq',     '0301-1000035', 'Bahawalpur', '2022-04-01'),
    ('S-2026-036', 'Zara Imtiaz',       'Imtiaz Ahmed',     '2012-10-29', 'Female', 'Imtiaz Ahmed',     '0301-1000036', 'Bahawalpur', '2022-04-01');

-- ---------- Enrollment: 6 students per section, roll numbers 1..6 ----------
-- student 1-6 -> section 1, 7-12 -> section 2, ... 31-36 -> section 6
INSERT INTO enrollment (student_id, section_id, session_id, roll_no)
SELECT student_id,
       ((student_id - 1) / 6) + 1,
       1,
       ((student_id - 1) % 6) + 1
FROM student;

-- ---------- Teaching assignments (every teacher teaches in all 6 sections) ----------
-- Ayesha: English | Imran: Urdu + Islamiyat | Farhan: Mathematics | Sana: Science | Tariq: Social Studies
INSERT INTO teaching_assignment (teacher_id, subject_id, section_id, session_id)
SELECT t.teacher_id, t.subject_id, s.section_id, 1
FROM (VALUES (1, 1), (2, 2), (3, 3), (4, 4), (2, 5), (5, 6)) AS t(teacher_id, subject_id)
CROSS JOIN section s;

-- ---------- Attendance: November 2026, Monday to Friday (2 Nov - 27 Nov = 20 school days) ----------
-- Pattern is fixed (not random) so results are the same every time.
INSERT INTO attendance (enrollment_id, attendance_date, status_id)
SELECT e.enrollment_id,
       d::date,
       (SELECT status_id FROM attendance_status WHERE name =
            CASE (e.enrollment_id * 7 + EXTRACT(DAY FROM d)::int * 3) % 20
                WHEN 0 THEN 'Absent'
                WHEN 1 THEN 'Leave'
                WHEN 2 THEN 'Late'
                ELSE 'Present'
            END)
FROM enrollment e
CROSS JOIN generate_series('2026-11-02'::date, '2026-11-27'::date, '1 day') AS d
WHERE EXTRACT(ISODOW FROM d) BETWEEN 1 AND 5;

-- ---------- Fee categories ----------
INSERT INTO fee_category (name, default_amount) VALUES
    ('Monthly Tuition', 2500.00),
    ('Exam Fee',         500.00),
    ('Annual Charges',  3000.00);

-- ---------- Invoices: tuition for Oct and Nov, exam fee for Nov (all 36 students) ----------
INSERT INTO fee_invoice (enrollment_id, fee_category_id, billing_month, amount, due_date)
SELECT e.enrollment_id, c.fee_category_id, m.billing_month, c.default_amount, m.billing_month + 9
FROM enrollment e
JOIN (VALUES ('Monthly Tuition', DATE '2026-10-01'),
             ('Monthly Tuition', DATE '2026-11-01'),
             ('Exam Fee',        DATE '2026-11-01')) AS m(cat_name, billing_month) ON TRUE
JOIN fee_category c ON c.name = m.cat_name;

-- ---------- Payments ----------
-- October tuition:
--   students whose id is a multiple of 6  -> paid nothing (defaulters)
--   students whose id is a multiple of 4  -> paid part (1000)
--   everyone else                         -> paid in full (2500)
INSERT INTO payment (invoice_id, amount_paid, paid_date, method)
SELECT i.invoice_id,
       CASE WHEN e.student_id % 4 = 0 THEN 1000.00 ELSE i.amount END,
       DATE '2026-10-05',
       CASE WHEN e.student_id % 2 = 0 THEN 'Cash' ELSE 'Bank_Transfer' END
FROM fee_invoice i
JOIN enrollment e   ON e.enrollment_id = i.enrollment_id
JOIN fee_category c ON c.fee_category_id = i.fee_category_id
WHERE c.name = 'Monthly Tuition'
  AND i.billing_month = DATE '2026-10-01'
  AND e.student_id % 6 <> 0;

-- A second part-payment for some students who paid 1000 (multiples of 8)
INSERT INTO payment (invoice_id, amount_paid, paid_date, method)
SELECT i.invoice_id, 500.00, DATE '2026-10-20', 'Cash'
FROM fee_invoice i
JOIN enrollment e   ON e.enrollment_id = i.enrollment_id
JOIN fee_category c ON c.fee_category_id = i.fee_category_id
WHERE c.name = 'Monthly Tuition'
  AND i.billing_month = DATE '2026-10-01'
  AND e.student_id % 8 = 0;

-- November tuition: first 20 students paid in full, the rest have not paid yet
INSERT INTO payment (invoice_id, amount_paid, paid_date, method)
SELECT i.invoice_id, i.amount, DATE '2026-11-08',
       CASE WHEN e.student_id % 2 = 0 THEN 'Cash' ELSE 'Bank_Transfer' END
FROM fee_invoice i
JOIN enrollment e   ON e.enrollment_id = i.enrollment_id
JOIN fee_category c ON c.fee_category_id = i.fee_category_id
WHERE c.name = 'Monthly Tuition'
  AND i.billing_month = DATE '2026-11-01'
  AND e.student_id <= 20;

-- ---------- Grading policy ----------
INSERT INTO grading_policy (name, created_date) VALUES ('Policy 2026', '2026-04-01');

INSERT INTO grade_scale (policy_id, grade_name, min_percent, max_percent) VALUES
    (1, 'A+', 90.00, 100.00),
    (1, 'A',  80.00,  89.99),
    (1, 'B',  70.00,  79.99),
    (1, 'C',  60.00,  69.99),
    (1, 'D',  50.00,  59.99),
    (1, 'F',   0.00,  49.99);

-- ---------- Exams: one Midterm per class (ids 1, 2, 3) ----------
INSERT INTO exam (name, exam_type, session_id, class_id, policy_id)
SELECT 'Midterm 2026', 'Midterm', 1, class_id, 1 FROM class;

-- Each exam has the same 6 subjects. Islamiyat and Social Studies are out of 50.
INSERT INTO exam_subject (exam_id, subject_id, total_marks)
SELECT x.exam_id, s.subject_id,
       CASE WHEN s.name IN ('Islamiyat', 'Social Studies') THEN 50 ELSE 100 END
FROM exam x
CROSS JOIN subject s;

-- ---------- Results ----------
-- Marks follow a fixed pattern between about 35% and 94% of the total marks.
-- A few students are marked absent (marks stay NULL).
INSERT INTO result (exam_subject_id, enrollment_id, marks_obtained, is_absent)
SELECT es.exam_subject_id,
       e.enrollment_id,
       CASE WHEN (e.enrollment_id + es.subject_id) % 37 = 0 THEN NULL
            ELSE LEAST(es.total_marks, GREATEST(0, ROUND(es.total_marks *
                 (0.40 + ((e.enrollment_id * 17) % 55) / 100.0                       -- each student has own level (40%-94%)
                       + (((es.subject_id * 13 + e.enrollment_id * 3) % 11) - 5) / 100.0))))  -- small change per subject (+/- 5%)
       END,
       ((e.enrollment_id + es.subject_id) % 37 = 0)
FROM exam_subject es
JOIN exam x    ON x.exam_id = es.exam_id
JOIN section s ON s.class_id = x.class_id
JOIN enrollment e ON e.section_id = s.section_id AND e.session_id = x.session_id;


SELECT count(*) FROM student;       -- 36
SELECT count(*) FROM attendance;    -- 720
SELECT count(*) FROM result;        -- 216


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