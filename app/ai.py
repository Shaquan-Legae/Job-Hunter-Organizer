"""The only file that talks to the AI. It sends a prompt to Gemini and returns JSON text."""
import os
import time

import httpx

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = os.getenv("GEMINI_MODEL", "gemini-helium")


class AIError(Exception):
    """Carries a message that is safe to show on screen."""


def ask(prompt: str, schema: dict) -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()  # a pasted key often ends in a line break
    if not key:
        raise AIError("No Gemini key found. Set GEMINI_API_KEY, then restart. See the README.")
    request = {
        "headers": {"x-goog-api-key": key, "Api-Revision": "2026-05-20"},
        "json": {
            "model": MODEL,
            "input": prompt,
            "store": False,  # Google keeps requests by default; these are private notes.
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
        },
        "timeout": 60,
    }
    try:
        reply = httpx.post(URL, **request)
        for wait in (2, 6):  # 503 means Gemini is overloaded, and it often clears in seconds
            if reply.status_code != 503:
                break
            time.sleep(wait)
            reply = httpx.post(URL, **request)
        reply.raise_for_status()
        body = reply.json()
        if body["status"] != "completed":
            raise ValueError("unfinished answer")
        return "".join(
            part["text"]
            for step in body["steps"] if step["type"] == "model_output"
            for part in step["content"] if part["type"] == "text"
        )
    except httpx.TimeoutException:
        raise AIError("Gemini took too long to answer. Nothing was saved. Try again.")
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        if code == 429:
            raise AIError("The Gemini limit was reached. Wait a minute, then try again. If that fails, today's free limit may be used up.")
        if code == 503:
            raise AIError("Gemini is too busy right now. Nothing was saved. Try again in a minute.")
        if code in (401, 403):
            raise AIError("Gemini rejected the key. Check GEMINI_API_KEY.")
        raise AIError(f"Gemini returned an error ({code}). Nothing was saved.")
    except httpx.RequestError:
        raise AIError("Can't reach Gemini. Check your internet connection. Nothing was saved.")
    except (KeyError, TypeError, ValueError):
        raise AIError("Gemini's answer couldn't be read. Nothing was saved. Try again.")
