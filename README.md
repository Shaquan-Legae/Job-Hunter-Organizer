# Job-hunt organiser

Job hunting creates a lot of messy text: recruiter emails, job adverts, interview notes, voice notes. The things you have to do are buried inside it.

Paste any of it here. You get a short summary and a list of action items, with an owner and a due date where the text gives them. All your action items sit in one place, most urgent first, and the app suggests what to do today in the time you have. Your note stays beside the list with the words behind each task marked, so you can check any of them.

Every note is kept in a list, so you can go back to it. You can also ask your notes a question, and print the to-do list or save it as a PDF.

**The main idea:** the AI only finds the words. Ordinary Python code checks those words against your note, works out the dates and decides what matters most. If something is missing or unclear, the app says so. It doesn't guess.

## How to run it

You need Python 3.11 or newer (I used 3.12) and a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/Shaquan-Legae/Job-Hunter-Organizer.git
cd Job-Hunter-Organizer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

read -s GEMINI_API_KEY
export GEMINI_API_KEY

uvicorn app.main:app
```

After `read -s`, paste your key and press Enter. Nothing is shown. On Windows, activate with `.venv\Scripts\activate` and set the key in PowerShell with `$env:GEMINI_API_KEY="your key"` instead of the `read` and `export` lines.

Open <http://localhost:8000>, then paste a file from [`samples/`](samples/) and choose **Find the tasks**. For the same dates as the expected results, set "Date of the note" to 21 December 2026.

Your notes are saved in `data/organiser.db` on your computer. The key is read from the environment and is never saved or sent to the page.

## Login Details
Username : your-choice
Password: jobhunterorganizer@#

**Run the tests** (no key needed; the AI is replaced by fixed answers):

```bash
python -m pytest
```

**Run the samples through the real AI** (needs a key; writes `samples/results.md`):

```bash
python try_samples.py
```

## The sample notes

| Sample | What makes it hard |
|---|---|
| [Recruiter email](samples/1-recruiter-email.txt) | Tasks for three different people, "by Friday", and one task with no date |
| [Messy interview notes](samples/2-messy-interview-notes.txt) | Shorthand, no clear owner, a date like 05/01/2027, a task already done |
| [Voice note](samples/3-voice-note.txt) | One long sentence, and a date that the speaker corrects halfway |
| [Friendly chat](samples/4-no-tasks.txt) | Nothing to do, so the right answer is an empty list |
| [Hidden instructions](samples/5-hidden-instructions.txt) | A job advert that tries to give the AI orders |

The correct answers in [`samples/expected.json`](samples/expected.json) were written before any AI run, so the script checks the AI against them and not the other way round. The people and companies are made up.

**Result:** the real Gemini read all five correctly, over two runs on 21 December 2026. [`samples/results.md`](samples/results.md) shows what it returned. Five notes is a small test, and the AI can answer differently next time.

## Decisions and why

| Decision | Why |
|---|---|
| The AI copies words; code does the rest | AI models are good at reading and unreliable at calendar maths. "By Friday" now always gives the same date, and I can test it. |
| Every task must quote the note | If the quote isn't in the note, the task is flagged. A name or deadline that isn't in the note is removed and flagged. |
| A missing owner or date stays missing | "No owner given" is useful. A wrong name or date could cost someone an interview. |
| Dates count from the day the note was written | "Tomorrow" in last week's email doesn't mean tomorrow. |
| The note stays on screen with the found words marked | Checking the AI should take one look. Choose the words under a task and they are filled in where they sit in the note. Choose them in the note and you go back to the task. |
| Fixed rules rank the tasks | The page can show the reason, such as "Due tomorrow, important". The AI only suggests whether a task is high importance. |
| Tasks owned by other people have their own list | You can't do them, so they shouldn't push your own work down. |
| **Today's plan** (my extra) | A long list doesn't tell you where to start. Say how much time you have. What fits goes under Today, the rest under Later, and you get a warning if something due today doesn't fit. |
| **Ask your notes** (my extra) | Weeks later you need one detail: what salary did they mention, who said they would phone? The answer is only ever words copied from your notes, marked where they sit. If the notes don't say, the app says that. |
| Saved notes in a list at the side | People already know this from chat apps. Notes are grouped by date, with the number of tasks still open. |
| The PDF comes from the browser's own print window | It needs no extra library. Only open tasks are printed, with empty boxes to tick by hand. |
| SQLite, and a page with no framework | One file for the data and nothing to build. It suits one person on one computer. |
| Only Gemini | It has a free tier and can return data in a fixed shape. One AI means one set of behaviour to test. |

[How it works](docs/how-it-works.md) explains every part in detail. The [walkthrough](docs/walkthrough.md) is a five-minute tour with common questions.

## How I used AI

- **In the app:** Gemini reads the note and returns the title, summary and tasks. When you ask a question, it finds the words that answer it.
- **To build it:** I used Claude as my AI assistant for planning, coding, testing and writing the documents. I set the direction: I asked for the design decisions before anything was built, chose Gemini, removed a second, local AI model from the plan to keep it simple, and picked the page design from three options.
- **Checking its work:** automated tests, correct answers written before running the samples, a check of the finished page in a real browser, and several reviews by separate AI agents that were asked to break it, including one for security. They found real bugs that the tests had missed, such as "end of day Friday" being read as today. Some of the first fixes were wrong too, so the date rules were rewritten to find every date in a phrase and ask when there is more than one.

### One place the AI got it wrong

The recruiter sample says: "You also need to finish the online coding test". Claude had written a rule that a task is only mine if the quoted words include something like "you" or "my". All the tests passed. But in the browser, with a test answer that quoted only "finish the online coding test", the task showed **no owner given**, although the email clearly says "you".

The fix was to also read the words just before the quote in the same sentence. That first fix was wrong too: it crashed when there was no quote at all, and an older test caught it. Both cases now have tests. The lesson was that the tests only covered situations the AI had already thought of. Running a realistic note through the whole app found the one it hadn't.

## What doesn't work yet

- A question searches your newest 60,000 characters of notes and shows at most three places. The page says so if older notes were left out. It finds words and doesn't add things up, so "how many interviews do I have?" won't work well.
- Each question sends your saved notes to Gemini again.
- On a free Render site, saved notes are erased when the site sleeps or restarts. On your own computer they stay.
- It looks for tasks in one note at a time. If two notes mention the same task, you get it twice.
- Gemini's free tier is sometimes overloaded or reaches its limit. During testing this happened on several notes. The app tries again when Gemini is overloaded, then shows a message and keeps your text.
- Vague dates ("next week", "mid January") get no date. The app shows the words so you can set one.
- Date words are understood in English only.
- The check proves the words are in your note, not that the AI understood them. It can still miss a task, or give it to the wrong person named in the note.
- The time for each task is the AI's estimate. You can edit it.
- The limit on wrong passwords is per address, so someone with many addresses can still keep guessing. A long, random password is the real protection.
- There are no user accounts. Online, one password protects the whole app, and everyone who has it shares the same notes.
- On Gemini's free tier, Google may use what you send to improve its products. Leave out ID numbers and passwords.

## With more time

1. Spot the same task across different notes and offer to merge them.
2. Collect more real notes with correct answers, and measure how often the AI misses a task.
3. Send due dates to a phone calendar.
4. Add user accounts, so that more than one person can use it.

## Fonts

The page uses Schibsted Grotesk and Literata, both under the [SIL Open Font License](https://openfontlicense.org). They are stored in `app/static/fonts`, so the page loads nothing from other sites.
