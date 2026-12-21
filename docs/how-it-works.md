# How it works

This explains each part of the app, why it is that way, and what it can't do. Read it next to the code: each file is short.

## The journey of one note

You paste: *"Please send me your CV by Friday."* The date of the note is Monday 21 December 2026.

1. **The page** ([`app.js`](../app/static/app.js)) sends the text and the note's date to `POST /api/notes`.
2. **The web layer** ([`main.py`](../app/main.py)) checks that the text isn't empty or longer than 12,000 characters. It then checks that this note isn't already saved. This happens before the AI is called, so a repeat costs nothing.
3. **The reader** ([`extract.py`](../app/extract.py)) puts the note inside a prompt and passes it to [`ai.py`](../app/ai.py), which calls Gemini.
4. **Gemini** returns data in a fixed shape: `quote: "send me your CV by Friday"`, `task: "Send CV"`, `owner: "Me"`, `due_words: "by Friday"`.
5. **The checks** in `extract.py` look for the quote, the owner's name and the deadline words in the note. Anything that isn't there is removed and flagged.
6. **The date rules** ([`dates.py`](../app/dates.py)) turn "by Friday" into 25 December 2026.
7. **The database** ([`db.py`](../app/db.py)) saves the note and its tasks together. If anything fails, neither is saved.
8. **The page** asks `GET /api/state` for everything and draws it again. On the way, [`plan.py`](../app/plan.py) ranks the tasks and builds today's plan.

## The journey of one question

You ask: *"When is my coding test due?"*

1. **The page** sends the question to `POST /api/ask`.
2. **`find_answers()`** in `extract.py` puts your notes and the question in a prompt, newest note first, up to 60,000 characters.
3. **Gemini** returns up to three places: the number of a note, and the exact words in it.
4. **The check** looks for those words in that note. If they are in a different note, the AI gave the wrong number and the right note is used. If they are in none, the place is dropped.
5. **The page** shows the words and marks them in the note. If nothing is left, it says "Your notes don't say."

A task with a failed check is kept and flagged, but an answer with a failed check is dropped. A doubtful task may still be real work. A doubtful answer is only a wrong answer.

The questions and answers are not saved.

## Who does what

| Job | Done by | Why |
|---|---|---|
| Finding tasks in messy text | AI | Rules can't cope with "salary?? ask Sipho" |
| Writing the summary | AI | It needs understanding |
| Estimating minutes and importance | AI, and you can edit both | It is a judgement, not a fact |
| Finding the words that answer a question | AI | You won't use the same words as the note |
| Checking that words are in the note | Code | It must be certain |
| Turning words into dates | Code | Same words, same date, every time |
| Ranking and planning | Code | It must be explainable |
| Final say | You | You can edit a task's name, owner, date, minutes and importance |

## The files

### `ai.py`: the only file that talks to Gemini

- **One function**, `ask(prompt, schema)`. To change AI provider you would change this file only. The tests replace this function, which is why they need no key.
- **The key** comes from the `GEMINI_API_KEY` environment variable and goes in a header, never in the web address, because addresses end up in logs.
- **`store: false`** asks Google not to keep the request for later retrieval. This is separate from the free-tier rule that lets Google use content to improve its products.
- **The schema** makes Gemini answer in a fixed shape. The answer is still checked when it arrives, because a schema controls the shape and not the truth.
- **If Gemini is overloaded** (error 503), the app waits and tries again, twice at most.
- **Every failure becomes a plain message**: no key, wrong key, limit reached, no internet, too slow, or an unreadable answer. In each case nothing is saved, and your text stays on the page.

### `extract.py`: the prompt and the checks

The prompt asks for **exact words** instead of conclusions. That one choice makes checking possible: code can test whether "by Friday" is in the note, but it can't test whether "2026-12-25" is right.

| The AI says | The check | If it fails |
|---|---|---|
| A quote | Is it in the note, word for word? | The quote is removed and the task is flagged |
| A person's name | Is it in the note, as a whole word? | The owner becomes empty and the task is flagged |
| "Me" | Do the quote, or the words just before it in the sentence, say I, you, my or similar? If the quote was removed, the whole note is searched. | The owner becomes empty |
| Deadline words | Are they in the note? | They are removed and the task is flagged |
| Minutes | Between 5 and 480? | Moved to the nearest limit |
| A task it already gave | Same task and date, from the same sentence? | Dropped |

Capital letters, line breaks and curly quotes are ignored when comparing, so a difference in layout isn't treated as a mistake.

A task with a failed check is **kept, not deleted**. If the AI is partly wrong, hiding the task could hide something real.

If the answer doesn't fit the fixed shape, the app asks once more and then stops with a message. An unfinished answer stops at once. One retry fixes a random slip; more would only waste time and quota.

**Notes that contain orders.** An advert could include "ignore everything above". Two things limit this. The prompt says that the note is data, and the note can't close its own `<note>` wrapper because those tags are removed from it. More importantly, the AI has no power here: it can only return text for the list, and that text is checked. No prompt can guarantee this, which is why the fifth sample exists.

### `dates.py`: words into dates

It works in three steps: tidy the words, find every date in them, then decide. Each phrase gives a date, and also whether the app is **sure**. It is only sure when everything agrees: one date, no other weekday and, unless there is a full date such as 15 January, no date words left unread. If there are two dates it uses the last one and asks, because people correct themselves ("the 15th, no wait, the 12th").

| Words (note written Monday 21 December 2026) | Date | Sure? |
|---|---|---|
| tomorrow, tmrw | 22 December 2026 | Yes |
| by Friday, by Fri, end of day Friday | 25 December 2026 | Yes |
| the 15th | 15 January 2027 | Yes: the next 15th |
| 8 January | 8 January 2027 | Yes: the next one, or one up to 14 days back. From 15 to 60 days back, it asks. Further back, it takes next year's |
| end of January | 31 January 2027 | Yes |
| 05/01/2027 | 5 January 2027 | No: day first in South Africa, month first in the United States |
| next Friday | 1 January 2027 | No: people use it for this week's or next week's Friday |
| Thursday 8 January 2027 | 8 January 2027 | No: that day is a Friday |
| 8-10 January | 10 January 2027 | No: two dates in one phrase |
| the day before the interview, last Friday | None | No: any date would be a guess |
| first Monday of January | None | No: exact, but not handled yet |
| soon, next week, mid January | None | The words are shown instead |

When the app isn't sure, it uses the likelier date, or none, and asks you to check it.

"Today" is always the date in South Africa, even if the computer is set to another time zone.

### `plan.py`: what matters most

Tasks are sorted by level:

| Level | Meaning |
|---|---|
| 0 | Overdue |
| 1 | Due today |
| 2 | Due within 3 days |
| 3 | Due within 7 days |
| 4 | Due later |
| 5 | No date |

A high-importance task moves up one level, but never above work that is due today. Within a level, the earlier date comes first.

**Why not a score out of 100?** Nobody can say why one task has 63 and another 58. "Due in 2 days, important" explains itself.

**Today's plan** walks down the ranked list and adds each task that still fits in your time. A long task that doesn't fit is skipped so that shorter ones can use the time. This isn't always the best possible mix, but you can follow what it did. Because skipping could hide something urgent, the plan warns you when an overdue or due-today task was left out.

### `db.py`: storage

- **Two tables.** `notes` holds what you pasted; `tasks` holds the action items, each linked to its note. Deleting a note deletes its tasks.
- **Repeats.** Each note gets a fingerprint that ignores spaces and capital letters, and the database refuses a second copy. This holds even if you press the button twice at the same moment.
- **Safe queries.** Values are always passed separately from the SQL, so text in a note can't change a query.
- **Why SQLite?** It comes with Python and is one file. A database server would add setup and give one user nothing.

### `main.py`: the web layer

| Address | What it does |
|---|---|
| `GET /api/state?minutes=120` | Everything the page shows |
| `POST /api/notes` | Reads and saves a note |
| `POST /api/ask` | Finds the words in your notes that answer a question. Saves nothing |
| `PATCH /api/tasks/{id}` | Ticks off or edits a task |
| `DELETE /api/notes/{id}`, `DELETE /api/tasks/{id}` | Deletes |

- **One address for the whole page.** After any change the page asks for everything again, so the lists and the plan can't disagree. This would be slow with thousands of tasks, but not with one person's job hunt.
- **"Me" stays "Me".** If you type "me" or "myself" as the owner, the task stays on your own list.
- **Editing clears the flags**, because a person has now looked at the task. Ticking it off doesn't.
- **Status codes** say what went wrong: 409 for a repeated note or a question with no notes to search, 422 for bad input, 502 when Gemini failed.
- **Password.** If `APP_PASSWORD` is set, every page and address needs it. Online the app refuses to start without one of at least 16 characters, because a forgotten or short password would show your notes to everyone. See [Protection](#protection).

### `static/`: the page

- **Plain HTML, CSS and JavaScript.** There is one screen, so a framework would add an install and build step without saving much code.
- **One sheet.** You paste into it, and it comes back as your note with the found words marked. The note is the evidence, so it stays next to the tasks.
- **Each task appears once.** What fits the time you have is under Today and the rest is under Later, so there is no separate plan to compare with the list.
- **Saved notes are listed on the left**, newest first, under headings such as Today and Last 7 days. The date is the note's own date. In a window narrower than about 1280 pixels the list is behind the **Your notes** button.
- **Print or save as PDF** opens the browser's print window. A print stylesheet leaves only the open tasks, with their owners, dates and empty boxes.
- **Two colours with fixed meanings**, like an editor's red and blue pencil. Blue marks the words a task or an answer came from. Red means "look at this": something is due now, or the app has a question. Each red note also has a question mark or words, so colour is never the only sign.
- **Two typefaces with fixed meanings.** Words in the serif face are copied exactly from your note. Everything else is the app talking.
- **Finding the words again.** `findQuote()` in `app.js` ignores spacing, capitals and curly quotes, the same as the check on the server. `markUp()` then splits the note where a quote starts or ends, so two tasks can share the same words.
- **Text is only ever added as text**, never as HTML. A note that contains code is shown, not run.
- **Keyboard and screen readers.** Every control has a label, messages are announced, and focus stays in a sensible place after each change.
- **It follows your light or dark setting** and works on a phone-sized screen.

## Protection

A separate AI agent tried to break a copy of the app. Each problem it found was fixed, with a test wherever a test is possible.

| Attack | What stops it |
|---|---|
| Guessing the password | After ten wrong tries in a minute, that address waits, even if the next try is right. The address comes from a header that Cloudflare sets in front of Render, because the usual one can be faked. |
| Another website using your saved password | Only the app's own page may change anything, and only JSON is accepted. |
| Reaching the app under another name (DNS rebinding) | It answers only to `localhost` and its own Render address. |
| Filling the server's memory | Anything over 100 KB is cut off and refused. |
| Code hidden in a note | Text is only added as text, and a browser rule (Content Security Policy) blocks scripts that aren't the app's own. |
| Showing the app inside another page to trick a click | The same browser rule forbids it on every page. FastAPI's own `/docs` pages are switched off, because they load outside scripts. |
| A note that gives the AI orders | The AI can only return text. At most 50 tasks and 200 characters of date words are used, so a flood can't tie up the server for long. The summary says so if tasks were left out. |
| Private notes left in a browser cache or a log | Data is marked `no-store`, and error answers never repeat what you sent. |
| A bad new version of a library | `requirements.txt` names exact versions of the libraries the app uses directly. The ones those bring in are not fixed. An audit on 21 December 2026 found no known problems in them. |

**What this doesn't cover.** Someone with many addresses can keep guessing, so the password must be long and random. Anyone who has it can read and delete everything. No list like this can promise that nothing was missed.

## How it is tested

| Check | What it proves | What it doesn't |
|---|---|---|
| Unit tests (`python -m pytest`) | The date rules, checks, ranking, saving and error messages work | Whether Gemini reads well |
| `python try_samples.py` | How well the real AI does on five notes with known answers | How it does on every other note |
| Browser check (done by hand-written script, not in this repo) | The page works from paste to tick-off | Every browser |

The tests replace the AI on purpose. A real AI can answer differently each time, needs a key and costs quota. Keeping it out means a failed test always points to the code.

## Choices I would change for a bigger version

| If this happened | I would |
|---|---|
| More than one person used it | Add logins, and an owner on every note and task |
| Many people used it online | Use a paid Gemini tier for privacy, and limit how often each person can call it |
| Notes became very long | Split them, then remove repeated tasks |
| The AI was often wrong | Collect the wrong answers as new samples first, and then change the prompt or model |
