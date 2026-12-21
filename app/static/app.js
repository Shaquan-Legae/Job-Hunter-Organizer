// Draws what /api/state returns. Every change goes to the server, then the page is drawn again.
const $ = id => document.getElementById(id);
const day = new Intl.DateTimeFormat('en-ZA', {
  weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});
const showDate = iso => day.format(new Date(iso)); // a bare date is read as UTC, so it is shown as UTC
let editing; // a copy of the task in the edit dialog, new each time it opens
let state; // the server's last answer
let shown; // the id of the note on the sheet
let open; // the id of the task whose words are filled in
let adding = false; // the sheet is the paste box, not a note
let answer; // the last question and the places in the notes that answer it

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
  throw new Error(reply.status === 413
    ? 'That is too long. Notes can be up to 12,000 characters.'
    : 'Something went wrong in the organiser. Try again.');
}

let asked = 0; // numbers the requests, so a slow old answer can't replace a newer one
let drawn = 0;
async function refresh(quiet) {
  const turn = ++asked;
  const minutes = $('minutes').value;
  const next = { ...await api(`/api/state?minutes=${minutes}`), minutes };
  if (turn < drawn) return;
  drawn = turn;
  if (quiet && JSON.stringify(next) === JSON.stringify(state)) return; // keeps focus and selected text
  const focused = document.activeElement?.id; // read after the wait, so typing elsewhere meanwhile isn't interrupted
  state = next;
  $('today').textContent = showDate(state.today);
  $('written_on').defaultValue = state.today; // changes the field only if the person hasn't
  if (!state.notes.some(note => note.id === shown)) shown = everyTask()[0]?.note_id ?? state.notes[0]?.id;
  if (answer?.places.length) {
    answer.places = answer.places.filter(isSaved);
    if (!answer.places.length) answer = undefined; // its note was deleted
  }
  if (!everyMark().some(mark => mark.id === open)) open = firstTask();
  drawWork();
  drawSheet();
  document.querySelector('main').hidden = false;
  if (focused) $(focused)?.focus({ preventScroll: true }); // drawing again removes the focused control
}

const everyTask = () => [...state.mine, ...state.waiting, ...state.done];
const firstTask = () => everyTask().find(task => task.note_id === shown)?.id;
const everyMark = () => [...answer?.places ?? [], ...everyTask()];

const isSaved = place => state.notes.some(note => note.id === place.note_id);

function drawWork() {
  const { plan, mine, waiting, done, notes } = state;
  const byId = new Map(mine.map(task => [task.id, task]));
  const missed = plan.urgent_left_out.map(id => byId.get(id).task);
  $('intro').hidden = notes.length > 0;
  $('ask-form').hidden = !notes.length;
  $('print').hidden = !mine.length && !waiting.length;
  drawAnswer();
  $('plan-section').hidden = !notes.length;
  $('plan').replaceChildren(...[
    missed.length && el('p', { className: 'urgent' },
      `Due now, but it doesn’t fit in this time: ${missed.join('; ')}.`),
    ...plan.tasks.map(id => drawTask(byId.get(id))),
    el('p', { className: 'hint' }, plan.tasks.length
      ? `About ${plan.minutes_used} of ${state.minutes} minutes planned. Times are estimates.`
      : mine.length ? 'No task fits in this time.' : 'Nothing left for you to do.'),
  ].filter(Boolean));
  drawTasks('later', mine.filter(task => !plan.tasks.includes(task.id)));
  drawTasks('waiting', waiting);
  drawTasks('done', done);
}

function drawAnswer() {
  $('answer').hidden = !answer;
  if (!answer) return;
  $('answer-title').textContent = answer.question;
  $('places').replaceChildren(...[
    ...answer.places.map(place => el('div', { className: place.id === open ? 'place open' : 'place', id: `task-${place.id}` },
      drawQuote(place), el('p', { className: 'hint' }, place.note_title))),
    !answer.places.length && el('p', {}, 'Your notes don’t say.'),
    answer.left_out && el('p', { className: 'hint' }, `Only your newest notes were searched. Older notes left out: ${answer.left_out}.`),
  ].filter(Boolean));
}

function drawQuote(mark) {
  const quote = el('button', { type: 'button', id: `quote-${mark.id}`, className: 'quote', title: 'Show in the note' }, mark.quote);
  quote.addEventListener('click', () => {
    showMark(mark);
    document.querySelector('mark.open')?.scrollIntoView({ block: 'nearest' });
  });
  return quote;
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
    const name = task.task.length > 60 ? `${[...task.task].slice(0, 60).join('')}…` : task.task;
    say(`${name}: ${done ? 'done' : 'back on your list'}.`);
    // The task has moved to another list. If the person has moved on too, leave them where they are.
    if (['', box.id].includes(document.activeElement.id)) $('plan-title').focus({ preventScroll: true });
  }));
  const edit = el('button', { type: 'button', id: `edit-${task.id}`, className: 'edit' }, 'Edit');
  edit.setAttribute('aria-label', `Edit ${task.task}`);
  edit.addEventListener('click', () => openEdit(task));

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
      task.quote && drawQuote(task),
      ...task.flags.map(flag => el('p', { className: 'query' }, flag))),
    edit);
}

// Opens the note a task or answer came from, with its words marked, in place of the paste box.
function showMark(mark) {
  open = mark.id;
  shown = mark.note_id;
  adding = false;
  for (const row of document.querySelectorAll('.task, .place')) row.classList.toggle('open', row.id === `task-${open}`);
  drawSheet();
}

// The saved notes, newest first, under headings like a chat history.
function drawLibrary() {
  const groups = new Map();
  for (const note of state.notes) {
    const days = (new Date(state.today) - new Date(note.written_on)) / 864e5;
    const heading = days < 0 ? 'Upcoming' : days === 0 ? 'Today' : days === 1 ? 'Yesterday' : days <= 7 ? 'Last 7 days' : days <= 30 ? 'Last 30 days' : 'Older';
    groups.set(heading, [...groups.get(heading) ?? [], note]);
  }
  $('library').hidden = false;
  $('library-toggle').hidden = $('new-note').hidden = !state.notes.length;
  $('library-toggle').textContent = `Your notes (${state.notes.length})`;
  $('library-list').replaceChildren(...groups.size ? [...groups].flatMap(([heading, notes]) => [
    el('h3', {}, heading),
    el('ul', {}, ...notes.map(note => el('li', {}, drawEntry(note)))),
  ]) : [el('p', { className: 'hint' }, 'The notes you add are listed here.')]);
}

function drawEntry(note) {
  const left = [...state.mine, ...state.waiting].filter(task => task.note_id === note.id).length;
  const entry = el('button', { type: 'button', id: `note-${note.id}`, className: 'entry' },
    el('span', {}, note.title),
    el('span', { className: 'hint' }, [note.company, left ? `${left} to do` : 'nothing to do'].filter(Boolean).join(', ')));
  if (note.id === shown && $('note-form').hidden) entry.setAttribute('aria-current', 'true');
  entry.addEventListener('click', () => {
    shown = note.id;
    open = firstTask();
    adding = false;
    showLibrary(false);
    drawWork();
    drawSheet();
    $('sheet').scrollTop = 0;
    $(entry.id).focus({ preventScroll: true }); // drawing again removed the button
    if ($('library-toggle').offsetParent) $('note-title').focus(); // on a small screen the list has closed
  });
  return entry;
}

function showLibrary(visible) {
  $('library').classList.toggle('shown', visible);
  $('library-toggle').setAttribute('aria-expanded', visible);
}

function drawSheet() {
  const note = state.notes.find(note => note.id === shown);
  const form = adding || !note;
  $('note-form').hidden = !form;
  $('note').hidden = form;
  $('new-note').classList.toggle('primary', !form); // one main button at a time
  drawLibrary();
  $('back').hidden = !note;
  document.body.classList.toggle('empty', !note);
  if (!note) return;
  $('note-title').textContent = note.title;
  $('note-from').textContent = [note.company, showDate(note.written_on)].filter(Boolean).join(', ');
  const tasks = everyTask().filter(task => task.note_id === note.id);
  $('note-summary').textContent = tasks.length ? note.summary : `${note.summary} There is nothing to do in this note.`;
  $('note-text').replaceChildren(...markUp(note.text, everyMark().filter(mark => mark.note_id === note.id)));
}

// Splits the note where a quote starts or ends, and marks each piece that belongs to a task or an answer.
function markUp(text, tasks) {
  const found = tasks.map(task => ({ task, at: findQuote(text, task, tasks) })).filter(({ at }) => at);
  const cuts = [...new Set([0, text.length, ...found.flatMap(({ at }) => at)])].sort((a, b) => a - b);
  return cuts.slice(1).map((end, i) => {
    const piece = text.slice(cuts[i], end);
    const here = found.filter(({ at }) => at[0] < end && at[1] > cuts[i]).map(({ task }) => task);
    if (!here.length) return piece;
    const target = here.toSorted((a, b) => a.quote.length - b.quote.length)[0]; // the most exact one
    const link = el('a', { href: `#done-${target.id}`, title: target.task ?? answer.question }, piece);
    link.addEventListener('click', event => {
      event.preventDefault();
      showMark(target);
      ($(`done-${target.id}`) ?? $(`quote-${target.id}`)).focus();
    });
    return el('mark', { className: [
      here.some(task => task.id === open) && 'open',
      here.every(task => task.done) && 'done',
      found.some(({ task, at }) => at[1] === end && task.flags?.length) && 'asked',
    ].filter(Boolean).join(' ') }, link);
  });
}

// The server ignores spacing, capitals and curly quotes when it checks a quote, so this does too.
// When tasks share the same words, the first task gets the first place they appear, and so on.
function findQuote(text, { id, quote }, tasks) {
  if (!quote) return null;
  const pattern = quote.trim().split(/\s+/).map(word => word
    .replace(/[\\^$.*+?()[\]{}|]/g, '\\$&')
    .replace(/['‘’]/g, "['‘’]").replace(/["“”]/g, '["“”]').replace(/[-–—]/g, '[-–—]')).join('\\s+');
  const all = [...text.matchAll(new RegExp(pattern, 'gi'))].map(hit => [hit.index, hit.index + hit[0].length]);
  const whole = all.filter(([start, end]) => !/\w/.test(text[start - 1] ?? '') && !/\w/.test(text[end] ?? '')); // not "call Sam" in "recall Sam"
  const places = whole.length ? whole : all;
  return places[tasks.filter(task => task.quote === quote && task.id < id).length] ?? places[0];
}

function openEdit(task) {
  editing = { ...task };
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
  const task = editing;
  $('status').textContent = place.textContent = '';
  if (!$('edit').open) $('error').textContent = ''; // an error behind the dialog hasn't been read yet
  try {
    await action();
  } catch (error) {
    if (!$('edit').open || editing !== task) place = $('error'); // never in another task's dialog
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
      ? `${note.title}: ${note.tasks} task${note.tasks === 1 ? '' : 's'} found.`
      : `${note.title}: saved. There was nothing to do in this note.`);
    if (watching) $('note-title').focus();
  });
  $('reading').hidden = true;
  button.disabled = form.text.readOnly = form.written_on.readOnly = false;
  if (!form.hidden && document.activeElement === document.body) button.focus(); // a disabled button loses focus
});

$('ask-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.target;
  const button = form.querySelector('button');
  const question = form.question.value.trim();
  button.disabled = true;
  await run(async () => {
    clearTimeout(clearing); // an older message's timer would clear this one
    $('status').textContent = 'Looking through your notes…';
    const found = await api('/api/ask', 'POST', { question });
    const focused = document.activeElement.id; // read after the wait and before drawing removes it
    answer = { ...found, question, places: found.places.filter(isSaved).map((place, i) => ({ ...place, id: `answer-${i}` })) };
    if (answer.places.length && $('note-form').hidden) showMark(answer.places[0]); // never covers a note being written
    else if (!everyMark().some(mark => mark.id === open)) open = firstTask();
    drawWork();
    drawSheet(); // the last answer's marks go
    if (matchMedia('(min-width: 62rem)').matches) document.querySelector('mark.open')?.scrollIntoView({ block: 'center' });
    say(`Places found: ${answer.places.length}.`);
    if (['', 'question'].includes(focused)) $('answer-title').focus();
    else $(focused)?.focus({ preventScroll: true });
  });
  if ($('error').textContent) $('status').textContent = '';
  button.disabled = false;
  if (document.activeElement === document.body) button.focus(); // a disabled button loses focus
});
$('answer-close').addEventListener('click', () => {
  answer = undefined;
  open = firstTask();
  drawWork();
  drawSheet();
  $('question').focus();
});

$('print').addEventListener('click', () => window.print());
const title = document.title;
window.addEventListener('beforeprint', () => { document.title = `To-do list, ${$('today').textContent}`; }); // the PDF's file name
window.addEventListener('afterprint', () => { document.title = title; });

$('new-note').addEventListener('click', () => {
  adding = true;
  showLibrary(false);
  drawSheet();
  $('sheet').scrollIntoView({ block: 'nearest' });
  $('text').focus();
});
$('back').addEventListener('click', () => {
  adding = false;
  drawSheet();
  $('new-note').focus();
});
$('library-toggle').addEventListener('click', () => showLibrary(!$('library').classList.contains('shown')));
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
  const task = editing; // the dialog may show another task by the time this is saved
  run(async () => {
    await api(`/api/tasks/${task.id}`, 'PATCH',
      { ...values, due: values.due || null, minutes: Number(values.minutes) });
    if (editing === task) $('edit').close();
    await refresh();
  }, $('edit-error'));
});

$('edit').addEventListener('close', () => $(`edit-${editing.id}`)?.focus({ preventScroll: true }));
$('edit-cancel').addEventListener('click', () => $('edit').close());
$('edit-delete').addEventListener('click', async () => {
  const task = editing;
  if (!await confirmDelete('Delete this task?', `“${task.task}” will be deleted. You can’t undo this.`)) return;
  run(async () => {
    await api(`/api/tasks/${task.id}`, 'DELETE');
    if (editing === task) $('edit').close();
    await refresh();
    if (!$('edit').open) $('plan-title').focus();
  }, $('edit-error'));
});

$('sheet').addEventListener('animationend', () => $('sheet').classList.remove('fresh')); // the marks are drawn once
$('minutes').addEventListener('change', () => run(() => refresh()));
// A page left open overnight would otherwise keep yesterday's date and order.
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  if (state) refresh(true).catch(() => {});
  else run(() => refresh()); // the first load failed, so this clears its error
});
run(() => refresh());
