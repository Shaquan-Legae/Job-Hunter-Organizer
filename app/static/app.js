// Draws what /api/state returns. Every change goes to the server, then the page is drawn again.
const $ = id => document.getElementById(id);
const day = new Intl.DateTimeFormat('en-ZA', {
  weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});
const showDate = iso => day.format(new Date(iso)); // a bare date is read as UTC, so it is shown as UTC
let editing; // the task that is open in the edit dialog
let state; // the server's last answer
let shown; // the id of the note on the sheet
let open; // the id of the task whose words are filled in
let adding = false; // the sheet is the paste box, not a note

// Text from notes and the AI is only ever added as text, never as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(Boolean));
  return node;
}

// Says what happened, then clears the message so it doesn't sit on top of the list.
let clearing;
function say(text) {
  $('status').textContent = text;
  clearTimeout(clearing);
  clearing = setTimeout(() => { $('status').textContent = ''; }, 8000);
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
    throw new Error("Can’t reach the organiser. Check that it is still running.");
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.ok) return data;
  if (typeof data.detail === 'string') throw new Error(data.detail);
  throw new Error(reply.status === 422
    ? 'That was not accepted. Notes can be up to 12,000 characters, and dates must be real dates.'
    : 'Something went wrong in the organiser. Try again.');
}

async function refresh() {
  const next = await api(`/api/state?minutes=${$('minutes').value}`);
  const focused = document.activeElement?.id; // read after the wait, so typing elsewhere meanwhile isn't interrupted
  state = next;
  $('today').textContent = showDate(state.today);
  $('written_on').defaultValue = state.today; // changes the field only if the person hasn't
  drawWork();
  if (!state.notes.some(note => note.id === shown)) shown = everyTask()[0]?.note_id ?? state.notes[0]?.id;
  if (!everyTask().some(task => task.id === open)) open = everyTask().find(task => task.note_id === shown)?.id;
  drawSheet();
  document.querySelector('main').hidden = false;
  if (focused) $(focused)?.focus({ preventScroll: true }); // drawing again removes the focused control
}

const everyTask = () => [...state.mine, ...state.waiting, ...state.done];

function drawWork() {
  const { plan, mine, waiting, done, notes } = state;
  const byId = new Map(mine.map(task => [task.id, task]));
  const missed = plan.urgent_left_out.map(id => byId.get(id).task);
  $('intro').hidden = notes.length > 0;
  $('plan-section').hidden = !notes.length;
  $('plan').replaceChildren(...[
    missed.length && el('p', { className: 'urgent' },
      `Due now, but it doesn’t fit in this time: ${missed.join('; ')}.`),
    ...plan.tasks.map(id => drawTask(byId.get(id))),
    el('p', { className: 'hint' }, plan.tasks.length
      ? `About ${plan.minutes_used} of ${$('minutes').value} minutes planned. Times are estimates.`
      : mine.length ? 'No task fits in this time.' : 'Nothing left for you to do.'),
  ].filter(Boolean));
  drawTasks('later', mine.filter(task => !plan.tasks.includes(task.id)));
  drawTasks('waiting', waiting);
  drawTasks('done', done);
}

function drawTasks(place, tasks) {
  $(place).replaceChildren(...tasks.map(drawTask));
  $(place).parentElement.hidden = !tasks.length;
}

function drawTask(task) {
  const box = el('input', { type: 'checkbox', id: `done-${task.id}`, checked: Boolean(task.done) });
  box.addEventListener('change', () => run(async () => {
    const done = box.checked;
    try {
      await api(`/api/tasks/${task.id}`, 'PATCH', { done });
    } catch (error) {
      box.checked = Boolean(task.done); // it wasn't saved
      throw error;
    }
    await refresh();
    const name = task.task.length > 60 ? `${task.task.slice(0, 60)}…` : task.task;
    say(`${name}: ${done ? 'done' : 'back on your list'}.`);
    $('plan-title').focus({ preventScroll: true }); // the task has moved to another list
  }));
  const edit = el('button', { type: 'button', id: `edit-${task.id}`, className: 'edit' }, 'Edit');
  edit.setAttribute('aria-label', `Edit ${task.task}`);
  edit.addEventListener('click', () => openEdit(task));

  const quote = task.quote && el('button', { type: 'button', id: `quote-${task.id}`, className: 'quote', title: 'Show in the note' }, task.quote);
  if (quote) quote.addEventListener('click', () => {
    showTask(task);
    document.querySelector('mark.open')?.scrollIntoView({ block: 'nearest' });
  });
  const from = [
    task.owner ? (task.owner === 'Me' ? 'you' : task.owner) : 'no owner given',
    task.company || task.note_title,
    `about ${task.minutes} minutes`,
  ].filter(Boolean).join(', ');

  return el('div', { className: task.id === open ? 'task open' : 'task', id: `task-${task.id}` },
    box,
    el('label', { htmlFor: box.id }, task.task),
    el('p', { className: 'from hint' }, from[0].toUpperCase() + from.slice(1)),
    el('div', { className: 'due' },
      task.why && el('p', { className: task.urgent ? 'urgent' : '' }, task.why),
      (task.due || task.due_words) && el('p', { className: 'hint' }, task.due ? showDate(task.due) : `“${task.due_words}”`)),
    el('div', { className: 'rest' },
      quote,
      ...task.flags.map(flag => el('p', { className: 'query' }, flag))),
    edit);
}

// Opens a task's note with its words marked, in place of the paste box.
function showTask(task) {
  open = task.id;
  shown = task.note_id;
  adding = false;
  for (const row of document.querySelectorAll('.task')) row.classList.toggle('open', row.id === `task-${open}`);
  drawSheet();
}

function drawSheet() {
  const note = state.notes.find(note => note.id === shown);
  const form = adding || !note;
  $('note-form').hidden = !form;
  $('note').hidden = $('new-note').hidden = form;
  $('back').hidden = !note;
  document.body.classList.toggle('empty', !note);
  if (!note) return;
  $('note-pick').replaceChildren(...state.notes.map(({ id, title }) =>
    el('option', { value: id, selected: id === shown }, title)));
  $('note-title').textContent = note.title;
  $('note-from').textContent = [note.company, showDate(note.written_on)].filter(Boolean).join(', ');
  const tasks = everyTask().filter(task => task.note_id === note.id);
  $('note-summary').textContent = tasks.length ? note.summary : `${note.summary} There is nothing to do in this note.`;
  $('note-text').replaceChildren(...markUp(note.text, tasks));
}

// Splits the note where a quote starts or ends, and marks each piece that belongs to a task.
function markUp(text, tasks) {
  const found = tasks.map(task => ({ task, at: findQuote(text, task.quote) })).filter(({ at }) => at);
  const cuts = [...new Set([0, text.length, ...found.flatMap(({ at }) => at)])].sort((a, b) => a - b);
  return cuts.slice(1).map((end, i) => {
    const piece = text.slice(cuts[i], end);
    const here = found.filter(({ at }) => at[0] < end && at[1] > cuts[i]).map(({ task }) => task);
    if (!here.length) return piece;
    const target = here.find(task => task.id === open) ?? here[0];
    const link = el('a', { href: `#done-${target.id}`, title: target.task }, piece);
    link.addEventListener('click', event => {
      event.preventDefault();
      showTask(target);
      $(`done-${target.id}`).focus();
    });
    return el('mark', { className: [
      target.id === open && 'open',
      here.every(task => task.done) && 'done',
      found.some(({ task, at }) => at[1] === end && task.flags.length) && 'asked',
    ].filter(Boolean).join(' ') }, link);
  });
}

// The server ignores spacing, capitals and curly quotes when it checks a quote, so this does too.
function findQuote(text, quote) {
  if (!quote) return null;
  const pattern = quote.trim().split(/\s+/).map(word => word
    .replace(/[\\^$.*+?()[\]{}|]/g, '\\$&')
    .replace(/['‘’]/g, "['‘’]").replace(/["“”]/g, '["“”]').replace(/[-–—]/g, '[-–—]')).join('\\s+');
  const match = new RegExp(pattern, 'i').exec(text);
  return match && [match.index, match.index + match[0].length];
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
  const button = form.querySelector('.primary');
  button.disabled = form.text.readOnly = form.written_on.readOnly = true; // the form is emptied afterwards
  $('reading').hidden = false;
  $('reading').scrollIntoView({ block: 'nearest' });
  await run(async () => {
    const note = await api('/api/notes', 'POST', { text: form.text.value, written_on: form.written_on.value });
    form.reset(); // only after it is saved, so a failure never loses the pasted text
    const watching = !form.hidden; // otherwise the person has gone on to something else
    if (watching) [shown, open, adding] = [note.id, undefined, false];
    $('sheet').classList.toggle('fresh', watching);
    await refresh();
    say(note.tasks
      ? `${note.title}: ${note.tasks} task${note.tasks === 1 ? '' : 's'} found and marked in the note.`
      : `${note.title}: saved. There was nothing to do in this note.`);
    if (watching) $('note-title').focus();
  });
  $('reading').hidden = true;
  button.disabled = form.text.readOnly = form.written_on.readOnly = false;
  if (!form.hidden && document.activeElement === document.body) button.focus(); // a disabled button loses focus
});

$('new-note').addEventListener('click', () => {
  adding = true;
  drawSheet();
  $('sheet').scrollIntoView({ block: 'nearest' });
  $('text').focus();
});
$('back').addEventListener('click', () => {
  adding = false;
  drawSheet();
  $('new-note').focus();
});
$('note-pick').addEventListener('change', event => {
  shown = Number(event.target.value);
  open = everyTask().find(task => task.note_id === shown)?.id;
  drawWork();
  drawSheet();
  event.target.focus();
});
$('note-delete').addEventListener('click', async () => {
  const note = state.notes.find(note => note.id === shown);
  if (!await confirmDelete('Delete this note?', `“${note.title}” and all its tasks will be deleted. You can’t undo this.`)) return;
  run(async () => {
    await api(`/api/notes/${note.id}`, 'DELETE');
    await refresh();
    say(`${note.title}: deleted.`);
    (state.notes.length ? $('note-title') : $('text')).focus();
  });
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
  if (!await confirmDelete('Delete this task?', `“${editing.task}” will be deleted. You can’t undo this.`)) return;
  run(async () => {
    await api(`/api/tasks/${editing.id}`, 'DELETE');
    $('edit').close();
    await refresh();
    $('plan-title').focus();
  }, $('edit-error'));
});

$('sheet').addEventListener('animationend', () => $('sheet').classList.remove('fresh')); // the marks are drawn once
$('minutes').addEventListener('change', () => run(refresh));
// A page left open overnight would otherwise keep yesterday's date and order.
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh().catch(() => {}); });
run(refresh);
