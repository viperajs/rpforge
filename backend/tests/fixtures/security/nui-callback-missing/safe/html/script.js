'use strict';
const board = document.getElementById('board');

function post(name, data) {
    return fetch(`https://${GetParentResourceName()}/${name}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data || {}),
    });
}

function hide() {
    board.classList.add('hidden');
    post('close');
}

window.addEventListener('message', (e) => {
    if (e.data.action === 'show') board.classList.remove('hidden');
});

document.getElementById('close').addEventListener('click', hide);
document.addEventListener('keyup', (e) => {
    if (e.key === 'Escape') hide();
});
