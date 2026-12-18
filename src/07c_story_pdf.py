"""Step 8c: static PDF of the article (output/story/preview.html -> output/story/hr1_cook_county_static.pdf).

Does not touch the interactive article. Takes the page 07b built, makes a print copy (output/story/print.html) with
story/print.css plus small script patches, and prints that copy with headless Chrome (or Edge). In the copy:
  - each scrolly chart is drawn once at its key step(s): SNAP and Medicaid timeline at their last step; the people grid
    at "who must report work" and "middle scenario" side by side; the Medicaid and SNAP maps (middle scenario) side by side
  - step cards become paragraphs; hover hints, buttons, click-open tables and the "Your turn" map step are hidden
  - the money bar chart is left out (its numbers are all in the text)
Every patch anchor must be found exactly once, so a change to the article that breaks the print copy stops the build.
Needs internet (d3, fonts from CDNs). Set CHROME=/path/to/chrome if Chrome or Edge is not in a standard place.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pdfplumber

sys.path.insert(0, str(Path(__file__).parent))
from lib.checks import Checks  # noqa: E402
from lib.common import OUT, ROOT  # noqa: E402

STEP = "07c_story_pdf"
ck = Checks(STEP)
src = OUT / "story" / "preview.html"
tmp = OUT / "story" / "print.html"
pdf = OUT / "story" / "hr1_cook_county_static.pdf"

PRINT_FIGURES = r'''
  // static (PDF) copy: draw each scrolly chart at its key step(s) and keep a copy of the figure for each
  function printFigures() {
    const SC = { low: "low", mid: "middle", high: "high" };
    const shots = {
      "snap-scrolly": [() => { snapStep = snapPrev = 4; drawSnap(); }],
      "mcd-scrolly": [() => { mcdStep = mcdPrev = 4; drawMcd(); }],
      "ppl-scrolly": [() => { pplStep = 2; pplPrev = -1; drawPpl(); }, () => { pplStep = 3; pplPrev = -1; drawPpl(); }],
      "map-scrolly": ["medicaid", "snap"].map((pg) => () => {
        state.pg = pg; state.sc = "mid"; state.focus = null; drawMap();
        document.getElementById("map-title").textContent += `, ${SC[state.sc]} scenario`;
      }),
    };
    Object.entries(shots).forEach(([id, draws]) => {
      const fig = document.querySelector(`#${id} .graphic`);
      const row = document.createElement("div");
      row.className = "print-figs";
      fig.before(row);
      row.appendChild(fig);
      // charts size themselves to their box, so set the print width (full, or half for a pair) before drawing
      if (draws.length > 1) fig.style.flex = "0 0 calc(50% - 0.15in)";
      draws.forEach((draw) => {
        draw();
        const copy = fig.cloneNode(true);
        copy.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
        copy.removeAttribute("aria-describedby");
        row.insertBefore(copy, fig);
      });
      fig.remove();
      if (draws.length > 1) { // a pair shares one source note, printed once at full width
        const feet = row.querySelectorAll(".g-foot"), foot = feet[0].cloneNode(true);
        feet.forEach((f) => f.remove());
        foot.style.marginBottom = "0.6rem";
        row.after(foot);
      }
    });
  }
'''
MCD_KEY = ('<div class="ppl-legend print-only"><span><i style="background:var(--c-noncit)"></i>Noncitizen cut</span>'
           '<span><i style="background:var(--c-work)"></i>Work requirement</span><span><i style="background:var(--c-renew)">'
           '</i>Six-month renewals</span><span><span class="key-line"></span>Low and high scenario totals</span></div>')
STATIC_NOTE = ('<p>This is the static version of an interactive article: <a href="https://rushikeshay.github.io/hr1-cook-il/">rushikeshay.github.io/hr1-cook-il</a>. The interactive version lets you change the scenario '
               'and program on the zip map, point at any zip area or chart for its numbers, and see every chart as a table.</p>')
css = (ROOT / "story" / "print.css").read_text(encoding="utf-8")

PATCHES = [  # (what, anchor in the built page, replacement)
    ("print flag + print stylesheet", "</title>",
     '</title>\n<script>document.documentElement.setAttribute("data-print", "");</script>\n<style>\n' + css + "</style>"),
    ("Medicaid chart: color key (the last step has no cause labels)",
     "includes exempt adults who miss the paperwork.</p>", "includes exempt adults who miss the paperwork.</p>\n" + MCD_KEY),
    ("map: drop the interactive 'Your turn' step", '<div class="step" data-step="4"><span class="tag">Your turn</span>',
     '<div class="step no-print" data-step="4"><span class="tag">Your turn</span>'),
    ("map subtitle: no buttons on paper",
     "Darker zip areas lose more residents per 1,000. Use the buttons to switch program and scenario; gray areas have under 1,000 residents.",
     "Darker zip areas lose more residents per 1,000; gray areas have under 1,000 residents."),
    ("footer: say this is the static version", '<p id="built"></p>', STATIC_NOTE + '\n  <p id="built"></p>'),
    ("no motion", 'const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;',
     'const PRINT = true;\n  const reduce = true;'),
    ("profile chart: shorter rows", "rowH = 40;", "rowH = PRINT ? 27 : 40;"),
    ("no scrolling: draw the print figures instead",
     "const sc1 = scrollama(), sc2 = scrollama(), sc3 = scrollama(), sc4 = scrollama();",
     "if (PRINT) { document.fonts.ready.then(() => { drawBoth(); drawMoney(); printFigures(); }); return; }\n"
     "  const sc1 = scrollama(), sc2 = scrollama(), sc3 = scrollama(), sc4 = scrollama();"),
    ("print figure function", "drawBoth(); drawMoney(); pplPrev = 0;\n})();",
     "drawBoth(); drawMoney(); pplPrev = 0;\n" + PRINT_FIGURES + "})();"),
]
html = src.read_text(encoding="utf-8")
for what, old, new in PATCHES:
    n = html.count(old)
    ck.equal(f"patch anchor found once: {what}", n, 1)
    html = html.replace(old, new, 1)
if ck.failed:
    ck.finish()
tmp.write_text(html, encoding="utf-8")

candidates = [os.environ.get("CHROME"),
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              shutil.which("google-chrome"), shutil.which("chromium")]
chrome = next((c for c in candidates if c and Path(c).exists()), None)
if chrome is None:
    sys.exit("Chrome not found: set CHROME=/path/to/chrome")

pdf.unlink(missing_ok=True)
subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--hide-scrollbars",
                "--window-size=1000,1400", "--virtual-time-budget=20000", f"--print-to-pdf={pdf}",
                tmp.resolve().as_uri()], check=True, capture_output=True, timeout=180)
ck.true("PDF written", pdf.exists())

with pdfplumber.open(pdf) as doc:
    pages = len(doc.pages)
    text = "\n".join(p.extract_text() or "" for p in doc.pages)
ck.between("page count under 10 (shareable length)", pages, 4, 9, detail=f"{pages} pages")
ck.true("no unfilled numbers", "[missing" not in text and "NaN" not in text)
ck.true("charts drew (axis labels present)", bool(re.search(r"\d{3}K", text)), detail="e.g. SNAP axis 600K")
for phrase in ["SNAP: the cuts already happened", "Who loses Medicaid", "People off SNAP per 1,000 residents",
               "The money that leaves the county", "What the county is doing", "Sources", "ERR-265"]:
    ck.true(f"text present: {phrase}", phrase in text)
print(f"PDF: {pdf} ({pages} pages, {pdf.stat().st_size / 1024:.0f} KB)")
ck.finish()
