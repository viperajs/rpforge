'use strict';
function render(d) {
    const label = d.label || 'Unknown';
    document.getElementById('title').textContent = label;
}

function renderFooter(d) {
    const label = d.label || 'Unknown';
    document.getElementById('footer').textContent = 'Signed by ' + label;
}

window.addEventListener('message', (e) => {
    if (e.data.action === 'show') {
        render(e.data);
        renderFooter(e.data);
    }
});
