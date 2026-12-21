// Draws what /api/state returns. Every change goes to the server, then the page is drawn again.
const $ = id => document.getElementById(id);
const day = new Intl.DateTimeFormat('en-ZA', {
  weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});
const showDate = iso => day.format(new Date(iso)); // a bare date is read as UTC, so it is shown as UTC
let editing; // the task that is open in the edit dialog

// Text from notes and the AI is only ever added as text, never as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(Boolean));
  return node;
}

async function api(path, method = 'GET', body) {
  let reply;
  try {
    reply = await fetch(path, {
      method,
      headers: body && { 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Can't reach the organiser. Check that it is still running.");
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.ok) return data;
  if (typeof data.detail === 'string') throw new Error(data.detail);
  throw new Error(reply.status === 422
    ? 'That was not accepted. Notes can be up to 12,000 characters, and dates must be real dates.'
    : 'Something went wrong in the organiser. Try again.');
}

async function refresh() {
  const state = await api(`/api/state?minutes=${$('minutes').value}`);
  const focused = document.activeElement?.id; // read after the wait, so typing elsewhere meanwhile isn't interrupted
  $('today').textContent = showDate(state.today);
  $('written_on').defaultValue = state.today; // changes the field only if the person hasn't
  drawPlan(state);
  drawTasks('mine', state.mine, 'Nothing to do yet. Add a note and your tasks appear here, most urgent first.');
  drawTasks('waiting', state.waiting, 'You are not waiting on anyone.');
  drawTasks('done', state.done, 'Nothing finished yet.');
  $('notes').replaceChildren(...state.notes.map(drawNote));
  if (!state.notes.length) $('notes').append(el('p', { className: 'hint' }, 'No notes yet.'));
  if (focused) $(focused)?.focus({ preventScroll: true }); // drawing again removes the focused control
}

function drawPlan({ plan, mine }) {
  const byId = new Map(mine.map(task => [task.id, task]));
  const missed = plan.urgent_left_out.map(id => byId.get(id).task);
  $('plan').replaceChildren(...[
    missed.length && el('p', { className: 'warning' },
      `Due now, but it doesn’t fit in this time: ${missed.join('; ')}.`),
    plan.tasks.length
      ? el('ol', {}, ...plan.tasks.map(id => el('li', {}, byId.get(id).task,
        el('span', { className: 'hint' }, ` ${byId.get(id).minutes} min`))))
      : el('p', { className: 'hint' }, mine.length ? 'No task fits in this time.' : 'No tasks to plan yet.'),
    plan.tasks.length && el('p', { className: 'hint' }, `About ${plan.minutes_used} minutes in total. Times are estimates.`),
  ].filter(Boolean));
}

function drawTasks(place, tasks, empty) {
  $(place).replaceChildren(...tasks.map(drawTask));
  if (!tasks.length) $(place).append(el('p', { className: 'hint' }, empty));
}

function drawTask(task) {
  const box = el('input', { type: 'checkbox', id: `done-${task.id}`, checked: Boolean(task.done) });
  box.addEventListener('change', () => run(async () => {
    const done = box.checked;
    box.checked = Boolean(task.done); // shows the saved state, even if saving fails
    await api(`/api/tasks/${task.id}`, 'PATCH', { done });
    await refresh();
    const name = task.task.length > 60 ? `${task.task.slice(0, 60)}…` : task.task;
    $('status').textContent = `${name}: ${done ? 'done' : 'back on your list'}.`;
    $('mine-title').focus({ preventScroll: true }); // the task has moved to another list
  }));
  const edit = el('button', { type: 'button', id: `edit-${task.id}` }, 'Edit');
  edit.setAttribute('aria-label', `Edit ${task.task}`);
  edit.addEventListener('click', () => openEdit(task));

  const facts = [
    task.due && showDate(task.due),
    !task.due && task.due_words && `the note says “${task.due_words}”`,
    task.owner ? task.owner !== 'Me' && task.owner : 'no owner given',
    task.company || task.note_title,
    `about ${task.minutes} min`,
  ].filter(Boolean).join(' · ');

  return el('div', { className: 'task' },
    box,
    el('div', {},
      el('label', { htmlFor: box.id }, task.task),
      el('p', {}, task.why && el('strong', { className: task.urgent ? 'urgent' : '' }, task.why), task.why && ' · ', facts),
      task.quote && el('q', {}, task.quote),
      ...task.flags.map(flag => el('p', { className: 'warning' }, flag))),
    edit);
}

function drawNote(note) {
  const remove = el('button', { type: 'button', id: `note-${note.id}` }, 'Delete');
  remove.setAttribute('aria-label', `Delete ${note.title}`);
  remove.addEventListener('click', async () => {
    if (!await confirmDelete('Delete this note?', `“${note.title}” and all its tasks will be deleted. You can't undo this.`)) {
      $(remove.id)?.focus(); // the button may have been drawn again meanwhile
      return;
    }
    run(async () => {
      await api(`/api/notes/${note.id}`, 'DELETE');
      await refresh();
      $('notes-title').focus();
    });
  });
  return el('article', {},
    el('h3', {}, note.title),
    el('p', { className: 'hint' }, [note.company, showDate(note.written_on)].filter(Boolean).join(' · ')),
    el('p', {}, note.summary),
    remove);
}

function openEdit(task) {
  editing = task;
  const { elements } = $('edit-form');
  for (const name of ['task', 'owner', 'due', 'minutes', 'importance']) elements[name].value = task[name] ?? '';
  $('error').textContent = $('edit-error').textContent = '';
  $('edit').showModal();
}

function confirmDelete(title, text) {
  $('confirm-title').textContent = title;
  $('confirm-text').textContent = text;
  $('confirm').returnValue = ''; // Esc sets no value, so an old "delete" must not remain
  $('confirm').showModal();
  return new Promise(resolve => $('confirm').addEventListener('close',
    () => resolve($('confirm').returnValue === 'delete'), { once: true }));
}

// Runs one action and shows its error, if any: in the edit dialog while that is open, otherwise on the page.
async function run(action, place = $('error')) {
  $('status').textContent = place.textContent = '';
  if (!$('edit').open) $('error').textContent = ''; // an error behind the dialog hasn't been read yet
  try {
    await action();
  } catch (error) {
    if (!$('edit').open) place = $('error');
    place.textContent = error.message;
  }
}

$('note-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.target;
  const button = form.querySelector('button');
  button.disabled = form.text.readOnly = form.written_on.readOnly = true; // the form is emptied afterwards
  $('reading').hidden = false;
  await run(async () => {
    const note = await api('/api/notes', 'POST', { text: form.text.value, written_on: form.written_on.value });
    form.reset(); // only after it is saved, so a failure never loses the pasted text
    await refresh();
    $('status').textContent = note.tasks
      ? `${note.title}: ${note.tasks} task${note.tasks === 1 ? '' : 's'} found. The summary is under Notes.`
      : `${note.title}: saved. There was nothing to do in this note.`;
  });
  $('reading').hidden = true;
  button.disabled = form.text.readOnly = form.written_on.readOnly = false;
});

$('edit-form').addEventListener('submit', event => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.target));
  run(async () => {
    await api(`/api/tasks/${editing.id}`, 'PATCH',
      { ...values, due: values.due || null, minutes: Number(values.minutes) });
    $('edit').close();
    await refresh();
  }, $('edit-error'));
});

$('edit').addEventListener('close', () => $(`edit-${editing.id}`)?.focus({ preventScroll: true }));
$('edit-cancel').addEventListener('click', () => $('edit').close());
$('edit-delete').addEventListener('click', async () => {
  if (!await confirmDelete('Delete this task?', `“${editing.task}” will be deleted. You can't undo this.`)) return;
  run(async () => {
    await api(`/api/tasks/${editing.id}`, 'DELETE');
    $('edit').close();
    await refresh();
    $('mine-title').focus();
  }, $('edit-error'));
});

$('minutes').addEventListener('change', () => run(refresh));
// A page left open overnight would otherwise keep yesterday's date and order.
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh().catch(() => {}); });
run(refresh);
