'use strict';
const feed = document.getElementById('feed');
window.addEventListener('message', (e) => {
    const data = e.data;
    if (data.action === 'add') {
        feed.innerHTML += `<li><b>${data.name}</b>: ${data.text}</li>`;
    }
});
