'use strict';
const panel = document.getElementById('panel');

function closeMenu() {
    panel.classList.add('hidden');
    fetch(`https://${GetParentResourceName()}/close`, { method: 'POST', body: '{}' });
}

window.addEventListener('message', (e) => {
    switch (e.data.type) {
        case 'open':
            panel.classList.remove('hidden');
            break;
        case 'hide':
            panel.classList.add('hidden');
            break;
    }
});

document.getElementById('close').addEventListener('click', closeMenu);
document.addEventListener('keyup', (e) => {
    if (e.key === 'Escape') closeMenu();
});
