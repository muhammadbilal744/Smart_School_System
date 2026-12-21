# Database Normalization

The schema is designed to reduce duplicated facts and avoid update anomalies.
It is in third normal form (3NF), apart from the three deliberate exceptions
listed below.

## First normal form (1NF)

Each table has a primary key, and each column stores one value for each row.
Repeating values are represented by separate rows instead of lists in a field:
for example, a student's attendance records are separate rows in `attendance`,
and the subjects in an exam are separate rows in `exam_subject`.

## Second normal form (2NF)

Every non-key attribute depends on the whole key, not just part of a composite
key. The schema primarily uses single-column surrogate primary keys. Junction
tables also use unique constraints over their business keys, such as
`(student_id, session_id)` in `enrollment` and
`(subject_id, section_id, session_id)` in `teaching_assignment`; their other
attributes describe that complete relationship.

## Third normal form (3NF)

Non-key attributes depend on the key, the whole key, and nothing but the key.
For example, `section` stores its `class_id` rather than copying class details,
and `fee_invoice` references `fee_category` rather than duplicating the
category's name. Invoices and payments are separate, so multiple payments do
not repeat invoice details.

## Deliberate exceptions

1. **Guardian details in `student`:** `guardian_name` and `guardian_phone` are
   kept with the student for the simple Version 1 workflow. A separate guardian
   table would be preferable if guardians needed independent records or could
   be shared by multiple students.
2. **Invoice amount snapshot:** `fee_invoice.amount` copies the fee category's
   default amount when the invoice is created. This preserves the amount that
   was charged even if the category amount changes later; it is an intentional
   historical snapshot, not a value recalculated from the current category.
3. **Audit JSON:** `audit_log.old_values` and `audit_log.new_values` are JSONB
   snapshots of changed row values. They are intentionally flexible audit
   payloads rather than attributes used for ordinary relational operations.
