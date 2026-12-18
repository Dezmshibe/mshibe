const form = document.getElementById('task-form');
const input = document.getElementById('task-input');
const list = document.getElementById('task-list');
const empty = document.getElementById('empty-state');

function refreshEmpty() {
  empty.hidden = list.children.length > 0;
}
refreshEmpty();

function makeTaskEl(task) {
  const li = document.createElement('li');
  li.className = 'task' + (task.done ? ' task--done' : '');
  li.dataset.id = task.id;
  li.innerHTML = `
    <button class="task__toggle" aria-label="Toggle task">
      <span class="check">${task.done ? '✓' : ''}</span>
    </button>
    <span class="task__title"></span>
    <button class="task__delete" aria-label="Delete task">×</button>
  `;
  li.querySelector('.task__title').textContent = task.title;
  return li;
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const title = input.value.trim();
  if (!title) return;

  const res = await fetch('/api/tasks', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title })
  });
  if (!res.ok) return;

  const task = await res.json();
  list.appendChild(makeTaskEl(task));
  input.value = '';
  input.focus();
  refreshEmpty();
});

list.addEventListener('click', async (e) => {
  const li = e.target.closest('.task');
  if (!li) return;
  const id = li.dataset.id;

  if (e.target.closest('.task__toggle')) {
    const res = await fetch(`/api/tasks/${id}`, { method: 'PATCH' });
    if (!res.ok) return;
    const task = await res.json();
    li.classList.toggle('task--done', task.done);
    li.querySelector('.check').textContent = task.done ? '✓' : '';
  }

  if (e.target.closest('.task__delete')) {
    await fetch(`/api/tasks/${id}`, { method: 'DELETE' });
    li.style.opacity = '0';
    setTimeout(() => { li.remove(); refreshEmpty(); }, 150);
  }
});
