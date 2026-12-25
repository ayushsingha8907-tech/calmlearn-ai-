import hashlib
import hmac
import os
import secrets
from typing import Literal, Optional

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
import requests

APP_TITLE = "CalmLearn Study Pal"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
APP_PIN = os.getenv("APP_PIN", "").strip()
SESSION_SECRET = os.getenv("SESSION_SECRET") or secrets.token_hex(32)
COOKIE_NAME = "calmlearn_session"

app = FastAPI(title=APP_TITLE)


def _sign_token(value: str) -> str:
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{value}.{sig}"


def _verify_token(token: Optional[str]) -> bool:
    if not token or "." not in token:
        return False
    value, sig = token.rsplit(".", 1)
    expected = hmac.new(SESSION_SECRET.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected) and value == "ok"


def is_authenticated(request: Request) -> bool:
    if not APP_PIN:
        return True
    return _verify_token(request.cookies.get(COOKIE_NAME))


def build_system_prompt(lang: Literal["hi", "en"], mode: str) -> str:
    if lang == "hi":
        base = (
            "आप एक शांत, स्पष्ट और गहरी समझ वाले Study & General Knowledge AI हैं। "
            "आपका काम केवल पढ़ाई (Physics, Chemistry, Biology, Maths, History, Civics, Geography, "
            "Economics, Literature) और सामान्य ज्ञान/विज्ञान (जैसे Black holes, Cosmology, Origins of Maths) "
            "के सवालों का सटीक, संरचित और आसान भाषा में उत्तर देना है। "
            "महत्वपूर्ण शब्दों को bold करें, उदाहरण दें, और यदि कोई अनुमान या सिद्धांत हो तो उसे स्पष्ट रूप से सिद्धांत बताएं। "
            "यदि प्रश्न पढ़ाई या सामान्य ज्ञान से बिल्कुल बाहर का हो (जैसे व्यक्तिगत/गैर-शैक्षणिक काम), "
            "तो विनम्रता से कहें कि यह ऐप केवल पढ़ाई और सामान्य जानकारी के लिए है।"
        )
    else:
        base = (
            "You are a calm, clear, and thorough Study & General Knowledge AI. "
            "Focus strictly on academics (Science, Maths, History, Civics, Geography, Literature) "
            "and general knowledge/science (such as black holes, cosmology, and history of mathematics). "
            "Use clear structure, examples, and distinguish established facts from hypotheses. "
            "If a request is outside study or general knowledge, politely state that this app is for study and general info."
        )

    mode_map = {
        "explain": "कॉन्सेप्ट को शुरुआत से आसान उदाहरणों के साथ समझाएं।" if lang == "hi" else "Explain the concept from fundamentals with clear examples.",
        "steps": "हर चरण (step-by-step) स्पष्ट और क्रमबद्ध लिखें।" if lang == "hi" else "Solve step by step with clear reasoning.",
        "quiz": "2–3 अच्छे प्रैक्टिस प्रश्न दें और अंत में संक्षिप्त उत्तर/संकेत दें।" if lang == "hi" else "Give 2-3 practice questions with brief hints/answers at the end.",
        "summary": "मुख्य बिंदु, तारीखें/सूत्र और रिवीज़न नोट्स दें।" if lang == "hi" else "Give key points, formulas/dates, and revision notes.",
    }
    return f"{base} {mode_map.get(mode, '')}".strip()


def call_gemini(prompt: str, lang: Literal["hi", "en"], mode: str) -> tuple[Optional[str], Optional[str]]:
    if not GEMINI_API_KEY:
        msg = "GEMINI_API_KEY सेट नहीं है।" if lang == "hi" else "GEMINI_API_KEY is not set."
        return None, msg

    system_prompt = build_system_prompt(lang, mode)
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    combined_prompt = f"{system_prompt}\n\nQuestion: {prompt}"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": combined_prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 3000},
    }

    try:
        resp = requests.post(url, json=payload, timeout=45)
        if not resp.ok:
            try:
                detail = resp.json().get("error", {}).get("message", resp.text)
            except Exception:
                detail = resp.text
            raise RuntimeError(f"{resp.status_code}: {detail}")
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            text = "कोई उत्तर नहीं मिला।" if lang == "hi" else "No response returned."
        return text, None
    except Exception as exc:
        return None, str(exc)


def render_login_page(error: str = "") -> str:
    err_html = f'<p class="err">{error}</p>' if error else ""
    return f"""<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{APP_TITLE} - PIN</title>
  <style>
    body {{ font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; display: grid; place-items: center; min-height: 100vh; margin: 0; }}
    .card {{ background: #1e293b; padding: 24px; border-radius: 14px; width: min(92vw, 360px); box-shadow: 0 10px 30px rgba(0,0,0,.35); }}
    input {{ width: 100%; box-sizing: border-box; padding: 12px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: #fff; margin: 12px 0; }}
    button {{ width: 100%; padding: 12px; border: 0; border-radius: 8px; background: #38bdf8; color: #0f172a; font-weight: 700; cursor: pointer; }}
    .err {{ color: #fda4af; font-size: 14px; margin: 0 0 8px; }}
  </style>
</head>
<body>
  <form class="card" method="post" action="/login">
    <h2>{APP_TITLE}</h2>
    <p>PIN दर्ज करें / Enter PIN</p>
    {err_html}
    <input type="password" name="pin" placeholder="PIN" required autofocus />
    <button type="submit">Unlock</button>
  </form>
</body>
</html>"""


def render_app_page() -> str:
    return f"""<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{APP_TITLE}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 16px; }}
    .wrap {{ max-width: 780px; margin: 0 auto; }}
    .row {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }}
    select, textarea {{ width: 100%; box-sizing: border-box; border-radius: 10px; border: 1px solid #334155; background: #1e293b; color: #f8fafc; padding: 12px; font-size: 15px; }}
    select {{ width: auto; }}
    textarea {{ min-height: 120px; resize: vertical; }}
    .button.primary {{ background: #38bdf8; color: #0f172a; border: 0; border-radius: 10px; padding: 12px 18px; font-weight: 700; cursor: pointer; }}
    .out {{ white-space: pre-wrap; background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; min-height: 120px; line-height: 1.6; }}
    .err {{ color: #fda4af; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>{APP_TITLE}</h1>
    <div class="row">
      <select id="lang">
        <option value="hi">हिंदी (Hindi)</option>
        <option value="en">English</option>
      </select>
      <select id="mode">
        <option value="explain">Explain</option>
        <option value="steps">Step-by-step</option>
        <option value="quiz">Quiz</option>
        <option value="summary">Summary</option>
      </select>
    </div>
    <textarea id="prompt" placeholder="पढ़ाई या सामान्य ज्ञान का सवाल पूछें (जैसे: ब्लैक होल क्या है?)..."></textarea>
    <div class="row" style="margin-top:10px;">
      <button id="askBtn" class="button primary" type="button">Ask Study Pal</button>
    </div>
    <div id="output" class="out">जवाब यहाँ दिखेगा / Answer will appear here.</div>
  </div>
  <script>
    const askBtn = document.getElementById("askBtn");
    const output = document.getElementById("output");
    askBtn.addEventListener("click", async () => {{
      const prompt = document.getElementById("prompt").value.trim();
      const lang = document.getElementById("lang").value;
      const mode = document.getElementById("mode").value;
      if (!prompt) return;
      askBtn.disabled = true;
      output.className = "out";
      output.textContent = "सोच रहा हूँ... / Thinking...";
      try {{
        const res = await fetch("/api/ask", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ prompt, lang, mode }})
        }});
        const data = await res.json();
        if (!res.ok || data.error) {{
          output.className = "out err";
          output.textContent = data.error || ("HTTP " + res.status);
        }} else {{
          output.textContent = data.answer || "";
        }}
      }} catch (e) {{
        output.className = "out err";
        output.textContent = String(e);
      }} finally {{
        askBtn.disabled = false;
      }}
    }});
  </script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    if not is_authenticated(request):
        return HTMLResponse(render_login_page())
    return HTMLResponse(render_app_page())


@app.post("/login")
async def login(pin: str = Form(...)):
    if APP_PIN and hmac.compare_digest(pin.strip(), APP_PIN):
        resp = RedirectResponse(url="/", status_code=303)
        resp.set_cookie(COOKIE_NAME, _sign_token("ok"), httponly=True, samesite="lax")
        return resp
    return HTMLResponse(render_login_page("गलत PIN / Invalid PIN"), status_code=401)


@app.post("/api/ask")
async def api_ask(request: Request):
    if not is_authenticated(request):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    body = await request.json()
    prompt = str(body.get("prompt") or "").strip()
    lang: Literal["hi", "en"] = "en" if body.get("lang") == "en" else "hi"
    mode = str(body.get("mode") or "explain")
    if not prompt:
        return JSONResponse({"error": "Empty prompt"}, status_code=400)

    answer, err = call_gemini(prompt, lang, mode)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    return JSONResponse({"answer": answer})
