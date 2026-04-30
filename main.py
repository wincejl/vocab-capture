from __future__ import annotations

import asyncio
import re
import threading
import time
from contextlib import asynccontextmanager
from typing import Optional

import pyperclip
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import database
from translator import load_config_from_env, translate_to_zh


CLIPBOARD_POLL_INTERVAL_S = 0.6
MAX_CAPTURE_CHARS = 400


def looks_like_english(text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    if len(t) > MAX_CAPTURE_CHARS:
        return False

    # must contain at least one ASCII letter
    if not re.search(r"[A-Za-z]", t):
        return False

    # avoid capturing code blocks / paths / URLs too aggressively
    if re.search(r"https?://", t, re.I):
        return False
    if re.search(r"[\\/].*\.[A-Za-z0-9]{1,5}\b", t):
        return False
    if re.search(r"[{};<>]{2,}", t):
        return False

    return True


def split_text_and_sentence(text: str) -> tuple[str, str]:
    t = " ".join(text.strip().split())
    if not t:
        return "", ""
    if " " in t or any(ch in t for ch in ".?!,;:"):
        return t, t
    return t, ""


class ClipboardMonitor:
    def __init__(self, app: FastAPI):
        self._app = app
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="clipboard-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run(self) -> None:
        last = None
        while not self._stop.is_set():
            try:
                current = pyperclip.paste()
            except Exception:  # noqa: BLE001
                time.sleep(CLIPBOARD_POLL_INTERVAL_S)
                continue

            if isinstance(current, str):
                current = current.strip()

            if not current or current == last:
                time.sleep(CLIPBOARD_POLL_INTERVAL_S)
                continue

            last = current

            if not looks_like_english(current):
                time.sleep(CLIPBOARD_POLL_INTERVAL_S)
                continue

            text, sentence = split_text_and_sentence(current)
            if not text:
                time.sleep(CLIPBOARD_POLL_INTERVAL_S)
                continue

            # Schedule async work in the app loop.
            loop = getattr(self._app.state, "loop", None)
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(self._handle_capture(text, sentence), loop)

            time.sleep(CLIPBOARD_POLL_INTERVAL_S)

    async def _handle_capture(self, text: str, sentence: str) -> None:
        cfg = self._app.state.translator_cfg
        if not cfg:
            # If not configured, don't store partial entries; user can configure env vars and restart.
            return

        try:
            translation = await translate_to_zh(text, config=cfg)
        except Exception:  # noqa: BLE001
            return

        conn = self._app.state.db
        database.add_entry(conn, text=text, translation=translation, sentence=sentence, status="unknown")


templates = Jinja2Templates(directory="templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = database.connect()
    database.init_db(app.state.db)

    app.state.translator_cfg = load_config_from_env()
    app.state.loop = asyncio.get_running_loop()

    app.state.monitor = ClipboardMonitor(app)
    app.state.monitor.start()

    try:
        yield
    finally:
        app.state.monitor.stop()
        try:
            app.state.db.close()
        except Exception:  # noqa: BLE001
            pass


app = FastAPI(title="Vocab Capture & Review", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request, status: Optional[str] = None):
    error = None
    if status and status not in database.ALLOWED_STATUSES:
        error = f"Unknown status filter: {status}"
        status = None

    entries = database.list_entries(request.app.state.db, status=status, limit=500)

    if request.app.state.translator_cfg is None:
        error = (
            error + "\n" if error else ""
        ) + "LLM translator not configured. Set OPENAI_API_KEY and restart to enable capture."

    return templates.TemplateResponse(
        request,
        "index.html",
        {"entries": entries, "active_status": status, "error": error},
    )


@app.post("/status")
async def set_status(
    request: Request,
    id: int = Form(...),
    status: str = Form(...),
    return_status: str = Form(""),
):
    try:
        database.update_status(request.app.state.db, id, status)
    except Exception:  # noqa: BLE001
        pass

    qs = f"?status={return_status}" if return_status else ""
    return RedirectResponse(url="/" + qs, status_code=303)


@app.get("/health")
async def health():
    return {"ok": True}
