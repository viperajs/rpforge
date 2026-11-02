window.addEventListener('message', (event) => {
    const data = event.data;
    if (data.action === 'open') {
        document.querySelector('.title').textContent = data.title;
        renderItems(data.items);
        document.getElementById('app').classList.remove('hidden');
    } else if (data.action === 'close') {
        document.getElementById('app').classList.add('hidden');
    }
});

function renderItems(items) {
    const list = document.querySelector('.items');
    list.textContent = '';
    items.forEach((item) => {
        const row = document.createElement('div');
        row.className = 'item';
        row.textContent = item.label + ' $' + item.price;
        row.addEventListener('click', () => buy(item.name));
        list.appendChild(row);
    });
}

function buy(name) {
    fetch(`https://${GetParentResourceName()}/buy`, { method: 'POST', body: JSON.stringify({ item: name }) });
}

document.querySelector('.close-btn').addEventListener('click', () => {
    fetch(`https://${GetParentResourceName()}/close`, { method: 'POST', body: '{}' });
});
