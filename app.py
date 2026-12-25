import os
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="CalmLearn AI — Study Pal")

PIN_CODE = "1234"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()


class AskRequest(BaseModel):
    question: str
    lang: str = "hi"
    pin: str = ""


@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!doctype html>
    <html lang="hi">
    <head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1" />
      <title>CalmLearn AI — Study Pal</title>
      <style>
        body { font-family: system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 16px; background: #0f172a; color: #e2e8f0; }
        .card { background: #1e293b; padding: 24px; border-radius: 16px; }
        input, select, textarea, button { width: 100%; margin-top: 10px; padding: 12px; border-radius: 10px; border: 1px solid #334155; background: #0f172a; color: #fff; font-size: 15px; }
        button { background: #2563eb; border: none; font-weight: 600; cursor: pointer; }
        .out { margin-top: 16px; padding: 14px; border-radius: 10px; background: #0b1220; white-space: pre-wrap; }
      </style>
    </head>
    <body>
      <div class="card">
        <h2>CalmLearn AI — Bilingual Study Pal</h2>
        <label>PIN Lock</label>
        <input id="pin" type="password" placeholder="Default PIN: 1234" value="1234" />
        <label>Language</label>
        <select id="lang">
          <option value="hi">Hindi (हिन्दी)</option>
          <option value="en">English</option>
        </select>
        <label>Your Question</label>
        <textarea id="q" rows="3" placeholder="यहाँ अपना सवाल लिखें..."></textarea>
        <button onclick="ask()">Ask Study Pal</button>
        <div id="out" class="out">तैयार है। अपना सवाल पूछें।</div>
      </div>
      <script>
        async function ask() {
          const out = document.getElementById("out");
          out.textContent = "सोच रहा हूँ...";
          const res = await fetch("/api/ask", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              pin: document.getElementById("pin").value,
              lang: document.getElementById("lang").value,
              question: document.getElementById("q").value
            })
          });
          const data = await res.json();
          out.textContent = data.answer || data.detail || "No response";
        }
      </script>
    </body>
    </html>
    """


@app.post("/api/ask")
def ask_question(payload: AskRequest):
    if payload.pin != PIN_CODE:
        return {"answer": "गलत PIN। कृपया सही PIN (1234) डालें।"}
    q = payload.question.strip()
    if not q:
        return {"answer": "कृपया कोई सवाल लिखें।"}

    if not GEMINI_API_KEY:
        if payload.lang == "en":
            return {"answer": f"Study Pal note: You asked '{q}'. Add GEMINI_API_KEY in Render Environment to get real AI answers."}
        return {"answer": f"Study Pal नोट: आपने पूछा '{q}'। असली AI जवाब के लिए Render Environment में GEMINI_API_KEY डालें।"}

    prompt = (
        f"Reply in Hindi (simple student-friendly). Question: {q}"
        if payload.lang == "hi"
        else f"Reply in English (simple student-friendly). Question: {q}"
    )

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    )
    resp = requests.post(
        url,
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=30,
    )
    if resp.status_code != 200:
        return {"answer": f"AI API error ({resp.status_code}): {resp.text[:200]}"}

    data = resp.json()
    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
    )
    return {"answer": text or "कोई जवाब नहीं मिला।"}
import os
from typing import Literal, Optional
import requests
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="Study Pal — CalmLearn AI")

APP_PIN = os.getenv("APP_PIN", "1234")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()


class AskRequest(BaseModel):
    prompt: str
    lang: Literal["hi", "en"] = "hi"
    mode: Literal["explain", "summary", "quiz"] = "explain"


def _svg_fallback(title: str, subtitle: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="140" viewBox="0 0 640 140">'
        '<rect width="640" height="140" rx="18" fill="#171a21" stroke="#2c3240"/>'
        '<circle cx="56" cy="70" r="24" fill="#2a3654"/>'
        '<path d="M48 70h16M56 62v16" stroke="#8ab4f8" stroke-width="3" stroke-linecap="round"/>'
        f'<text x="98" y="62" fill="#e8eaed" font-family="system-ui,sans-serif" font-size="18" font-weight="600">{title}</text>'
        f'<text x="98" y="92" fill="#9aa0a6" font-family="system-ui,sans-serif" font-size="14">{subtitle}</text>'
        "</svg>"
    )


def call_gemini(prompt: str, lang: str, mode: str) -> tuple[str, Optional[str]]:
    if not GEMINI_API_KEY:
        msg = (
            "Render में `GEMINI_API_KEY` सेट नहीं है। Environment Variables में key जोड़कर री-डिप्लॉय करें।"
            if lang == "hi"
            else "`GEMINI_API_KEY` is not set in Render Environment Variables."
        )
        return msg, _svg_fallback("API Key Missing", "Add GEMINI_API_KEY on Render")

    mode_instruction = {
        "explain": "Explain clearly with short headings and bullet points.",
        "summary": "Give a crisp 4-5 bullet summary and one key takeaway.",
        "quiz": "Create 3 short practice questions first, then a compact answer key at the bottom.",
    }[mode]

    target_lang = "Hindi (Devanagari, natural and easy for students)" if lang == "hi" else "English"
    system_prompt = (
        f"You are Study Pal (CalmLearn AI), a calm bilingual tutor. "
        f"Reply in {target_lang}. {mode_instruction} Keep formatting clean and readable."
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 1200},
    }

    try:
        resp = requests.post(url, json=payload, timeout=35)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            text = "कोई उत्तर नहीं मिला।" if lang == "hi" else "No response returned."
        return text, None
    except Exception as exc:
        err = f"Gemini API error: {exc}"
        fallback = _svg_fallback(
            "कनेक्शन में दिक्कत" if lang == "hi" else "Connection issue",
            "थोड़ी देर बाद दोबारा कोशिश करें।" if lang == "hi" else "Please try again shortly.",
        )
        return err, fallback


@app.get("/health")
def health():
    return {"status": "ok", "gemini_configured": bool(GEMINI_API_KEY), "model": GEMINI_MODEL}


@app.post("/api/ask")
def api_ask(req: AskRequest, x_app_pin: Optional[str] = Header(default=None)):
    if x_app_pin != APP_PIN:
        raise HTTPException(status_code=401, detail="Invalid PIN")
    reply, svg = call_gemini(req.prompt.strip(), req.lang, req.mode)
    return {"reply": reply, "svg": svg}


HTML_PAGE = """<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>Study Pal — CalmLearn AI</title>
  <style>
    :root {
      --bg: #0e1116;
      --panel: #161b22;
      --panel-2: #1f2630;
      --border: #2c3543;
      --text: #eef2f6;
      --muted: #9aa6b2;
      --accent: #7aa2f7;
      --accent-soft: rgba(122, 162, 247, 0.16);
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      height: 100%;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans Devanagari", sans-serif;
    }
    .app {
      min-height: 100dvh;
      display: flex;
      flex-direction: column;
      max-width: 920px;
      margin: 0 auto;
    }
    header {
      position: sticky;
      top: 0;
      z-index: 10;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 18px;
      background: rgba(14, 17, 22, 0.88);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.05rem; }
    .dot {
      width: 11px; height: 11px; border-radius: 50%;
      background: linear-gradient(135deg, #7aa2f7, #9ece6a);
      box-shadow: 0 0 14px rgba(122, 162, 247, 0.7);
    }
    .controls { display: flex; align-items: center; gap: 8px; }
    select, button {
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 7px 12px;
      font-size: 0.86rem;
      cursor: pointer;
    }
    button.primary {
      background: var(--accent);
      color: #0b101b;
      border: none;
      font-weight: 600;
    }
    main {
      flex: 1;
      padding: 24px 18px 140px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .hero {
      padding: 26px 22px;
      border-radius: 22px;
      background: radial-gradient(circle at top left, rgba(122,162,247,0.14), transparent 55%), var(--panel);
      border: 1px solid var(--border);
    }
    .hero h1 { margin: 0 0 8px; font-size: clamp(1.5rem, 3.2vw, 2.2rem); letter-spacing: -0.02em; }
    .hero p { margin: 0 0 16px; color: var(--muted); line-height: 1.6; font-size: 0.98rem; }
    .chips { display: flex; flex-wrap: wrap; gap: 8px; }
    .chip {
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 8px 13px;
      border-radius: 999px;
      font-size: 0.86rem;
    }
    .chip:hover { border-color: var(--accent); }
    .msg {
      padding: 16px 18px;
      border-radius: 18px;
      line-height: 1.65;
      white-space: pre-wrap;
      font-size: 0.98rem;
      border: 1px solid var(--border);
    }
    .msg.user {
      align-self: flex-end;
      max-width: 82%;
      background: var(--accent-soft);
      border-color: rgba(122, 162, 247, 0.35);
    }
    .msg.ai {
      align-self: stretch;
      background: var(--panel);
    }
    .msg .svg-box { margin-top: 12px; overflow-x: auto; }
    .composer-wrap {
      position: fixed;
      left: 0; right: 0; bottom: 0;
      padding: 12px 18px calc(14px + env(safe-area-inset-bottom));
      background: linear-gradient(to top, var(--bg) 72%, transparent);
    }
    .composer {
      max-width: 920px;
      margin: 0 auto;
      display: flex;
      align-items: flex-end;
      gap: 10px;
      padding: 10px 12px 10px 16px;
      border-radius: 24px;
      background: var(--panel);
      border: 1px solid var(--border);
      box-shadow: 0 12px 32px rgba(0,0,0,0.45);
    }
    textarea {
      flex: 1;
      resize: none;
      border: none;
      outline: none;
      background: transparent;
      color: var(--text);
      font-family: inherit;
      font-size: 1rem;
      line-height: 1.5;
      max-height: 180px;
      min-height: 28px;
    }
    .send-btn {
      border-radius: 999px;
      padding: 10px 16px;
      font-weight: 600;
    }
    .lock-backdrop {
      position: fixed; inset: 0; z-index: 50;
      display: flex; align-items: center; justify-content: center;
      padding: 20px;
      background: rgba(10, 13, 18, 0.92);
      backdrop-filter: blur(8px);
    }
    .lock-card {
      width: 100%; max-width: 360px;
      padding: 24px; border-radius: 20px;
      background: var(--panel); border: 
import os
from typing import Literal, Optional
import requests
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="Study Pal — CalmLearn AI")

APP_PIN = os.getenv("APP_PIN", "1234")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()


class AskRequest(BaseModel):
    prompt: str
    lang: Literal["hi", "en"] = "hi"
    mode: Literal["explain", "summary", "quiz"] = "explain"


def _svg_fallback(title: str, subtitle: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="140" viewBox="0 0 640 140">'
        '<rect width="640" height="140" rx="18" fill="#171a21" stroke="#2c3240"/>'
        '<circle cx="56" cy="70" r="24" fill="#2a3654"/>'
        '<path d="M48 70h16M56 62v16" stroke="#8ab4f8" stroke-width="3" stroke-linecap="round"/>'
        f'<text x="98" y="62" fill="#e8eaed" font-family="system-ui,sans-serif" font-size="18" font-weight="600">{title}</text>'
        f'<text x="98" y="92" fill="#9aa0a6" font-family="system-ui,sans-serif" font-size="14">{subtitle}</text>'
        "</svg>"
    )


def call_gemini(prompt: str, lang: str, mode: str) -> tuple[str, Optional[str]]:
    if not GEMINI_API_KEY:
        msg = (
            "Render में `GEMINI_API_KEY` सेट नहीं है। Environment Variables में key जोड़कर री-डिप्लॉय करें।"
            if lang == "hi"
            else "`GEMINI_API_KEY` is not set in Render Environment Variables."
        )
        return msg, _svg_fallback("API Key Missing", "Add GEMINI_API_KEY on Render")

    mode_instruction = {
        "explain": "Explain clearly with short headings and bullet points.",
        "summary": "Give a crisp 4-5 bullet summary and one key takeaway.",
        "quiz": "Create 3 short practice questions first, then a compact answer key at the bottom.",
    }[mode]

    target_lang = "Hindi (Devanagari, natural and easy for students)" if lang == "hi" else "English"
    system_prompt = (
        f"You are Study Pal (CalmLearn AI), a calm bilingual tutor. "
        f"Reply in {target_lang}. {mode_instruction} Keep formatting clean and readable."
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 1200},
    }

    try:
        resp = requests.post(url, json=payload, timeout=35)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            text = "कोई उत्तर नहीं मिला।" if lang == "hi" else "No response returned."
        return text, None
    except Exception as exc:
        err = f"Gemini API error: {exc}"
        fallback = _svg_fallback(
            "कनेक्शन में दिक्कत" if lang == "hi" else "Connection issue",
            "थोड़ी देर बाद दोबारा कोशिश करें।" if lang == "hi" else "Please try again shortly.",
        )
        return err, fallback


@app.get("/health")
def health():
    return {"status": "ok", "gemini_configured": bool(GEMINI_API_KEY), "model": GEMINI_MODEL}


@app.post("/api/ask")
def api_ask(req: AskRequest, x_app_pin: Optional[str] = Header(default=None)):
    if x_app_pin != APP_PIN:
        raise HTTPException(status_code=401, detail="ग़लत PIN है।")
    reply, svg = call_gemini(req.prompt.strip(), req.lang, req.mode)
    return {"reply": reply, "svg": svg}


HTML_PAGE = """<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>Study Pal — CalmLearn AI</title>
  <style>
    :root {
      --bg: #0e1116;
      --panel: #161b22;
      --panel-2: #1f2630;
      --border: #2c3543;
      --text: #eef2f6;
      --muted: #9aa6b2;
      --accent: #7aa2f7;
      --accent-soft: rgba(122, 162, 247, 0.16);
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      height: 100%;
      background: var(--bg);
      color: var(--tex--) 
      import os
from typing import Literal, Optional
import requests
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="Study Pal — CalmLearn AI")

APP_PIN = os.getenv("APP_PIN", "1234")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()


class AskRequest(BaseModel):
    prompt: str
    lang: Literal["hi", "en"] = "hi"
    mode: Literal["explain", "summary", "quiz"] = "explain"


def _svg_fallback(title: str, subtitle: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="140" viewBox="0 0 640 140">'
        '<rect width="640" height="140" rx="18" fill="#171a21" stroke="#2c3240"/>'
        '<circle cx="56" cy="70" r="24" fill="#2a3654"/>'
        '<path d="M48 70h16M56 62v16" stroke="#8ab4f8" stroke-width="3" stroke-linecap="round"/>'
        f'<text x="98" y="62" fill="#e8eaed" font-family="system-ui,sans-serif" font-size="18" font-weight="600">{title}</text>'
        f'<text x="98" y="92" fill="#9aa0a6" font-family="system-ui,sans-serif" font-size="14">{subtitle}</text>'
        "</svg>"
    )


def call_gemini(prompt: str, lang: str, mode: str) -> tuple[str, Optional[str]]:
    if not GEMINI_API_KEY:
        msg = (
            "Render में `GEMINI_API_KEY` सेट नहीं है। Environment Variables में key जोड़कर री-डिप्लॉय करें।"
            if lang == "hi"
            else "`GEMINI_API_KEY` is not set in Render Environment Variables."
        )
        return msg, _svg_fallback("API Key Missing", "Add GEMINI_API_KEY on Render")

    mode_instruction = {
        "explain": "Explain clearly with short headings and bullet points.",
        "summary": "Give a crisp 4-5 bullet summary and one key takeaway.",
        "quiz": "Create 3 short practice questions first, then a compact answer key at the bottom.",
    }[mode]

    target_lang = "Hindi (Devanagari, natural and easy for students)" if lang == "hi" else "English"
    system_prompt = (
        f"You are Study Pal (CalmLearn AI), a calm bilingual tutor. "
        f"Reply in {target_lang}. {mode_instruction} Keep formatting clean and readable."
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 1200},
    }

    try:
        resp = requests.post(url, json=payload, timeout=35)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            text = "कोई उत्तर नहीं मिला।" if lang == "hi" else "No response returned."
        return text, None
    except Exception as exc:
        err = f"Gemini API error: {exc}"
        fallback = _svg_fallback(
            "कनेक्शन में दिक्कत" if lang == "hi" else "Connection issue",
            "थोड़ी देर बाद दोबारा कोशिश करें।" if lang == "hi" else "Please try again shortly.",
        )
        return err, fallback


@app.get("/health")
def health():
    return {"status": "ok", "gemini_configured": bool(GEMINI_API_KEY), "model": GEMINI_MODEL}


@app.post("/api/ask")
def api_ask(req: AskRequest, x_app_pin: Optional[str] = Header(default=None)):
    if x_app_pin != APP_PIN:
        raise HTTPException(status_code=401, detail="ग़लत PIN है।")
    reply, svg = call_gemini(req.prompt.strip(), req.lang, req.mode)
    return {"reply": reply, "svg": svg}


HTML_PAGE = """<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>Study Pal — CalmLearn AI</title>
  <style>
    :root {
      --bg: #0e1116;
      --panel: #161b22;
      --panel-2: #1f2630;
      --border: #2c3543;
      --text: #eef2f6;
      --muted: #9aa6b2;
      --accent: #7aa2f7;
      --accent-soft: rgba(122, 162, 247, 0.16);
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      height: 100%;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans Devanagari", sans-serif;
    }
    .app {
      min-height: 100dvh;
      display: flex;
      flex-direction: column;
      max-width: 920px;
      margin: 0 auto;
    }
    header {
      position: sticky;
      top: 0;
      z-index: 10;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 18px;
      background: rgba(14, 17, 22, 0.88);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.05rem; }
    .dot {
      width: 11px; height: 11px; border-radius: 50%;
      background: linear-gradient(135deg, #7aa2f7, #9ece6a);
      box-shadow: 0 0 14px rgba(122, 162, 247, 0.7);
    }
    .controls { display: flex; align-items: center; gap: 8px; }
    select, button {
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 7px 12px;
      font-size: 0.86rem;
      cursor: pointer;
    }
    button.primary {
      background: var(--accent);
      color: #0b101b;
      border: none;
      font-weight: 600;
    }
    main {
      flex: 1;
      padding: 24px 18px 140px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .hero {
      padding: 26px 22px;
      border-radius: 22px;
      background: radial-gradient(circle at top left, rgba(122,162,247,0.14), transparent 55%), var(--panel);
      border: 1px solid var(--border);
    }
    .hero h1 { margin: 0 0 8px; font-size: clamp(1.5rem, 3.2vw, 2.2rem); letter-spacing: -0.02em; }
    .hero p { margin: 0 0 16px; color: var(--muted); line-height: 1.6; font-size: 0.98rem; }
    .chips { display: flex; flex-wrap: wrap; gap: 8px; }
    .chip {
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 8px 13px;
      border-radius: 999px;
      font-size: 0.86rem;
    }
    .chip:hover { border-color: var(--accent); }
    .msg {
      padding: 16px 18px;
      border-radius: 18px;
      line-height: 1.65;
      white-space: pre-wrap;
      font-size: 0.98rem;
      border: 1px solid var(--border);
    }
    .msg.user {
      align-self: flex-end;
      max-width: 82%;
      background: var(--accent-soft);
      border-color: rgba(122, 162, 247, 0.35);
    }
    .msg.ai {
      align-self: stretch;
      background: var(--panel);
    }
    .msg .svg-box { margin-top: 12px; overflow-x: auto; }
    .composer-wrap {
      position: fixed;
      left: 0; right: 0; bottom: 0;
      padding: 12px 18px calc(14px + env(safe-area-inset-bottom));
      background: linear-gradient(to top, var(--bg) 72%, transparent);
    }
    .composer {
      max-width: 920px;
      margin: 0 auto;
      display: flex;
      align-items: flex-end;
      gap: 10px;
      padding: 10px 12px 10px 16px;
      border-radius: 24px;
      background: var(--panel);
      border: 1px solid var(--border);
      box-shadow: 0 12px 32px rgba(0,0,0,0.45);
    }
    textarea {
      flex: 1;
      resize: none;
      border: none;
      outline: none;
      background: transparent;
      color: var(--text);
      font-family: inherit;
      font-size: 1rem;
      line-height: 1.5;
      max-height: 180px;
      min-height: 28px;
    }
    .send-btn {
      border-radius: 999px;
      padding: 10px 16px;
      font-weight: 600;
    }
    .lock-backdrop {
      position: fixed; inset: 0; z-index: 50;
      display: flex; align-items: center; justify-content: center;
      padding: 20px;
      background: rgba(10, 13, 18, 0.92);
      backdrop-filter: blur(8px);
    }
    .lock-card {
      width: 100%; max-width: 360px;
      padding: 24px; border-radius: 20px;
      background: var(--panel); border: 1px solid var(--border);
      display: flex; flex-direction: column; gap: 12px;
    }
    .lock-card input {
      padding: 12px 14px; border-radius: 12px;
      border: 1px solid var(--border); background: var(--bg);
      color: var(--text); font-size: 1.1rem; text-align: center; letter-spacing: 0.25em;
    }
    .hidden { display: none !important; }
  </style>
</head>
<body>
  <div id="lockScreen" class="lock-backdrop">
    <div class="lock-card">
      <h2 style="margin:0;font-size:1.25rem;">Study Pal PIN</h2>
      <p style="margin:0;color:var(--muted);font-size:0.9rem;">जारी रखने के लिए अपना PIN डालें।</p>
      <input id="pinInput" type="password" inputmode="numeric" maxlength="8" placeholder="••••" />
      <button class="primary" onclick="unlock()">Unlock</button>
      <div id="pinErr" style="color:#f7768e;font-size:0.85rem;"></div>
    </div>
  </div>

  <div class="app">
    <header>
      <div class="brand"><span class="dot"></span><span>Study Pal</span></div>
      <div class="controls">
        <select id="modeSelect" aria-label="Mode">
          <option value="explain">समझाएँ</option>
          <option value="summary">सारांश</option>
          <option value="quiz">क्विज़</option>
        </select>
        <select id="langSelect" aria-label="Language">
          <option value="hi">हिंदी</option>
          <option value="en">English</option>
        </select>
        <button onclick="clearChat()">नया चैट</button>
      </div>
    </header>

    <main id="chat">
      <section class="hero" id="hero">
        <h1>आज क्या सीखना है?</h1>
        <p>कोई भी कॉन्सेप्ट, चैप्टर या सवाल पूछें — साफ़ भाषा में जवाब, सारांश या प्रैक्टिस क्विज़ मिलेगा।</p>
        <div class="chips">
          <button class="chip" onclick="usePrompt('ब्लैक होल को आसान भाषा में समझाओ।')">ब्लैक होल क्या है?</button>
          <button class="chip" onclick="usePrompt('Give 5 key points on photosynthesis.')">Photosynthesis</button>
          <button class="chip" onclick="usePrompt('क्लास 8 गणित के लीनियर इक्वेशन पर 3 सवाल बनाओ।')">Math Quiz</button>
        </div>
      </section>
    </main>

    <div class="composer-wrap">
      <form class="composer" onsubmit="sendMsg(event)">
        <textarea id="promptInput" rows="1" placeholder="अपना सवाल यहाँ लिखें..." onkeydown="handleKey(event)"></textarea>
        <button id="sendBtn" class="primary send-btn" type="submit">भेजें</button>
      </form>
    </div>
  </div>

  <script>
    const PIN_KEY = "studypal_pin";
    const chatEl = document.getElementById("chat");
    const promptEl = document.getElementById("promptInput");

    function getPin() { return sessionStorage.getItem(PIN_KEY) || ""; }

    function unlock() {
      const val = document.getElementById("pinInput").value.trim();
      if (!val) return;
      document.getElementById("pinErr").textContent = "";
      sessionStorage.setItem(PIN_KEY, val);
      document.getElementById("lockScreen").classList.add("hidden");
    }

    function clearChat() {
      [...chatEl.querySelectorAll(".msg")].forEach(el => el.remove());
      document.getElementById("hero").classList.remove("hidden");
    }

    function usePrompt(text) {
      promptEl.value = text;
      autoGrow();
      promptEl.focus();
    }

    function autoGrow() {
      promptEl.style.height = "auto";
      promptEl.style.height = Math.min(promptEl.scrollHeight, 180) + "px";
    }

    function handleKey(e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMsg(e);
      }
    }

    function appendMsg(role, text, svg) {
      document.getElementById("hero").classList.add("hidden");
      const div = document.createElement("div");
      div.className = "msg " + role;
      div.textContent = text;
      if (svg) {
        const box = document.createElement("div");
        box.className = "svg-box";
        box.innerHTML = svg;
        div.appendChild(box);
      }
      chatEl.appendChild(div);
      window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
      return div;
    }

    async function sendMsg(e) {
      e.preventDefault();
      const text = promptEl.value.trim();
      if (!text) return;

      const pin = getPin();
      if (!pin) {
        document.getElementById("lockScreen").classList.remove("hidden");
        return;
      }

      appendMsg("user", text);
      promptEl.value = "";
      autoGrow();

      const btn = document.getElementById("sendBtn");
      btn.disabled = true;
      const thinking = appendMsg("ai", "सोच रहा हूँ...");

      try {
        const lang = document.getElementById("langSelect").value;
        const res = await fetch("/api/ask", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-App-Pin": pin,
          },
          body: JSON.stringify({
            prompt: text,
            lang,
            mode: document.getElementById("modeSelect").value,
          }),
        });
        if (res.status === 401) {
          sessionStorage.removeItem(PIN_KEY);
          thinking.remove();
          document.getElementById("lockScreen").classList.remove("hidden");
          document.getElementById("pinErr").textContent = lang === "hi" ? "ग़लत PIN है।" : "Invalid PIN.";
          return;
        }
        const data = await res.json();
        thinking.remove();
        appendMsg("ai", data.reply || "कोई उत्तर नहीं आया।", data.svg || null);
      } catch (err) {
        thinking.textContent = "नेटवर्क एरर: " + err.message;
      } finally {
        btn.disabled = false;
      }
    }

    promptEl.addEventListener("input", autoGrow);
    if (getPin()) {
      document.getElementById("lockScreen").classList.add("hidden");
    }
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def home():
    return HTML_PAGE
