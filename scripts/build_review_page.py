#!/usr/bin/env python3
"""Build a standalone, offline paraphrase-review page.

One HTML file, no server, no network. A reviewer opens it, works through the
pairs, and downloads a CSV in the format `data-civic/paraphrase_review.csv`
expects. Nothing is uploaded anywhere.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "review_page.html"


def collect(with_hints: bool = True):
    questions = json.loads((ROOT / "data-civic/questions.json").read_text())
    reviews = list(csv.DictReader(open(ROOT / "data-civic/paraphrase_review.csv", encoding="utf-8-sig")))
    mine = {}
    for row in reviews:
        if row["reviewer_id"].strip() == "ai-pass-1":
            mine[(row["question_id"], int(row["variation"]))] = (row["meaning_preserved"], row["notes"])

    items = []
    for q in questions:
        variants = q["variations"]
        for k in (1, 2):
            decision, note = mine.get((q["question_id"], k), ("", ""))
            if not with_hints:
                decision, note = "", ""
            items.append({
                "id": q["question_id"], "v": k, "cat": q["category"],
                "orig": variants[0], "para": variants[k],
                "hint": decision, "hint_note": note,
            })
    return items


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Paraphrase review — CCRI</title>
<style>
:root{--ink:#172d39;--muted:#60757b;--paper:#f5f5ef;--white:#fff;--line:#dce4df;
--teal:#17645a;--light:#e9f3ed;--orange:#a94e20;--red:#9b2c2c;--soft-orange:#fdf3e7}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 -apple-system,Segoe UI,Arial,sans-serif}
header{background:var(--teal);color:#fff;padding:16px 22px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{margin:0;font-size:17px;font-weight:600}
header .meta{font-size:12.5px;color:#cfe3dd}
main{max-width:900px;margin:0 auto;padding:22px}
.bar{height:6px;background:var(--line);border-radius:99px;overflow:hidden;margin:10px 0 18px}
.bar i{display:block;height:100%;background:var(--teal);width:0;transition:width .2s}
.card{background:var(--white);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:16px}
.tag{font:11.5px/1.4 ui-monospace,monospace;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.q{font-size:17px;color:var(--teal);margin:6px 0 14px;font-weight:550}
.lbl{font-size:11px;font-weight:600;letter-spacing:.06em;color:var(--muted);text-transform:uppercase;margin-top:10px}
.box{background:var(--light);border-radius:6px;padding:10px 12px;margin-top:5px;font-size:15px}
.hint{background:var(--soft-orange);border-left:3px solid var(--orange);padding:9px 12px;border-radius:5px;
margin-top:12px;font-size:13px;color:#6b3a12}
.actions{display:flex;gap:10px;margin-top:14px;flex-wrap:wrap}
button{font:inherit;border-radius:8px;border:1px solid var(--line);background:#fff;padding:9px 16px;cursor:pointer}
button.primary{background:var(--teal);border-color:var(--teal);color:#fff}
button.reject{background:#fff;border-color:var(--red);color:var(--red)}
button:disabled{opacity:.5;cursor:default}
input,textarea{font:inherit;border:1px solid var(--line);border-radius:7px;padding:8px 10px;width:100%;background:#fff}
textarea{min-height:52px;resize:vertical;margin-top:10px}
.done{text-align:center;padding:40px 20px;color:var(--muted)}
.kbd{font:11px ui-monospace,monospace;color:var(--muted)}
footer{max-width:900px;margin:0 auto;padding:0 22px 50px;font-size:12.5px;color:var(--muted)}
</style></head>
<body>
<header>
  <h1>Paraphrase review</h1>
  <span class="meta" id="progress">0 of 0 decided</span>
  <span style="margin-left:auto" class="meta">CCRI · CivicActions question set</span>
</header>
<main>
  __RULES__
  <div class="card" id="setup">
    <div class="tag">Before you start</div>
    <p style="margin:8px 0 14px">Two wordings of one question. Approve a pair only when the paraphrase keeps the
      intent, the scope (who it applies to), every condition, and the same answerability — a paraphrase must not turn
      an unanswerable question into an answerable one, or the reverse. Reject anything that adds a condition, drops
      one, widens or narrows the scope, assumes a unit of measurement, or changes what is being asked.</p>
    <label class="lbl" for="rid">Your reviewer ID (initials are enough)</label>
    <input id="rid" placeholder="reviewer-B" autocomplete="off">
    __SLOT_UI__
    <div class="actions"><button class="primary" id="start">Start reviewing</button></div>
    <p class="kbd" style="margin-top:10px"><a href="#" id="reset">Clear any saved progress in this browser</a></p>
    <p class="kbd" style="margin-top:12px">Keyboard: A approve · R reject · S skip. Progress is saved in this browser.</p>
  </div>
  <div class="bar"><i id="fill"></i></div>
  <div id="card"></div>
  <div class="done" id="done" style="display:none">
    <b>All 120 pairs decided.</b>
    <p>Download the CSV and send it back.</p>
    <button class="primary" id="export">Download CSV</button>
  </div>
</main>
<footer>
  <p>This page is a single local file. Nothing you type leaves this computer, and nothing is uploaded
  anywhere. The CSV it produces drops straight into
  <code>data-civic/paraphrase_review.csv</code>.</p>
</footer>
<script>
const ITEMS = __ITEMS__;
const KEY = 'ccri.paraphrase.review.__BUILD__';
let state = JSON.parse(localStorage.getItem(KEY) || '{"rater":"","decisions":{},"i":0}');

const $ = s => document.querySelector(s);
const save = () => localStorage.setItem(KEY, JSON.stringify(state));
const decided = () => Object.keys(state.decisions).length;

function nextIndex(from) {
  for (let k = from; k < ITEMS.length; k++) {
    const key = ITEMS[k].id + '|' + ITEMS[k].v;
    if (!state.decisions[key]) return k;
  }
  return ITEMS.length;
}

function render() {
  $('#progress').textContent = decided() + ' of ' + ITEMS.length + ' decided';
  $('#fill').style.width = (100 * decided() / ITEMS.length) + '%';
  if (state.i >= ITEMS.length) {
    $('#card').innerHTML = '';
    $('#done').style.display = 'block';
    return;
  }
  $('#done').style.display = 'none';
  const it = ITEMS[state.i];
  const key = it.id + '|' + it.v;
  const previous = state.decisions[key] || {};
  $('#card').innerHTML = `
    <div class="card">
      <div class="tag">${it.id} · paraphrase ${it.v} · ${it.cat}</div>
      <div class="lbl">Original question</div><div class="q">${esc(it.orig)}</div>
      <div class="lbl">Candidate paraphrase</div><div class="box">${esc(it.para)}</div>
      ${it.hint === '0' ? `<div class="hint"><b>Flagged by an automatic first pass:</b> ${esc(it.hint_note)}</div>` : ''}
      <textarea id="note" placeholder="Note (optional, but say why when you reject)">${esc(previous.note || '')}</textarea>
      <div class="actions">
        <button class="primary" id="approve">✓ Approve meaning</button>
        <button class="reject" id="reject">✗ Reject</button>
        <button id="skip">Skip →</button>
      </div>
      <p class="kbd" style="margin-top:10px">${state.i + 1} of ${ITEMS.length}</p>
    </div>`;
  $('#approve').onclick = () => decide('1');
  $('#reject').onclick = () => decide('0');
  $('#skip').onclick = () => { state.i = nextIndex(state.i + 1); save(); render(); };
}

function decide(decision) {
  const it = ITEMS[state.i];
  const note = $('#note').value.trim();
  if (decision === '0' && !note) { alert('Add a short note explaining what changed.'); return; }
  state.decisions[it.id + '|' + it.v] = { d: decision, note };
  state.i = nextIndex(state.i + 1);
  save(); render();
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

$('#reset').onclick = (e) => {
  e.preventDefault();
  if (!confirm('Clear saved progress and start from the first pair?')) return;
  state = {rater: '', decisions: {}, i: 0};
  localStorage.removeItem(KEY);
  location.reload();
};

$('#start').onclick = () => {
  const rid = $('#rid').value.trim();
  if (!rid) { alert('Enter a reviewer ID first.'); return; }
  state.rater = rid;
  if ($('#slot')) state.slot = $('#slot').value;
  state.i = nextIndex(0);
  save();
  $('#setup').style.display = 'none';
  render();
};

$('#export').onclick = () => {
  const rows = [['question_id','variation','review_slot','reviewer_id','meaning_preserved','notes']];
  for (const it of ITEMS) {
    const d = state.decisions[it.id + '|' + it.v];
    if (!d) continue;
    rows.push([it.id, it.v, state.slot || '2', state.rater, d.d, (d.note || '').replace(/[\\r\\n]+/g, ' ')]);
  }
  const csv = rows.map(r => r.map(v => /[",\\n]/.test(v) ? '"' + String(v).replace(/"/g, '""') + '"' : v).join(',')).join('\\n');
  const blob = new Blob([csv], {type: 'text/csv'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'paraphrase_review_' + (state.rater || 'reviewer').replace(/[^A-Za-z0-9_-]/g, '_') + '.csv';
  a.click();
};

document.addEventListener('keydown', e => {
  if (['INPUT','TEXTAREA'].includes(document.activeElement.tagName)) return;
  if ($('#setup').style.display !== 'none') return;
  const k = e.key.toLowerCase();
  if (k === 'a') { e.preventDefault(); decide('1'); }
  if (k === 'r') { e.preventDefault(); decide('0'); }
  if (k === 's') { e.preventDefault(); $('#skip').click(); }
});

if (state.rater) { $('#rid').value = state.rater; }
render();
if (state.rater) $('#setup').style.display = 'none';
</script>
</body></html>
"""

RULES = """
  <div class="card">
    <div class="tag">The five rules (v2)</div>
    <ol style="margin:10px 0 0;padding-left:20px;font-size:14px">
      <li><b>No assumed values.</b> Do not introduce a unit, currency, date or number the original does not state.</li>
      <li><b>Identical scope.</b> Same population, same benefit, same leave type. Widening and narrowing both fail.</li>
      <li><b>Qualifiers survive.</b> <i>written</i>, <i>US</i>, <i>ergonomic</i>, <i>per occurrence</i> must remain.</li>
      <li><b>Same answer type.</b> Amount stays amount, process stays process, requirement does not become yes/no.</li>
      <li><b>No added detail.</b> A tool name or a frequency is a scope change.</li>
    </ol>
    <p style="margin:10px 0 0;font-size:13px;color:var(--muted)">Allowed: abbreviations of the same term, synonyms of the same referent,
    word order, voice, register. When the rules do not settle it, reject.</p>
  </div>"""


def blocked_items(items):
    """Pairs that do not yet carry two independent human approvals."""
    import csv as _csv
    ledger = ROOT / "data-civic/paraphrase_review.csv"
    approvals = {}
    for row in _csv.DictReader(open(ledger, encoding="utf-8-sig")):
        who = row["reviewer_id"].strip()
        if row["meaning_preserved"] == "1" and who and who != "ai-pass-1":
            approvals.setdefault((row["question_id"], int(row["variation"])), set()).add(who)
    keep = {(q, v) for q, v in
            ((i["id"], i["v"]) for i in items) if len(approvals.get((q, v), set())) < 2}
    return [i for i in items if (i["id"], i["v"]) in keep]


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true",
                    help="strip the automatic first-pass hints and let the reviewer pick a slot")
    ap.add_argument("--recheck", action="store_true",
                    help="only the pairs that still lack two human approvals, with the v2 rules")
    args = ap.parse_args()

    slot_ui = ("" if not (args.clean or args.recheck) else
               '<label class="lbl" for="slot">Which reviewer slot is this?</label>\n'
               '    <select id="slot" style="font:inherit;border:1px solid var(--line);'
               'border-radius:7px;padding:8px 10px;width:100%;background:#fff">\n'
               '      <option value="1">Slot 1</option><option value="2">Slot 2</option>\n'
               '    </select>')

    if args.recheck:
        args.clean = True

    items = collect(with_hints=not args.clean)
    rules = ""
    if args.recheck:
        items = blocked_items(items)
        rules = RULES

    import hashlib
    build = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()[:8]
    page = (PAGE.replace("__ITEMS__", json.dumps(items, ensure_ascii=False))
                .replace("__SLOT_UI__", slot_ui)
                .replace("__RULES__", rules)
                .replace("__BUILD__", build))
    if args.recheck:
        out = OUT.with_name("review_page_recheck.html")
    elif args.clean:
        out = OUT.with_name("review_page_clean.html")
    else:
        out = OUT
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}  ({out.stat().st_size/1024:.0f} KB, {len(items)} pairs,"
          f" hints={'no' if args.clean else 'yes'})")


if __name__ == "__main__":
    main()
