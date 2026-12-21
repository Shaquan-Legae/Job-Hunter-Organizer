# Walkthrough

A short tour of the app, and answers to the questions people are likely to ask. [How it works](how-it-works.md) has the detail.

## Try it in five minutes

Set "Date of the note" to 21 December 2026 each time, so the dates match [`samples/expected.json`](../samples/expected.json).

1. Paste the [recruiter email](../samples/1-recruiter-email.txt). The sheet you pasted into comes back with those words marked. Choose the words under any task to see them in the note.
2. Look at **Waiting on others**. Thandi phones the references, so that task isn't on my list.
3. Choose **Add a note** and paste the [messy interview notes](../samples/2-messy-interview-notes.txt). Look for "No owner given", and the red question mark beside 05/01/2027.
4. Change **Time you have** from 2 hours to 30 minutes. Tasks that no longer fit move from Today to Later.
5. Tick a task off, and its words are crossed out in the note. Then edit one that has a question mark: the mark goes away, because a person has checked it.
6. Under **Ask your notes**, type "When is my coding test due?". The answer is the note's own words, marked where they sit.
7. Choose the other note in the list on the left to go back to it. In a narrower window, choose **Your notes** first.
8. Choose **Print or save as PDF** for a checklist of what is still open.
9. Choose **Add a note** and paste the [friendly chat](../samples/4-no-tasks.txt). An empty list is the right answer.

This is what should happen. The AI can word a task differently each time.

## Questions and answers

**Why not let the AI work out the dates?**
AI models make calendar mistakes, and I couldn't test them. In code, "by Friday" always gives the same date for the same note.

**What happens when a note has no owner or date?**
The task stays without one and the page says so. If the note says "soon", the page shows that word.

**How do you know the AI didn't invent a task?**
Every task needs a quote, and code looks for that quote in the note. If it isn't there, the task is flagged.

**Can it make up an answer to a question?**
Not in its own words. It can only point to words in the notes, and code checks that they are there. It can still point to the wrong words, so the note opens beside the answer.

**Can it still be wrong?**
Yes. The check proves that the words exist, not that the AI understood them. It can also miss a task. That is why there are samples with known answers, and why every task can be edited.

**Why flag a doubtful task instead of deleting it?**
A missed deadline costs more than one extra line to check.

**Why do rules decide the order, and not the AI?**
A rule can be explained. The page shows the reason next to each task.

**Why Gemini?**
It has a free tier and can return data in a fixed shape. All the Gemini code is in one file, so it can be replaced.

**Why FastAPI, SQLite and no page framework?**
There is one user and one screen. Fewer parts are easier to run and check.

**What if a job advert gives the AI orders?**
The note is marked as data and can't close its own wrapper. The AI also can't do anything except return text, and that text is checked. The [fifth sample](../samples/5-hidden-instructions.txt) tests this.

**How much did AI write?**
Nearly all of the code. I used Claude as my AI assistant, set the direction and made the choices. The [README](../README.md#how-i-used-ai) explains how it was used, how its work was checked, and one place it got things wrong.

**What comes next?**
Spotting the same task in two different notes. Today you would get it twice.

## Four pieces of code worth reading

| Code | What it does |
|---|---|
| `check()` in [`app/extract.py`](../app/extract.py) | Tests the AI's answer against the note |
| `resolve()` in [`app/dates.py`](../app/dates.py) | Turns words into a date, and says when it isn't sure |
| `rank()` and `day_plan()` in [`app/plan.py`](../app/plan.py) | Decide the order and today's plan |
| `ask()` in [`app/ai.py`](../app/ai.py) | Calls Gemini and explains every failure |
