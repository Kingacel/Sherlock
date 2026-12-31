"""Run: python upload_app.py, then open http://127.0.0.1:8765"""
import base64, html, io, json, os, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from docx import Document

from data_processing.intake import to_pdf, verify
from matching_model.llm import GeminiLLM

HOST = "127.0.0.1:8765"
LIMIT = 20 * 1024 * 1024
PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Sherlock upload</title><style>:root{color-scheme:light dark}body{font:15px system-ui;margin:16px}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #8886;padding:6px;text-align:left;vertical-align:top;overflow-wrap:anywhere}a{margin-right:16px}</style>
<h1>Sherlock</h1><p>Choose a PDF, JPG or PNG. It is sent to Google's Gemini service for extraction.</p>
<input type="file" id="f" accept=".pdf,.jpg,.jpeg,.png"><div id="out"></div>
<script>f.onchange=async()=>{if(!f.files[0])return;out.textContent="Extracting…";f.disabled=true;
try{const r=await fetch("/extract",{method:"POST",headers:{"X-Sherlock":"1"},body:f.files[0]});const j=await r.json();
if(!r.ok)throw Error(j.error);
out.innerHTML=`<p><a download="report.docx" href="data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;base64,${j.docx}">Download Word report</a><a download="extraction.json" href="data:application/json;base64,${j.json}">Download JSON</a></p>`+j.html}
catch(e){out.textContent="Failed: "+e.message}f.disabled=false;f.value=""}</script>"""


def label(k):
    return k.replace("_", " ").capitalize()


def lines(v, depth=0):
    """Flatten the extraction into (depth, text) rows for the Word report."""
    items = v.items() if isinstance(v, dict) else enumerate(v, 1)
    for k, x in items:
        name = label(k) if isinstance(k, str) else f"#{k}"
        if isinstance(x, (dict, list)) and x:
            yield depth, name
            yield from lines(x, depth + 1)
        else:
            yield depth, f"{name}: {'—' if x in (None, '', [], {}) else x}"


def to_docx(data):
    doc = Document()
    doc.add_heading("Sherlock extraction report", 0)
    doc.add_paragraph("Machine-extracted. Check every fact against the original document.")
    for key, value in data.items():
        doc.add_heading(label(key), 1)
        if isinstance(value, (dict, list)) and value:
            for depth, text in lines(value):
                doc.add_paragraph(text).paragraph_format.left_indent = depth * 228600
        else:
            doc.add_paragraph("—")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_html(v):
    if isinstance(v, dict):
        return "<table>" + "".join(f"<tr><th>{html.escape(label(k))}</th><td>{to_html(x)}</td></tr>" for k, x in v.items()) + "</table>"
    if isinstance(v, list):
        return "<ul>" + "".join(f"<li>{to_html(x)}</li>" for x in v) + "</ul>" if v else "—"
    return "—" if v in (None, "") else html.escape(str(v))


def process(raw, llm):
    pdf, text = to_pdf(raw)
    data = verify(llm.extract(pdf), text).model_dump()
    enc = lambda b: base64.b64encode(b).decode()
    return {"html": to_html(data), "docx": enc(to_docx(data)),
            "json": enc(json.dumps(data, indent=2, ensure_ascii=False).encode())}


class Handler(BaseHTTPRequestHandler):
    llm = None

    def send(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        if self.headers.get("Host") != HOST or self.path != "/":
            return self.send(404, "Not found", "text/plain")
        self.send(200, PAGE, "text/html")

    def do_POST(self):
        # Host and custom header stop other websites from using this local server.
        if self.headers.get("Host") != HOST or self.headers.get("X-Sherlock") != "1" or self.path != "/extract":
            return self.send(403, json.dumps({"error": "Forbidden"}))
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= LIMIT:
                raise ValueError("File must be between 1 byte and 20 MB")
            self.send(200, json.dumps(process(self.rfile.read(size), self.llm)))
        except Exception as exc:
            self.send(400, json.dumps({"error": str(exc)}))


def main():
    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("Set GEMINI_API_KEY first.")
    Handler.llm = GeminiLLM(SimpleNamespace(extract_model=os.environ.get("EXTRACT_MODEL", "gemini-helium")))
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    webbrowser.open("http://" + HOST)
    print("Running at http://" + HOST, "(Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
