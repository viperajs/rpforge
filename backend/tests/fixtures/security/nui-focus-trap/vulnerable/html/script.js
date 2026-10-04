'use strict';
const tablet = document.getElementById('tablet');

window.addEventListener('message', (e) => {
    if (e.data.action === 'open') tablet.classList.remove('hidden');
    if (e.data.action === 'close') tablet.classList.add('hidden');
});

document.addEventListener('keyup', (e) => {
    if (e.key === 'Escape') {
        fetch(`https://${GetParentResourceName()}/close`, { method: 'POST', body: '{}' });
    }
});
