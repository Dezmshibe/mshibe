const express = require('express');
const store = require('./data');
const app = express();

app.set('view engine', 'ejs');
app.use(express.static('public'));
app.use(express.json());

app.get('/', (req, res) => {
  res.render('index', { tasks: store.getTasks() });
});

app.get('/api/tasks', (req, res) => {
  res.json(store.getTasks());
});

app.post('/api/tasks', (req, res) => {
  const title = (req.body.title || '').trim();
  if (!title) return res.status(400).json({ error: 'Title required' });
  res.status(201).json(store.addTask(title));
});

app.patch('/api/tasks/:id', (req, res) => {
  const task = store.toggleTask(Number(req.params.id));
  if (!task) return res.status(404).json({ error: 'Not found' });
  res.json(task);
});

app.delete('/api/tasks/:id', (req, res) => {
  store.deleteTask(Number(req.params.id));
  res.status(204).end();
});

app.listen(3000, () => {
  console.log('TaskFlow running -> http://localhost:3000');
});
