"""Markdown -> styled A4 PDF.  ./run.sh make_pdf docs/PROJECT_EXPLAINED.md docs/PROJECT_EXPLAINED.pdf"""
import os
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/dev-sdks/playwright-browsers")
import sys, markdown
from playwright.sync_api import sync_playwright
src, out = sys.argv[1], sys.argv[2]
body = markdown.markdown(open(src).read(), extensions=["tables", "fenced_code", "sane_lists"])
import base64, os, re
def _inline(m):   # embed local images so the PDF needs no file paths
    path = os.path.join(os.path.dirname(os.path.abspath(src)), m.group(1))
    if not os.path.exists(path):
        return m.group(0)
    return 'src="data:image/png;base64,' + base64.b64encode(open(path, "rb").read()).decode() + '"'
body = re.sub(r'src="([^":]+\.png)"', _inline, body)
css = """
body{font-family:'DejaVu Sans',Arial,sans-serif;font-size:10.5pt;line-height:1.5;color:#1a1a1a;max-width:100%}
h1{font-size:22pt;border-bottom:3px solid #2b6cb0;padding-bottom:6px;color:#1a365d}
h2{font-size:15pt;color:#2b6cb0;margin-top:26px;border-bottom:1px solid #cbd5e0;padding-bottom:3px;page-break-after:avoid}
h3{font-size:12pt;color:#2c5282;page-break-after:avoid}
table{border-collapse:collapse;width:100%;margin:10px 0;font-size:9.5pt;page-break-inside:avoid}
th{background:#ebf4ff;color:#1a365d;text-align:left}
th,td{border:1px solid #cbd5e0;padding:5px 7px;vertical-align:top}
tr:nth-child(even) td{background:#f7fafc}
code{font-family:'DejaVu Sans Mono',monospace;font-size:9pt;background:#edf2f7;padding:1px 4px;border-radius:3px}
pre{background:#f7fafc;border:1px solid #cbd5e0;border-left:4px solid #2b6cb0;padding:10px;overflow-x:auto;page-break-inside:avoid;white-space:pre-wrap}
pre code{background:none;padding:0;font-size:7.2pt}
img{max-width:100%;border:1px solid #cbd5e0;margin:8px 0;page-break-inside:avoid}
"""
html = f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(); pg.set_content(html); 
    pg.pdf(path=out, format="A4", margin=dict(top="18mm", bottom="18mm", left="16mm", right="16mm"),
           display_header_footer=True, header_template="<span></span>",
           footer_template="<div style='font-size:8pt;width:100%;text-align:center;color:#718096'><span class='pageNumber'></span> / <span class='totalPages'></span></div>")
    b.close()
