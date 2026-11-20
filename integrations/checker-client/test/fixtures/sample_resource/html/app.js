window.addEventListener('message', (event) => {
  const data = event.data || {};
  if (data.action === 'open') document.body.style.display = 'block';
  if (data.action === 'close') document.body.style.display = 'none';
});
