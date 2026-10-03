'use strict';
const panel = document.getElementById('panel');
window.addEventListener('message', (e) => {
    if (e.data.action === 'open') { panel.classList.remove('hidden'); setTimeout(() => document.getElementById('plate').focus(), 40); }
    if (e.data.action === 'close') { panel.classList.add('hidden'); }
});
document.getElementById('search').addEventListener('click', () => {
    fetch(`https://${GetParentResourceName()}/search`, { method: 'POST', body: JSON.stringify({ plate: document.getElementById('plate').value }) });
});
