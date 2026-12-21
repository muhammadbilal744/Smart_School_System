# New Feature Test Cases

| ID | Module | Steps | Expected result | Priority |
|---|---|---|---|---|
| CSV-01 | Students | Sign in as admin, open Students, enter a search term, and choose Export CSV. | A UTF-8 CSV download contains every matching student in the current session, with the same search filter as the list. | High |
| CSV-02 | Students | Sign in as a teacher, export students, then try exporting a student from an unassigned section by changing the search filter. | The CSV contains only students in the teacher's assigned sections; no unassigned-section student is exposed. | High |
| CSV-03 | Fees | As admin, choose a fee status, month, and search term; export when matching invoices span multiple pages. | The CSV contains all matching invoices, not just the displayed page, with all three filters applied. | High |
| CSV-04 | Fees | Sign in as a teacher and request `/fees/export`. | Access is denied and no fee data is downloaded. | High |
| CSV-05 | Fee reports | As admin, filter the defaulters by month and export the report. | The CSV includes the collection summary and every matching defaulter, including rows beyond the on-screen limit. | Medium |
| CSV-06 | Attendance | As a teacher, select an assigned section and month on the monthly report and export. | The CSV matches the displayed section and month. Requesting an unassigned section's export is denied. | High |
| CSV-07 | Results | As a teacher, select an exam for an assigned section and export results. | The CSV matches the current-session exam and section, including marks, calculated grade, position, and completion. Unassigned sections and mismatched exams are denied. | High |
| CSV-08 | CSV safety | Export data containing a cell whose first character is `=`, `+`, `-`, or `@`; open the CSV in a text editor and Excel. | Each such cell is prefixed with a single quote, the response is UTF-8 with BOM, and Excel does not evaluate the cell as a formula. | High |
| SES-01 | Academic sessions | As admin, create a session with a unique name and an end date after its start date. | The session is saved and listed; its date range and name are shown correctly. | High |
| SES-02 | Academic sessions | Try creating a duplicate name, an empty/overlong name, invalid dates, and an end date on or before the start date. | Each invalid submission is rejected with a clear error and no invalid session is stored. | High |
| SES-03 | Current session | Create a later session that does not include today, then review the session table and student list. | The existing session containing today remains current; only its enrollments appear in the students list. | High |
| PRO-01 | Student promotion | Choose a source session/section and a later target session/section. Leave every Active student selected and promote. | All eligible students receive target-session enrollments with consecutive roll numbers after the existing maximum. | High |
| PRO-02 | Student promotion | Promote the same selected students to the same target session again. | Students already enrolled in that target session are skipped, no duplicate enrollment is created, and the message reports the skipped count. | High |
| PRO-03 | Student promotion | Mark source students Withdrawn and Transferred, then load the source section and try to submit their IDs directly. | Withdrawn and Transferred students are not listed and cannot be promoted; tampered IDs are rejected with no partial writes. | High |
| PRO-04 | Student promotion | As teacher, open the session setup and promotion URLs; also submit a POST without `csrf_token`. | Teacher access is denied; every POST without a valid CSRF token returns HTTP 400. | High |
| SES-04 | Existing pages | After adding a second session and enrollments, open Students, Attendance, Fees and Results as admin and open permitted pages as teacher. | Pages load without duplicate students or database errors and continue to apply the selected current-session and teacher-section rules. | High |
