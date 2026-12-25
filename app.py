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
    return """<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>CalmLearn Study Pal</title>
</head>
<body>
  <h2>CalmLearn Study Pal</h2>
  <p>Backend is running. Use /api/ask and /api/generate-image.</p>
</body>
</html>"""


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
                "role": "user",
                "parts": [
                    {
                        "text": f"{instruction} Mode: {req.mode}.\nTopic: {clean_prompt}"
                    }
                ],
            }
        ]
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=504, detail=f"Text request failed: {exc}"
        )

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
        "Clean educational diagram or illustration for students explaining: "
        f"{clean_prompt}. Clear labels, high contrast, minimal clutter, "
        "textbook style."
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    headers = {
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "contents": [
            {"role": "user", "parts": [{"text": styled_prompt}]}
        ],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"]
        },
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=90)
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=504, detail=f"Image request failed: {exc}"
        )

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
                "mimeType": inline.get("mimeType")
                or inline.get("mime_type")
                or "image/png",
                "imageBase64": inline["data"],
            }

    raise HTTPException(status_code=502, detail="No image returned by model")
