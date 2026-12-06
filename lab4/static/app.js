const form = document.querySelector('#task-form');
const taskList = document.querySelector('#task-list');
const errorBox = document.querySelector('#form-error');
const serviceStatus = document.querySelector('#service-status');

const priorityLabels = { low: 'низкий', medium: 'средний', high: 'высокий' };

async function request(path, options = {}) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

function taskCard(task) {
  const article = document.createElement('article');
  article.className = `task ${task.status === 'done' ? 'done' : ''}`;

  const content = document.createElement('div');
  const title = document.createElement('h3');
  title.textContent = task.title;
  const meta = document.createElement('p');
  meta.textContent = `${task.course} · ${priorityLabels[task.priority]} приоритет${task.due_date ? ` · до ${task.due_date}` : ''}`;
  content.append(title, meta);

  const actions = document.createElement('div');
  if (task.status !== 'done') {
    const complete = document.createElement('button');
    complete.className = 'secondary';
    complete.textContent = 'Готово';
    complete.addEventListener('click', async () => {
      await request(`/api/tasks/${task.id}/complete`, { method: 'POST' });
      await loadTasks();
    });
    actions.append(complete);
  }
  const remove = document.createElement('button');
  remove.className = 'danger';
  remove.textContent = 'Удалить';
  remove.addEventListener('click', async () => {
    await request(`/api/tasks/${task.id}`, { method: 'DELETE' });
    await loadTasks();
  });
  actions.append(remove);
  article.append(content, actions);
  return article;
}

async function loadTasks() {
  try {
    const { tasks } = await request('/api/tasks');
    taskList.replaceChildren(...tasks.map(taskCard));
    if (!tasks.length) {
      const empty = document.createElement('p');
      empty.className = 'empty';
      empty.textContent = 'Пока задач нет. Добавьте первую выше.';
      taskList.append(empty);
    }
    serviceStatus.textContent = 'сервис готов';
    serviceStatus.classList.add('ready');
  } catch (error) {
    serviceStatus.textContent = 'сервис недоступен';
    taskList.textContent = error.message;
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  errorBox.textContent = '';
  const payload = Object.fromEntries(new FormData(form));
  try {
    await request('/api/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    form.reset();
    await loadTasks();
  } catch (error) {
    errorBox.textContent = error.message;
  }
});

document.querySelector('#refresh').addEventListener('click', loadTasks);
loadTasks();
