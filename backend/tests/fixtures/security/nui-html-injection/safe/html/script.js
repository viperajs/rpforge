'use strict';
const feed = document.getElementById('feed');
window.addEventListener('message', (e) => {
    const data = e.data;
    if (data.action === 'add') {
        const li = document.createElement('li');
        const who = document.createElement('b');
        who.textContent = data.name;
        li.append(who, document.createTextNode(': ' + data.text));
        feed.appendChild(li);
    }
});
