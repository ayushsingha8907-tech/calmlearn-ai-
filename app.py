import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import requests

app = FastAPI(title="CalmLearn Study Pal")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image").strip()
CALM_PIN = os.getenv("CALM_PIN", "").strip()


class AskRequest(BaseModel):
    prompt: str
    language: str = "hi"
    mode: str = "Explain"
    pin: str | None = None


class ImageGenerationRequest(BaseModel):
    prompt: str
    language: str = "hi"


def _clean_model_name(name: str) -> str:
    return name.removeprefix("models/").strip()


@app.get("/", response_class=HTMLResponse)
def home_page():
    return """
<!DOCTYPE html>
<html lang="hi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>CalmLearn Study Pal</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0b1220; color: #f8fafc; margin: 0; padding: 20px; }
    .wrap { max-width: 780px; margin: 0 auto; background: #131c31; padding: 22px; border-radius: 14px; border: 1px solid #26344f; }
    .row { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
    select, input, textarea { width: 100%; box-sizing: border-box; padding: 11px 12px; border-radius: 8px; border: 1px solid #334155; background: #0b1220; color: #f8fafc; font-size: 15px; }
    select { width: auto; min-width: 160px; }
    textarea { min-height: 110px; resize: vertical; }
    .actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
    button { padding: 11px 16px; border: 0; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 14px; }
    .primary { background: #2563eb; color: #fff; }
    .secondary { background: #0f766e; color: #fff; }
    .link-btn { display: inline-block; padding: 11px 14px; border-radius: 8px; background: #1e293b; color: #93c5fd; text-decoration: none; font-size: 14px; }
    .box { margin-top: 16px; padding: 14px; border-radius: 10px; background: #0b1220; border: 1px solid #26344f; white-space: pre-wrap; line-height: 1.55; }
    #preview { display: none; max-width: 100%; margin-top: 14px; border-radius: 10px; border: 1px solid #26344f; }
  </style>
</head>
<body>
  <div class="wrap">
    <h2>CalmLearn Study Pal</h2>
    <div class="row">
      <select id="language">
        <option value="hi" selected>हिंदी (Hindi)</option>
        <option value="en">English</option>
      </select>
      <select id="mode">
        <option value="Explain" selected>Explain</option>
        <option value="Summary">Summary</option>
        <option value="Quiz">Quiz</option>
      </select>
    </div>
    <textarea id="prompt" placeholder="जैसे: Third law of Newton या Earth ka ek diagram banao"></textarea>
    <div class="actions">
      <button id="askBtn" class="primary" type="button">Ask Study Pal</button>
      <button id="imgBtn" class="secondary" type="button">Generate Diagram</button>
      <a class="link-btn" href="/image-studio">Open Image Studio</a>
    </div>
    <div id="output" class="box">जवाब यहाँ दिखेगा...</div>
    <img id="preview" alt="Generated study diagram" />
  </div>
  <script>
    const promptEl = document.getElementById("prompt");
    const langEl = document.getElementById("language");
    const modeEl = document.getElementById("mode");
    const outputEl = document.getElementById("output");
    const previewEl = document.getElementById("preview");

    document.getElementById("askBtn").addEventListener("click", async () => {
      const prompt = promptEl.value.trim();
      if (!prompt) { outputEl.textContent = "पहले कोई सवाल लिखें।"; return; }
      outputEl.textContent = "सोच रहा हूँ...";
      try {
        const res = await fetch("/api/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt, language: langEl.value, mode: modeEl.value })
        });
        const data = await res.json();
        outputEl.textContent = res.ok ? data.answer : `Error: ${data.detail || res.status}`;
      } catch (e) {
        outputEl.textContent = "Network error: " + e.message;
      }
    });

    document.getElementById("imgBtn").addEventListener("click", async () => {
      const prompt = promptEl.value.trim();
      if (!prompt) { outputEl.textContent = "डायग्राम के लिए पहले टॉपिक लिखें।"; return; }
      outputEl.textContent = "डायग्राम बन रहा है...";
      previewEl.style.display = "none";
      try {
        const res = await fetch("/api/generate-image", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt, language: langEl.value })
        });
        const data = await res.json();
        if (!res.ok) { outputEl.textContent = `Error: ${data.detail || res.status}`; return; }
        previewEl.src = `data:${data.mimeType};base64,${data.imageBase64}`;
        previewEl.style.display = "block";
        outputEl.textContent = "डायग्राम तैयार है।";
      } catch (e) {
        outputEl.textContent = "Network error: " + e.message;
      }
    });
  </script>
</body>
</html>
"""


@app.post("/api/ask")
def ask_study_pal(req: AskRequest):
    if CALM_PIN and req.pin != CALM_PIN:
        raise HTTPException(status_code=401, detail="Invalid PIN")
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY missing on server")

    clean_prompt = req.prompt.strip()
    if not clean_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    model_name = _clean_model_name(GEMINI_MODEL)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    headers = {
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json",
    }
    instruction = (
        "Respond in clear, simple Hindi."
        if req.language == "hi"
        else "Respond in clear, simple English."
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": f"{instruction} Mode: {req.mode}.\nTopic: {clean_prompt}"}
                ]
            }
        ]
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
    except requests.RequestException as exc:
        raise HTTPException(status_code=504, detail=f"Text request failed: {exc}")

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    data = resp.json()
    try:
        answer = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="No text returned by model")

    return {"answer": answer, "model": model_name}


@app.post("/api/generate-image")
def generate_image(req: ImageGenerationRequest):
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY missing on server")

    clean_prompt = req.prompt.strip()
    if not clean_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    model_name = _clean_model_name(
        os.getenv("GEMINI_IMAGE_MODEL", GEMINI_IMAGE_MODEL)
    )
    styled_prompt = (
        f"Clean educational diagram or illustration for students explaining: {clean_prompt}. "
        "Clear labels, high contrast, minimal clutter, textbook style."
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    headers = {
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "contents": [
            {"parts": [{"text": styled_prompt}]}
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"]
        },
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=90)
    except requests.RequestException as exc:
        raise HTTPException(status_code=504, detail=f"Image request failed: {exc}")

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    data = resp.json()
    parts = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [])
    )
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            return {
                "mimeType": inline.get("mimeType") or inline.get("mime_type") or "image/png",
                "imageBase64": inline["data"],
            }

    raise HTTPException(status_code=502, detail="No image returned by model")


@app.get("/image-studio", response_class=HTMLResponse)
def image_studio_page():
    return """
<!DOCTYPE html>
<html lang="hi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>CalmLearn Image Studio</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; padding: 20px; }
    .box { max-width: 720px; margin: 0 auto; background: #1e293b; padding: 20px; border-radius: 12px; }
    textarea { width: 100%; min-height: 90px; padding: 12px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: #fff; box-sizing: border-box; }
    button { margin-top: 12px; padding: 10px 18px; border: 0; border-radius: 8px; background: #2563eb; color: #fff; font-weight: 600; cursor: pointer; }
    #status { margin-top: 12px; color: #cbd5e1; }
    #preview { display: none; width: 100%; margin-top: 14px; border-radius: 10px; }
    a { color: #93c5fd; display: inline-block; margin-top: 14px; }
  </style>
</head>
<body>
  <div class="box">
    <h2>CalmLearn Study Pal — Image Studio</h2>
    <textarea id="prompt" placeholder="जैसे: Newton's third law diagram या Earth ka ek diagram banao"></textarea>
    <button id="generateBtn" type="button">Generate Image</button>
    <div id="status"></div>
    <img id="preview" alt="Generated study image" />
    <a href="/">← Back to Study Pal</a>
  </div>
  <script>
    const btn = document.getElementById("generateBtn");
    const promptEl = document.getElementById("prompt");
    const statusEl = document.getElementById("status");
    const imgEl = document.getElementById("preview");

    btn.addEventListener("click", async () => {
      const prompt = promptEl.value.trim();
      if (!prompt) { statusEl.textContent = "पहले कोई टॉपिक या प्रॉम्प्ट लिखें।"; return; }
      statusEl.textContent = "इमेज बन रही है...";
      imgEl.style.display = "none";
      try {
        const res = await fetch("/api/generate-image", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt, language: "hi" })
        });
        const data = await res.json();
        if (!res.ok) { statusEl.textContent = "Error: " + (data.detail || res.status); return; }
        imgEl.src = `data:${data.mimeType};base64,${data.imageBase64}`;
        imgEl.style.display = "block";
        statusEl.textContent = "तैयार है।";
      } catch (err) {
        statusEl.textContent = "Network error: " + err.message;
      }
    });
  </script>
</body>
</html>
"""
@app.get("/health")
def health():
    return {"status": "ok"}
  
