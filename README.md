## Vocab Capture & Review (local, Windows-friendly)

A tiny local tool that:

- Monitors your clipboard
- When you copy an English word/sentence, translates it to Chinese using an LLM API
- Saves it into a local SQLite DB (`vocab.db`)
- Serves a local web page to review and update learning status

### Requirements

- Python 3.10+ (recommended: 3.11+)

### Setup

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Configure LLM translation

This app uses an **OpenAI-compatible** Chat Completions endpoint.

Set at minimum:

- `OPENAI_API_KEY`: your API key

Optional:

- `OPENAI_BASE_URL`: default `https://api.openai.com/v1`
- `OPENAI_MODEL`: default `gpt-4.1-mini`

PowerShell example:

```powershell
$env:OPENAI_API_KEY="YOUR_KEY"
# Optional:
$env:OPENAI_BASE_URL="https://api.openai.com/v1"
$env:OPENAI_MODEL="gpt-4.1-mini"
```

### Run

```bash
uvicorn main:app --reload
```

Open:

- `http://127.0.0.1:8000`

### How capture works

- The server starts a background clipboard poller.
- Copy an English word/sentence (not too long, no URLs).
- It will translate and insert a new row (deduplicated).
- Refresh the page to see new entries.

### Files

- `main.py`: FastAPI app + clipboard monitor
- `database.py`: SQLite storage
- `translator.py`: LLM translation (OpenAI-compatible)
- `templates/index.html`: UI
- `static/style.css`: styling

