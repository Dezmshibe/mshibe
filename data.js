let tasks = [
  { id: 1, title: 'Design landing page', done: false },
  { id: 2, title: 'Write project README', done: true },
  { id: 3, title: 'Review UX flow', done: false }
];
let nextId = 4;

module.exports = {
  getTasks: () => tasks,
  addTask: (title) => {
    const task = { id: nextId++, title, done: false };
    tasks.push(task);
    return task;
  },
  toggleTask: (id) => {
    const t = tasks.find(t => t.id === id);
    if (t) t.done = !t.done;
    return t;
  },
  deleteTask: (id) => {
    tasks = tasks.filter(t => t.id !== id);
  }
};
