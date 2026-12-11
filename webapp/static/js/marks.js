// static/js/marks.js - marks entry helpers.
// Shows wrong marks in red while typing, clears and locks the marks box when Absent
// is ticked, shows a summary, and stops the form if a mark is wrong.

var marksTable = document.querySelector('#marks-sheet');

if (marksTable) {
    var totalMarks = parseFloat(marksTable.dataset.total);
    var summary = document.querySelector('#marks-summary');
    var marksForm = marksTable.closest('form');
    var rows = marksTable.querySelectorAll('tbody tr');

    function checkRow(row) {
        var input = row.querySelector('input[name^="marks_"]');
        var absent = row.querySelector('input[name^="absent_"]');
        if (!input || !absent) { return; }

        if (absent.checked) {
            input.value = '';
            input.disabled = true;
            input.classList.remove('invalid');
            return;
        }
        input.disabled = false;
        var text = input.value.trim();
        var number = Number(text);
        var wrong = text !== '' && (
            isNaN(number) || number < 0 || number > totalMarks ||
            !/^\d+(\.\d{1,2})?$/.test(text)
        );
        input.classList.toggle('invalid', wrong);
    }

    function updateSummary() {
        var entered = 0;
        var wrong = marksTable.querySelectorAll('.invalid').length;
        rows.forEach(function (row) {
            var input = row.querySelector('input[name^="marks_"]');
            var absent = row.querySelector('input[name^="absent_"]');
            if (!input || !absent) { return; }
            if (absent.checked || input.value.trim() !== '') { entered += 1; }
        });
        summary.textContent = 'Entered: ' + entered + ' of ' + rows.length +
            (wrong ? '   |   Wrong marks: ' + wrong + ' (shown in red)' : '');
    }

    rows.forEach(function (row) {
        ['input', 'change'].forEach(function (name) {
            row.addEventListener(name, function () { checkRow(row); updateSummary(); });
        });
        checkRow(row);
    });
    updateSummary();

    marksForm.addEventListener('submit', function (event) {
        if (marksTable.querySelectorAll('.invalid').length > 0) {
            event.preventDefault();
            window.alert('Please correct the marks shown in red. Marks must be from 0 to ' + totalMarks + '.');
        }
    });
}
