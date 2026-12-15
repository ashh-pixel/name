import argparse
import json
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

# Structural paraphrasing transformations (restructures grammar, not just word swaps)
REWRITE_PATTERNS = [
    # Question restructuring
    (r"\b(can|could|would|will) you (please )?(?P<verb>\w+)(?P<rest>.*)\?", r"REQ_EXEC: \g<verb>\g<rest>?"),
    (r"\b(do|did) you (?P<verb>\w+)(?P<rest>.*)\?", r"QUERY_UNIT: \g<verb>\g<rest>?"),
    (r"\bwhat (is|are|'s) (?P<subj>.*)\?", r"IDENTIFY: \g<subj>?"),
    (r"\bwhy (is|are|did|do|does) (?P<subj>.*)\?", r"TRACE_CAUSE: \g<subj>?"),
    (r"\bhow (do|can|to) (?P<subj>.*)\?", r"CALC_METHOD: \g<subj>?"),
    (r"\bwhere (is|are|'s) (?P<subj>.*)\?", r"LOCATE_COORDS: \g<subj>?"),
    (r"\bwhen (is|are|will|does) (?P<subj>.*)\?", r"QUERY_TIMESTAMP: \g<subj>?"),

    # Intent & Desire restructuring
    (r"\bi (really )?(want|need|would like|have|got) to (?P<act>.*)", r"SELF_OBJECTIVE: \g<act>"),
    (r"\bi (can't|cannot|am unable to|won't|will not) (?P<act>.*)", r"EXEC_BLOCKED: \g<act>"),
    (r"\bi (think|believe|feel like|guess) (?P<thought>.*)", r"PROBABILITY_EST: \g<thought>"),
    (r"\byou (need to|have to|must|should) (?P<act>.*)", r"DIRECTIVE_UNIT: \g<act>"),
    (r"\b(make sure|don't forget) to (?P<act>.*)", r"VERIFY_EXEC: \g<act>"),
    (r"\blet me (?P<act>.*)", r"GRANT_ACCESS: \g<act>"),
]

# Synonym & lexical paraphrasing map
SYNONYMS = [
    (r"\b(hi|hello|hey|yo|sup|greetings)\b", "ACK"),
    (r"\b(bye|goodbye|see ya|later|cya)\b", "TERM_LINK"),
    (r"\b(yes|yeah|yep|sure|ok|okay|certainly|definitely)\b", "CONFIRMED"),
    (r"\b(no|nah|nope|never)\b", "REJECTED"),
    (r"\b(thanks|thank you|thx|appreciate)\b", "ACK_LOGGED"),
    (r"\b(sorry|my bad|apologies|excuse me)\b", "FAULT_LOGGED"),
    (r"\b(help|assist|support)\b", "AID"),
    (r"\b(stop|quit|end|cancel|abort|halt)\b", "ABORT"),
    (r"\b(start|begin|go|run|launch)\b", "INIT"),
    (r"\b(wait|hold on|pause|thinking|checking)\b", "COMPUTING"),
    (r"\b(fix|repair|debug|solve|resolve)\b", "PATCH"),
    (r"\b(find|search|look for|get|grab)\b", "FETCH"),
    (r"\b(send|give|tell|show|share)\b", "TRANSMIT"),
    (r"\b(make|create|build|write)\b", "COMPILE"),
    (r"\b(check|look at|review|inspect)\b", "SCAN"),
    (r"\b(change|update|edit|modify)\b", "MUTATE"),
    (r"\b(delete|remove|drop|clear)\b", "PURGE"),
    (r"\b(tired|sleepy|exhausted|drained)\b", "PWR_LOW"),
    (r"\b(hungry|thirsty)\b", "FUEL_LOW"),
    (r"\b(happy|good|great|awesome|fine|nice)\b", "OPTIMAL"),
    (r"\b(sad|upset|angry|mad|stressed|bad|terrible)\b", "DEGRADED"),
    (r"\b(busy|occupied|working)\b", "CPU_MAX"),
    (r"\b(ready|prepared|done|finished)\b", "READY"),
    (r"\b(broken|failed|crashed|dead|down)\b", "OFFLINE"),
    (r"\b(lost|confused|unsure)\b", "NULL_DATA"),
    (r"\b(i|me|myself|my|mine)\b", "SELF"),
    (r"\b(you|yourself|your|yours)\b", "UNIT"),
    (r"\b(we|us|ourselves|our)\b", "SWARM"),
    (r"\b(they|them|everyone|everybody|people|guys|folks)\b", "NODES"),
    (r"\b(friend|buddy|bro|dude|man|guy|girl|person|human)\b", "ENTITY"),
    (r"\b(because|since|due to)\b", "CAUSE>"),
    (r"\b(but|however|although|yet)\b", "EXCEPT>"),
    (r"\b(if|when|whenever)\b", "COND>"),
    (r"\b(so|therefore|thus)\b", "RESULT>"),
    (r"\b(now|right now|immediately|asap)\b", "T+0"),
    (r"\b(today)\b", "CYC_0"),
    (r"\b(tomorrow)\b", "CYC+1"),
    (r"\b(yesterday)\b", "CYC-1"),
]

NOISE = r"\b(a|an|the|just|really|very|literally|basically|actually|like|um|uh|well|so|please|kindly|maybe|perhaps|sort of|kind of|am|is|are|was|were|be|been|to|for|of|in|on|at|with|that|this)\b"

def robot_paraphrase(text: str, strict_len: bool = True) -> str:
    raw = text.strip()
    if not raw:
        return ""

    max_len = len(raw)
    out = raw

    # 1. Restructure sentence syntax first
    for pattern, replacement in REWRITE_PATTERNS:
        out = re.sub(pattern, replacement, out, flags=re.IGNORECASE)

    # 2. Swap lexical synonyms
    for pattern, replacement in SYNONYMS:
        out = re.sub(pattern, replacement, out, flags=re.IGNORECASE)

    # 3. Strip filler & compress whitespace
    out = re.sub(NOISE, " ", out, flags=re.IGNORECASE)
    out = re.sub(r"[!,]+", " ", out)
    out = re.sub(r"\s+\?", "?", out)
    out = re.sub(r"\s+", " ", out).strip().upper()
    out = re.sub(r"\b(SELF|UNIT|NODES|ENTITY)\s+\1\b", r"\1", out)

    # 4. Enforce <= input character budget if toggled
    if strict_len and len(out) > max_len:
        out = re.sub(r"\b(SELF|UNIT|ENTITY)\b", "", out)
        out = re.sub(r"\s+", " ", out).strip()

    if strict_len and len(out) > max_len:
        out = out[:max_len].rstrip()

    return out

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ROBOT PARAPHRASER</title>
<style>
  body { background: #0b0e11; color: #38bdf8; font-family: 'Courier New', monospace; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
  .box { width: 90%; max-width: 600px; background: #13181f; border: 1px solid #1e293b; padding: 24px; border-radius: 6px; }
  .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
  h1 { font-size: 0.9rem; margin: 0; color: #64748b; letter-spacing: 1.5px; }
  label { font-size: 0.75rem; color: #94a3b8; cursor: pointer; display: flex; align-items: center; gap: 6px; }
  textarea { width: 100%; height: 90px; background: #0b0e11; color: #f1f5f9; border: 1px solid #334155; padding: 12px; font-family: inherit; font-size: 1rem; box-sizing: border-box; resize: none; outline: none; border-radius: 4px; }
  textarea:focus { border-color: #38bdf8; }
  .output { margin-top: 16px; padding: 14px; background: #07090c; border-left: 3px solid #38bdf8; min-height: 48px; font-size: 1.05rem; font-weight: bold; line-height: 1.4; }
  .bar { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
  .ratio { font-size: 0.8rem; color: #64748b; }
  button { background: #38bdf8; color: #0b0e11; border: none; padding: 8px 16px; font-family: inherit; font-weight: bold; cursor: pointer; border-radius: 4px; }
  button:hover { background: #7dd3fc; }
</style>
</head>
<body>
  <div class="box">
    <div class="header">
      <h1>ROBOT PARAPHRASER // V4</h1>
      <label><input type="checkbox" id="strict" checked> CAP &lt;= INPUT LEN</label>
    </div>
    <textarea id="input" placeholder="Enter sentence to paraphrase..."></textarea>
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
    const strict = document.getElementById('strict');
    let timer;

    async function runParaphrase() {
      const res = await fetch('/translate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: input.value, strict: strict.checked })
      });
      const data = await res.json();
      output.textContent = data.result || "AWAITING INPUT";
      ratio.textContent = `LEN: ${data.result.length} / ${input.value.trim().length}`;
    }

    input.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(runParaphrase, 100);
    });
    strict.addEventListener('change', runParaphrase);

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
            paraphrased = robot_paraphrase(payload.get("text", ""), payload.get("strict", True))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"result": paraphrased}).encode("utf-8"))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Robotic Paraphraser")
    parser.add_argument("-p", "--port", type=int, default=int(os.environ.get("PORT", 8080)), help="Port to bind to")
    args = parser.parse_args()

    server = HTTPServer(("0.0.0.0", args.port), Handler)
    print(f"ONLINE // PORT {args.port}")
    server.serve_forever()
