-- ============================================================
-- Smart School Management System - triggers.sql  (Step 7)
-- Run AFTER schema.sql, seed.sql and views.sql.
-- A trigger is a small program stored in the database. PostgreSQL runs it
-- automatically when a row is inserted, updated or deleted.
-- This file can be run again safely (CREATE OR REPLACE).
-- ============================================================

-- ------------------------------------------------------------
-- TRIGGER 1: payment must not be more than the invoice balance  (BR-07)
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_check_payment() RETURNS trigger AS $$
DECLARE
    v_invoice_amount NUMERIC(10,2);
    v_already_paid   NUMERIC(10,2);
BEGIN
    -- FOR UPDATE locks this invoice row until the transaction ends.
    -- If two people pay the same invoice at the same moment, the second one
    -- waits and then sees the first payment. So the balance can never be crossed.
    SELECT amount INTO v_invoice_amount
    FROM fee_invoice
    WHERE invoice_id = NEW.invoice_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN NEW;   -- invoice does not exist: the foreign key will give the error
    END IF;

    -- everything paid so far on this invoice (leaving out this row when it is an UPDATE)
    SELECT COALESCE(SUM(amount_paid), 0) INTO v_already_paid
    FROM payment
    WHERE invoice_id = NEW.invoice_id
      AND payment_id IS DISTINCT FROM NEW.payment_id;

    IF v_already_paid + NEW.amount_paid > v_invoice_amount THEN
        RAISE EXCEPTION 'Payment of % is more than the balance (%) of invoice %',
            NEW.amount_paid, v_invoice_amount - v_already_paid, NEW.invoice_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trg_payment_check
BEFORE INSERT OR UPDATE ON payment
FOR EACH ROW EXECUTE FUNCTION fn_check_payment();

-- ------------------------------------------------------------
-- TRIGGER 2: result must be valid  (BR-05 and BR-12)
--   a) the student must belong to the exam's class and session
--   b) marks must not be more than the total marks of that subject
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_check_result() RETURNS trigger AS $$
DECLARE
    v_total_marks  INT;
    v_exam_class   INT;
    v_exam_session INT;
    v_enr_class    INT;
    v_enr_session  INT;
BEGIN
    SELECT es.total_marks, x.class_id, x.session_id
      INTO v_total_marks, v_exam_class, v_exam_session
    FROM exam_subject es
    JOIN exam x ON x.exam_id = es.exam_id
    WHERE es.exam_subject_id = NEW.exam_subject_id;

    SELECT sec.class_id, e.session_id
      INTO v_enr_class, v_enr_session
    FROM enrollment e
    JOIN section sec ON sec.section_id = e.section_id
    WHERE e.enrollment_id = NEW.enrollment_id;

    IF v_total_marks IS NULL OR v_enr_class IS NULL THEN
        RETURN NEW;   -- missing exam subject or enrollment: the foreign key will give the error
    END IF;

    IF v_enr_class <> v_exam_class OR v_enr_session <> v_exam_session THEN
        RAISE EXCEPTION 'Enrollment % does not belong to the class and session of this exam', NEW.enrollment_id;
    END IF;

    IF NOT NEW.is_absent AND NEW.marks_obtained > v_total_marks THEN
        RAISE EXCEPTION 'Marks % are more than the total marks (%)', NEW.marks_obtained, v_total_marks;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trg_result_check
BEFORE INSERT OR UPDATE ON result
FOR EACH ROW EXECUTE FUNCTION fn_check_result();

-- ------------------------------------------------------------
-- TRIGGER 3: audit log for payment and result  (BR-10, FR-09.3, FR-09.4)
-- Every INSERT, UPDATE and DELETE is written to audit_log with the user,
-- the time and the old and new values (as JSON).
-- The user id is NOT known to the database by itself. The application
-- must set it first:   SET app.user_id = '1';
-- (Flask will do this at the start of every request.)
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_audit() RETURNS trigger AS $$
DECLARE
    v_user      INT;
    v_record_id INT;
BEGIN
    v_user := NULLIF(current_setting('app.user_id', true), '')::INT;

    IF v_user IS NULL THEN
        RAISE EXCEPTION 'app.user_id is not set. Run  SET app.user_id = ''1'';  before changing % records', TG_TABLE_NAME;
    END IF;

    -- TG_ARGV[0] is the name of the primary key column ('payment_id' or 'result_id')
    IF TG_OP = 'DELETE' THEN
        v_record_id := (to_jsonb(OLD) ->> TG_ARGV[0])::INT;
        INSERT INTO audit_log (user_id, table_name, record_id, action, old_values, new_values)
        VALUES (v_user, TG_TABLE_NAME, v_record_id, 'DELETE', to_jsonb(OLD), NULL);
    ELSIF TG_OP = 'UPDATE' THEN
        v_record_id := (to_jsonb(NEW) ->> TG_ARGV[0])::INT;
        INSERT INTO audit_log (user_id, table_name, record_id, action, old_values, new_values)
        VALUES (v_user, TG_TABLE_NAME, v_record_id, 'UPDATE', to_jsonb(OLD), to_jsonb(NEW));
    ELSE
        v_record_id := (to_jsonb(NEW) ->> TG_ARGV[0])::INT;
        INSERT INTO audit_log (user_id, table_name, record_id, action, old_values, new_values)
        VALUES (v_user, TG_TABLE_NAME, v_record_id, 'INSERT', NULL, to_jsonb(NEW));
    END IF;

    RETURN NULL;   -- the return value of an AFTER trigger is ignored
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trg_payment_audit
AFTER INSERT OR UPDATE OR DELETE ON payment
FOR EACH ROW EXECUTE FUNCTION fn_audit('payment_id');

CREATE OR REPLACE TRIGGER trg_result_audit
AFTER INSERT OR UPDATE OR DELETE ON result
FOR EACH ROW EXECUTE FUNCTION fn_audit('result_id');

-- ------------------------------------------------------------
-- TRIGGER 4: audit_log rows can never be changed or deleted  (FR-09.5)
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_block_audit_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log rows cannot be changed or deleted';
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trg_audit_log_lock
BEFORE UPDATE OR DELETE ON audit_log
FOR EACH ROW EXECUTE FUNCTION fn_block_audit_change();

-- ============================================================
-- HOW TO TEST (run these one block at a time)
-- ============================================================
-- 0. Tell the database who you are (the admin has user_id 1):
--      SET app.user_id = '1';
--
-- 1. Find an unpaid October invoice (balance 2500):
--      SELECT invoice_id, student_name, amount, paid, balance
--      FROM v_invoice_balance
--      WHERE fee_category = 'Monthly Tuition' AND billing_month = '2026-10-01' AND status = 'Unpaid'
--      LIMIT 1;
--
-- 2. Payment MORE than the balance -> must give an ERROR (replace 99 with the invoice_id):
--      INSERT INTO payment (invoice_id, amount_paid, paid_date, method) VALUES (99, 3000, CURRENT_DATE, 'Cash');
--
-- 3. Payment inside the balance -> works, and one row appears in audit_log:
--      INSERT INTO payment (invoice_id, amount_paid, paid_date, method) VALUES (99, 1000, CURRENT_DATE, 'Cash');
--      SELECT * FROM audit_log;
--
-- 4. Marks more than the total -> must give an ERROR:
--      UPDATE result SET marks_obtained = 150 WHERE result_id = 1;
--
-- 5. Marks change inside the total -> works, and the audit row keeps old and new values:
--      UPDATE result SET marks_obtained = 70 WHERE result_id = 1;
--      SELECT action, old_values, new_values FROM audit_log ORDER BY audit_id DESC LIMIT 1;
--
-- 6. Try to delete the audit trail -> must give an ERROR:
--      DELETE FROM audit_log;
--
-- 7. Forget the user (open a NEW Query Tool tab, do not run SET) -> must give an ERROR:
--      UPDATE result SET marks_obtained = 70 WHERE result_id = 1;