-- ============================================================
-- Smart School Management System - tests.sql
-- These are TESTS, they do not create anything permanent.
-- Run trigger.sql ONCE before using this file.
--
-- HOW TO USE
--   1. Open a Query Tool on school_db and open this file.
--   2. Run ONE test at a time: select only that block, then press F5.
--   3. Compare the result with the line that says EXPECTED.
--   4. Run the tests in order (Test 1 first), all in the SAME tab,
--      except Test 7, which needs a NEW tab.
-- ============================================================


-- ------------------------------------------------------------
-- Test 1: tell the database who you are (user 1 = admin)
-- EXPECTED: SET (no error)
-- ------------------------------------------------------------
SET app.user_id = '1';


-- ------------------------------------------------------------
-- Test 2: payment MORE than the balance
-- EXPECTED: ERROR  "Payment of 3000.00 is more than the balance (2500.00) ..."
-- ------------------------------------------------------------
INSERT INTO payment (invoice_id, amount_paid, paid_date, method)
SELECT invoice_id, 3000, CURRENT_DATE, 'Cash' FROM v_invoice_balance
WHERE fee_category = 'Monthly Tuition' AND billing_month = '2026-10-01' AND status = 'Unpaid'
ORDER BY invoice_id LIMIT 1;


-- ------------------------------------------------------------
-- Test 3: payment INSIDE the balance
-- EXPECTED: INSERT 0 1, and the SELECT shows 1 row (payment, INSERT)
-- Run this only ONCE.
-- ------------------------------------------------------------
INSERT INTO payment (invoice_id, amount_paid, paid_date, method)
SELECT invoice_id, 1000, CURRENT_DATE, 'Cash' FROM v_invoice_balance
WHERE fee_category = 'Monthly Tuition' AND billing_month = '2026-10-01' AND status = 'Unpaid'
ORDER BY invoice_id LIMIT 1;

SELECT * FROM audit_log;


-- ------------------------------------------------------------
-- Test 4: marks MORE than the total marks (total is 100)
-- EXPECTED: ERROR  "Marks 150.00 are more than the total marks (100)"
-- ------------------------------------------------------------
UPDATE result SET marks_obtained = 150 WHERE result_id = 1;


-- ------------------------------------------------------------
-- Test 5: correct marks
-- EXPECTED: UPDATE 1; old_marks in the final SELECT matches current_marks below,
-- and new_marks is 70.00.
-- ------------------------------------------------------------
SELECT marks_obtained AS current_marks FROM result WHERE result_id = 1;

UPDATE result SET marks_obtained = 70 WHERE result_id = 1;

SELECT action, old_values->>'marks_obtained' AS old_marks, new_values->>'marks_obtained' AS new_marks
FROM audit_log ORDER BY audit_id DESC LIMIT 1;


-- ------------------------------------------------------------
-- Test 6: try to delete the audit trail
-- EXPECTED: ERROR  "audit_log rows cannot be changed or deleted"
-- ------------------------------------------------------------
DELETE FROM audit_log;


-- ------------------------------------------------------------
-- Test 7: change a result WITHOUT telling who you are
-- !! Open a NEW Query Tool tab on school_db and do NOT run Test 1 there !!
-- EXPECTED: ERROR  "app.user_id is not set ..."
-- ------------------------------------------------------------
UPDATE result SET marks_obtained = 70 WHERE result_id = 1;