// static/js/attendance.js - attendance sheet helpers.
// "All Present" and "All Absent" buttons, and a live count of every status.

var sheet = document.querySelector('#attendance-sheet');

if (sheet) {
    var counts = document.querySelector('#attendance-counts');

    function updateCounts() {
        var totals = {};
        var total = 0;
        sheet.querySelectorAll('input[type="radio"]:checked').forEach(function (radio) {
            var status = radio.dataset.status;
            totals[status] = (totals[status] || 0) + 1;
            total += 1;
        });
        var parts = [];
        ['Present', 'Absent', 'Late', 'Leave'].forEach(function (status) {
            parts.push(status + ': ' + (totals[status] || 0));
        });
        counts.textContent = parts.join('   |   ') + '   |   Total: ' + total;
    }

    document.querySelectorAll('[data-mark-all]').forEach(function (button) {
        button.addEventListener('click', function () {
            var status = button.dataset.markAll;
            sheet.querySelectorAll('input[type="radio"][data-status="' + status + '"]').forEach(function (radio) {
                radio.checked = true;
            });
            updateCounts();
        });
    });

    sheet.addEventListener('change', updateCounts);
    updateCounts();
}
