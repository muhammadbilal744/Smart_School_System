// static/js/main.js - small helpers used on many pages.
// The app still works without JavaScript. The server checks everything again.

// 1. Success messages fade away after 6 seconds.
document.querySelectorAll('.success').forEach(function (box) {
    setTimeout(function () {
        box.style.transition = 'opacity 0.5s';
        box.style.opacity = '0';
        setTimeout(function () { box.remove(); }, 500);
    }, 6000);
});

// 2. Ask before submitting a form that has data-confirm="...".
//    Words in {curly braces} are replaced by the value of the field with that name.
//    Example: data-confirm="Record a payment of Rs {amount_paid}?"
document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
        var message = form.dataset.confirm.replace(/\{(\w+)\}/g, function (_, name) {
            var field = form.elements[name];
            return field ? field.value.trim() : '';
        });
        if (!window.confirm(message)) {
            event.preventDefault();
        }
    });
});

// 3. Live filter: <input data-filter-table="#some-table"> hides the rows that do not match
//    while you type. Pressing Enter still runs the normal search on the server.
document.querySelectorAll('input[data-filter-table]').forEach(function (input) {
    var rows = document.querySelectorAll(input.dataset.filterTable + ' tbody tr');
    input.addEventListener('input', function () {
        var text = input.value.trim().toLowerCase();
        rows.forEach(function (row) {
            row.hidden = text !== '' && row.textContent.toLowerCase().indexOf(text) === -1;
        });
    });
});
