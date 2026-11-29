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