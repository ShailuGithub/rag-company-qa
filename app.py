"""A small local web page to try the search.  Run:  python app.py  then open http://127.0.0.1:8000"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from qa_engine import QAEngine
from rag_pipeline import ROLES, ingest

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DocSense</title><style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#fbfbfd;color:#1d1d1f;font:16px/1.6 'Segoe UI Variable','Segoe UI',system-ui,sans-serif;padding:11vh 20px 80px}
main{max-width:680px;margin:0 auto}
button,input{font:inherit;color:inherit;border:0;background:none}
button{cursor:pointer}
h1{text-align:center;font-size:40px;font-weight:600;letter-spacing:-.03em}
.sub{text-align:center;color:#86868b;margin-bottom:34px}
form{display:flex;background:#fff;border-radius:999px;padding:8px 8px 8px 24px;box-shadow:0 1px 3px rgba(0,0,0,.06),0 10px 40px rgba(0,0,0,.07)}
input{flex:1;min-width:0;outline:0}
form button{background:#0071e3;color:#fff;border-radius:999px;padding:9px 24px}
.roles{display:flex;flex-wrap:wrap;justify-content:center;gap:4px;margin-top:22px}
.roles button{padding:4px 10px;border-radius:999px;font-size:14px;color:#86868b}
.roles button.on{background:#1d1d1f;color:#fff}
.examples{text-align:center;margin-top:26px}
.examples button{display:block;margin:0 auto;color:#0071e3;font-size:14px;padding:2px}
.note{text-align:center;color:#86868b;font-size:13px;margin:36px 0 14px}
article{background:#fff;border-radius:18px;padding:20px 24px;margin-bottom:12px;box-shadow:0 1px 3px rgba(0,0,0,.05);animation:in .35s ease both}
@keyframes in{from{opacity:0;transform:translateY(8px)}}
h2{font-size:16px;font-weight:600}
pre{white-space:pre-wrap;font:inherit;color:#3a3a3c;margin-top:4px}
table{border-collapse:collapse;width:100%;margin-top:8px;font-size:15px}th,td{text-align:left;padding:7px 0;border-bottom:1px solid #f0f0f2}th{color:#86868b;font-weight:500}
small{display:block;color:#a1a1a6;margin-top:10px}
</style></head><body><main>
<h1>DocSense</h1>
<p class="sub">Ask your company documents</p>
<form id="form"><input id="question" placeholder="Ask a question" required autocomplete="off"><button>Search</button></form>
<div class="roles" id="roles" data-roles="ROLE_LIST"></div>
<div class="examples" id="examples">
  <button type="button">What was Q3 revenue?</button>
  <button type="button">How much can I spend on food while travelling?</button>
  <button type="button">How often do database backups run?</button>
</div>
<div id="results"></div>
</main>
<script>
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e; };
const label = r => r.replace(/_/g, ' ').replace(/^hr /, 'HR ').replace(/^./, c => c.toUpperCase());
let role = 'intern';

function search() { if ($('question').value.trim()) $('form').requestSubmit(); }

$('roles').dataset.roles.split(',').forEach(name => {
  const b = el('button', label(name), name === role ? 'on' : '');
  b.onclick = () => { role = name; [...b.parentNode.children].forEach(x => x.classList.toggle('on', x === b)); search(); };
  $('roles').append(b);
});
document.querySelectorAll('#examples button').forEach(b => b.onclick = () => { $('question').value = b.textContent; search(); });

$('form').onsubmit = async event => {
  event.preventDefault();
  $('examples').hidden = true;
  const results = $('results');
  results.replaceChildren(el('p', 'Thinking...', 'note'));
  const query = {question: $('question').value, role};
  const reply = await fetch('/ask', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(query)});
  const found = await reply.json();
  if (!reply.ok) { results.replaceChildren(el('p', found.error, 'note')); return; }
  const answer = el('article', '');
  answer.append(el('pre', found.answer));
  results.replaceChildren(el('p', 'Answer for ' + label(query.role), 'note'), answer);
  found.citations.forEach(c => {
    const card = el('article', '');
    card.append(el('h2', '[' + c.ref + '] ' + c.title), el('pre', c.excerpt), el('small', c.chunk_id));
    results.append(card);
  });
  results.append(el('p', 'Trace ' + found.trace_id, 'note'));
};
</script></body></html>"""

engine = None


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, content_type, body):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, "text/html", PAGE.replace("ROLE_LIST", ",".join(ROLES)))

    def do_POST(self):
        # Only accept JSON, so another website open in the browser cannot post to this page.
        if self.path != "/ask" or self.headers.get("Content-Type") != "application/json":
            return self._send(404, "text/plain", "Not found")
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            result = engine.ask(body["question"], body["role"])
        except Exception as error:  # noqa: BLE001 - show the problem on the page
            return self._send(400, "application/json", json.dumps({"error": str(error)}))
        self._send(200, "application/json", json.dumps(result))


if __name__ == "__main__":
    print("Preparing the index...")
    ingest()
    engine = QAEngine()
    print("Open http://127.0.0.1:8000   (press Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
