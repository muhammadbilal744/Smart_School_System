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
