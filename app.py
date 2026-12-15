import argparse
import json
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

VOCAB = [
    (r"\b(can't|cannot|won't|will not|don't|do not|didn't|did not|isn't|is not|aren't|are not)\b", "NOT"),
    (r"\b(hi|hello|hey|yo|sup|greetings)\b", "ACK"),
    (r"\b(bye|goodbye|see ya|later|cya)\b", "EXIT"),
    (r"\b(yes|yeah|yep|sure|ok|okay|certainly|definitely)\b", "YES"),
    (r"\b(no|nah|nope|never)\b", "NO"),
    (r"\b(thanks|thank you|thx|appreciate)\b", "ACK"),
    (r"\b(sorry|my bad|apologies|excuse me)\b", "ERR"),
    (r"\b(help|assist|support)\b", "AID"),
    (r"\b(stop|quit|end|cancel|abort|halt)\b", "HALT"),
    (r"\b(start|begin|go|run|launch|do)\b", "RUN"),
    (r"\b(wait|hold on|pause|thinking|checking)\b", "WAIT"),
    (r"\b(fix|repair|debug|solve)\b", "FIX"),
    (r"\b(find|search|look for|get)\b", "GET"),
    (r"\b(send|give|tell|show)\b", "SEND"),
    (r"\b(tired|sleepy|exhausted|drained)\b", "LOW-PWR"),
    (r"\b(hungry|thirsty)\b", "LOW-FUEL"),
    (r"\b(happy|good|great|awesome|fine)\b", "OK"),
    (r"\b(sad|upset|angry|mad|stressed|bad)\b", "ERR"),
    (r"\b(busy|occupied|working)\b", "BUSY"),
    (r"\b(ready|prepared)\b", "RDY"),
    (r"\b(broken|failed|crashed|dead)\b", "DOWN"),
    (r"\b(lost|confused|unsure)\b", "NO-DATA"),
    (r"\b(i|me|myself|my|mine)\b", "SELF"),
    (r"\b(you|yourself|your|yours)\b", "UNIT"),
    (r"\b(we|us|ourselves|our)\b", "ALL"),
    (r"\b(they|them|everyone|everybody|people|guys|folks)\b", "UNITS"),
    (r"\b(friend|buddy|bro|dude|man|guy|girl|person|human)\b", ""),
    (r"\b(want|need|have to|must|got to)\b", "REQ"),
    (r"\b(can|could|able to)\b", "CAN"),
    (r"\b(because|since|due to)\b", "CAUSE:"),
    (r"\b(but|however|although|yet)\b", "BUT:"),
    (r"\b(now|right now|immediately|asap)\b", "NOW"),
    (r"\b(today)\b", "T+0"),
    (r"\b(tomorrow)\b", "T+1"),
    (r"\b(yesterday)\b", "T-1"),
]

FILLER = r"\b(a|an|the|just|really|very|literally|basically|actually|like|um|uh|well|so|please|kindly|maybe|perhaps|sort of|kind of|am|is|are|was|were|be|been|to|for|of|in|on|at|with|that|this)\b"

def robot_translate(text: str) -> str:
    raw = text.strip()
    if not raw:
        return ""

    max_len = len(raw)
    prefix = "?" if "?" in raw else ("!" if "!" in raw else "")

    clean = raw
    for pattern, replacement in VOCAB:
        clean = re.sub(pattern, replacement, clean, flags=re.IGNORECASE)

    clean = re.sub(FILLER, " ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"[?!,]+", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip().upper()
    clean = re.sub(r"\b(SELF|UNIT|UNITS)\s+\1\b", r"\1", clean)

    result = f"{prefix}{clean}".strip() if prefix else clean

    if len(result) > max_len:
        result = re.sub(r"\b(SELF|UNIT)\b", "", result)
        result = re.sub(r"\s+", " ", result).strip()

    if len(result) > max_len:
        result = result[:max_len].rstrip()

    return result

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ROBOT TRANSLATOR // <= INPUT</title>
<style>
  body { background: #0b0e11; color: #38bdf8; font-family: 'Courier New', monospace; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
  .box { width: 90%; max-width: 580px; background: #13181f; border: 1px solid #1e293b; padding: 24px; border-radius: 6px; }
  h1 { font-size: 0.9rem; margin: 0 0 14px 0; color: #64748b; letter-spacing: 1.5px; }
  textarea { width: 100%; height: 85px; background: #0b0e11; color: #f1f5f9; border: 1px solid #334155; padding: 12px; font-family: inherit; font-size: 1rem; box-sizing: border-box; resize: none; outline: none; border-radius: 4px; }
  textarea:focus { border-color: #38bdf8; }
  .output { margin-top: 16px; padding: 14px; background: #07090c; border-left: 3px solid #38bdf8; min-height: 44px; font-size: 1.05rem; font-weight: bold; line-height: 1.4; }
  .bar { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
  .ratio { font-size: 0.8rem; color: #64748b; }
  button { background: #38bdf8; color: #0b0e11; border: none; padding: 8px 16px; font-family: inherit; font-weight: bold; cursor: pointer; border-radius: 4px; }
  button:hover { background: #7dd3fc; }
</style>
</head>
<body>
  <div class="box">
    <h1>UNIT TRANSLATOR // STRICT &lt;= INPUT</h1>
    <textarea id="input" placeholder="Enter human text..."></textarea>
    <div class="output" id="output">AWAITING INPUT</div>
    <div class="bar">
      <span class="ratio" id="ratio">LEN: 0 / 0</span>
      <button onclick="copyText()">COPY</button>
    </div>
  </div>
  <script>
    const input = document.getElementById('input');
    const output = document.getElementById('output');
    const ratio = document.getElementById('ratio');
    let timer;

    input.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(async () => {
        const res = await fetch('/translate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: input.value })
        });
        const data = await res.json();
        output.textContent = data.result || "AWAITING INPUT";
        ratio.textContent = `LEN: ${data.result.length} / ${input.value.trim().length}`;
      }, 100);
    });

    function copyText() {
      navigator.clipboard.writeText(output.textContent);
    }
  </script>
</body>
</html>"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(HTML_PAGE.encode("utf-8"))

    def do_POST(self):
        if self.path == "/translate":
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            translated = robot_translate(payload.get("text", ""))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"result": translated}).encode("utf-8"))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Strict <= Input Robot Translator")
    parser.add_argument("-p", "--port", type=int, default=int(os.environ.get("PORT", 8080)), help="Port to bind to")
    args = parser.parse_args()

    server = HTTPServer(("0.0.0.0", args.port), Handler)
    print(f"ONLINE // PORT {args.port}")
    server.serve_forever()
