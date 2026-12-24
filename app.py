from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="CalmLearn AI — Study Pal")

PIN_CODE = "1234"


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
    if payload.lang == "en":
        return {"answer": f"Study Pal note: You asked '{q}'. Break it into definitions, key steps, and one practice example."}
    return {"answer": f"Study Pal नोट: आपने पूछा '{q}'। इसे परिभाषा, मुख्य बिंदु और एक उदाहरण के साथ दोहराएँ।"}
