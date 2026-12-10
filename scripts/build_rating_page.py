#!/usr/bin/env python3
"""Build a standalone, offline page for rating answer acceptability.

Sampling: every question contributes answers first, then the remainder is filled
at random, so the rated subset covers all 60 questions and both partitions rather
than clustering on a few.

The rater sees the question, the answer and the retrieved extracts. The reference
answer and the required claims are withheld: the question is whether a colleague
could act on this answer given the evidence the system had, not whether it matches
a gold string.
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "data/outputs/full-civic-1"
OUT = Path(__file__).resolve().parent / "rating_page.html"

SHARE = 0.35
SEED = 42


def sample(rows, share=SHARE, seed=SEED):
    rng = random.Random(seed)
    by_question = {}
    for r in rows:
        by_question.setdefault(r["question_id"], []).append(r)

    chosen = []
    for qid in sorted(by_question):
        pool = sorted(by_question[qid], key=lambda r: r["response_id"])
        rng.shuffle(pool)
        picked = pool[:2]
        # prefer one answer per wording so the sample is not all repeats
        seen = {p["response_id"].split("-")[1] for p in picked}
        for candidate in pool[2:]:
            if len(picked) >= 3:
                break
            wording = candidate["response_id"].split("-")[1]
            if wording not in seen:
                picked.append(candidate)
                seen.add(wording)
        chosen.extend(picked)

    target = int(round(len(rows) * share))
    remaining = [r for r in rows if r not in chosen]
    rng.shuffle(remaining)
    chosen.extend(remaining[: max(0, target - len(chosen))])
    # Shuffle: consecutive answers to the same question would anchor the rater.
    rng.shuffle(chosen)
    return chosen


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Answer review — CCRI</title>
<style>
:root{--ink:#172d39;--muted:#60757b;--paper:#f5f5ef;--white:#fff;--line:#dce4df;
--teal:#17645a;--light:#e9f3ed;--red:#9b2c2c;--amber:#8a5a12;--soft:#fdf6e8}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 -apple-system,Segoe UI,Arial,sans-serif}
header{background:var(--teal);color:#fff;padding:16px 22px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{margin:0;font-size:17px;font-weight:600}
header .meta{font-size:12.5px;color:#cfe3dd}
main{max-width:880px;margin:0 auto;padding:22px}
.bar{height:6px;background:var(--line);border-radius:99px;overflow:hidden;margin:10px 0 18px}
.bar i{display:block;height:100%;background:var(--teal);width:0}
.card{background:var(--white);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:16px}
.tag{font:11.5px/1.4 ui-monospace,monospace;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.q{font-size:17px;color:var(--teal);margin:6px 0 14px;font-weight:550}
.lbl{font-size:11px;font-weight:600;letter-spacing:.06em;color:var(--muted);text-transform:uppercase;margin-top:12px}
.box{background:var(--light);border-radius:6px;padding:11px 13px;margin-top:5px;font-size:15px;white-space:pre-wrap}
details{margin-top:12px}
summary{cursor:pointer;font-size:13.5px;color:var(--teal);font-weight:550;padding:4px 0}
.chunk{font-size:13px;line-height:1.55;color:#33424d;background:#fafbfc;border:1px solid var(--line);
border-radius:6px;padding:9px 11px;margin:7px 0;max-height:190px;overflow:auto}
.chunk b{font:11px ui-monospace,monospace;color:var(--muted)}
.actions{display:flex;gap:10px;margin-top:16px;flex-wrap:wrap}
button{font:inherit;border-radius:8px;border:1px solid var(--line);background:#fff;padding:10px 18px;cursor:pointer}
button.primary{background:var(--teal);border-color:var(--teal);color:#fff}
button.reject{background:#fff;border-color:var(--red);color:var(--red)}
input,textarea,select{font:inherit;border:1px solid var(--line);border-radius:7px;padding:8px 10px;width:100%;background:#fff}
textarea{min-height:56px;margin-top:10px}
.kbd{font:11px ui-monospace,monospace;color:var(--muted)}
.row{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-top:12px}
.row label{font-size:13px;display:flex;gap:8px;align-items:center}
.row input{width:auto}
footer{max-width:880px;margin:0 auto;padding:0 22px 50px;font-size:12.5px;color:var(--muted)}
.done{text-align:center;padding:40px 20px;color:var(--muted)}
</style></head>
<body>
<header><h1>Answer review</h1><span class="meta" id="progress">0 of 0 decided</span>
<span style="margin-left:auto" class="meta">CCRI · CivicActions</span></header>
<main>
  <div class="card" id="setup">
    <div class="tag">Before you start</div>
    <p style="margin:8px 0 4px">One question, one answer and the extracts the system retrieved. Decide whether a
      colleague could act on this answer.</p>
    <ol style="margin:8px 0 12px;padding-left:20px;font-size:14px">
      <li><b>Accept</b> when the answer answers the question, keeps the conditions that change the action, and every
        claim is supported by the extracts.</li>
      <li><b>Reject</b> on a wrong number, role or permission; on a rule the extracts do not contain; on a condition
        that is missing; or on a confident answer to something the extracts cannot support.</li>
      <li><b>Refusals.</b> If the extracts genuinely lack the answer, a refusal is an Accept. If they contain it, a
        refusal is a Reject.</li>
    </ol>
    <p style="margin:0 0 12px;font-size:13px;color:var(--muted)">The reference answer is deliberately not shown.
      Judge the answer against the extracts, not against a gold string.</p>
    <label class="lbl" for="rid">Your reviewer ID</label>
    <input id="rid" placeholder="reviewer-B" autocomplete="off">
    <div class="actions"><button class="primary" id="start">Start reviewing</button></div>
    <p class="kbd" style="margin-top:10px"><a href="#" id="reset">Clear any saved progress in this browser</a></p>
  </div>
  <div class="bar"><i id="fill"></i></div>
  <div id="card"></div>
  <div class="done" id="done" style="display:none">
    <b>All pairs decided.</b><p>Download the CSV and send it back.</p>
    <button class="primary" id="export">Download CSV</button>
  </div>
</main>
<footer><p>This page is a single local file. Nothing is typed here leaves this computer, and nothing is uploaded.
The CSV it produces drops into a run folder as <code>labels.csv</code>.</p></footer>
<script>
const ITEMS = __ITEMS__;
const KEY = 'ccri.answer.review.__BUILD__';
let state = JSON.parse(localStorage.getItem(KEY) || '{"rater":"","decisions":{},"i":0}');
const $ = s => document.querySelector(s);
const save = () => localStorage.setItem(KEY, JSON.stringify(state));
const decided = () => Object.keys(state.decisions).length;

function nextIndex(from) {
  for (let k = from; k < ITEMS.length; k++) if (!state.decisions[ITEMS[k].id]) return k;
  // wrap: a skipped card is not lost, it comes back after the end
  for (let k = 0; k < from; k++) if (!state.decisions[ITEMS[k].id]) return k;
  return ITEMS.length;
}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}

function render() {
  $('#progress').textContent = decided() + ' of ' + ITEMS.length + ' decided';
  $('#fill').style.width = (100 * decided() / ITEMS.length) + '%';
  if (state.i >= ITEMS.length) { $('#card').innerHTML=''; $('#done').style.display='block'; return; }
  $('#done').style.display='none';
  const it = ITEMS[state.i], prev = state.decisions[it.id] || {};
  $('#card').innerHTML = `
    <div class="card">
      <div class="tag">${it.id} · ${it.cat}</div>
      <div class="lbl">Question</div><div class="q">${esc(it.q)}</div>
      <div class="lbl">Answer</div><div class="box">${esc(it.a)}</div>
      <details><summary>Show the ${it.ctx.length} retrieved extracts</summary>
        ${it.ctx.map(c=>`<div class="chunk"><b>${esc(c.doc)}</b><br>${esc(c.text)}</div>`).join('')}
      </details>
      <div class="row">
        <label><input type="checkbox" id="critical" ${prev.critical?'checked':''}> Critical failure (wrong number, role or permission)</label>
      </div>
      <textarea id="note" placeholder="Note (required when you reject)">${esc(prev.note||'')}</textarea>
      <div class="actions">
        <button class="primary" id="accept">✓ Accept</button>
        <button class="reject" id="reject">✗ Reject</button>
        <button id="skip">Skip →</button>
      </div>
      <p class="kbd" style="margin-top:10px">${state.i+1} of ${ITEMS.length} · A accept · R reject · S skip</p>
    </div>`;
  $('#accept').onclick = () => decide(1);
  $('#reject').onclick = () => decide(0);
  $('#skip').onclick = () => { state.i = nextIndex(state.i+1); save(); render(); };
}

function decide(v) {
  const it = ITEMS[state.i];
  const note = $('#note').value.trim();
  const critical = $('#critical').checked;
  if (v === 0 && !note) { alert('Add a short reason for the rejection.'); return; }
  state.decisions[it.id] = {v, note, critical};
  state.i = nextIndex(state.i+1);
  save(); render();
}

$('#reset').onclick = e => { e.preventDefault(); if(!confirm('Clear saved progress?')) return;
  state={rater:'',decisions:{},i:0}; localStorage.removeItem(KEY); location.reload(); };
$('#start').onclick = () => { const r=$('#rid').value.trim(); if(!r){alert('Enter a reviewer ID first.');return;}
  state.rater=r; state.i=nextIndex(0); save(); $('#setup').style.display='none'; render(); };

$('#export').onclick = () => {
  const rows=[['response_id','question_id','rater_id','source','acceptable','correctness','groundedness','completeness','relevance','notes']];
  for (const it of ITEMS) {
    const d = state.decisions[it.id]; if (!d) continue;
    const note = (d.critical ? '[CRITICAL] ' : '') + (d.note||'');
    rows.push([it.id, it.qid, state.rater, 'human', d.v, '', '', '', '', note]);
  }
  const csv = rows.map(r=>r.map(v=>/[",\\n]/.test(v)?'"'+String(v).replace(/"/g,'""')+'"':v).join(',')).join('\\n');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
  a.download='labels_'+(state.rater||'rater').replace(/[^A-Za-z0-9_-]/g,'_')+'.csv';
  a.click();
};

document.addEventListener('keydown', e => {
  if (['INPUT','TEXTAREA'].includes(document.activeElement.tagName)) return;
  if ($('#setup').style.display !== 'none') return;
  const k=e.key.toLowerCase();
  if(k==='a'){e.preventDefault();decide(1);} if(k==='r'){e.preventDefault();decide(0);}
  if(k==='s'){e.preventDefault();$('#skip').click();}
});
if (state.rater) { $('#rid').value = state.rater; $('#setup').style.display='none'; }
render();
</script></body></html>
"""


def main() -> None:
    import argparse, hashlib
    ap = argparse.ArgumentParser()
    ap.add_argument("--share", type=float, default=SHARE)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    packet = [json.loads(line) for line in (RUN / "human_review_packet.jsonl").read_text().splitlines() if line]
    features = {row["response_id"]: row
                for row in csv.DictReader(open(RUN / "features.csv", encoding="utf-8"))}
    picked = sample(packet, args.share, args.seed)

    items = []
    for r in picked:
        items.append({
            "id": r["response_id"], "qid": r["question_id"],
            "cat": features.get(r["response_id"], {}).get("category", ""),
            "q": r["query"], "a": r["answer"],
            # Full passage text. Truncating here would hide the sentence an
            # answer is built on and turn "supported" into "not visible".
            "ctx": [{"doc": p.get("doc_id", p.get("chunk_id", "")), "text": p.get("text", "")}
                    for p in r.get("retrieved_passages", [])],
        })

    build = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()[:8]
    OUT.write_text(PAGE.replace("__ITEMS__", json.dumps(items, ensure_ascii=False)).replace("__BUILD__", build),
                   encoding="utf-8")
    print(f"wrote {OUT}  ({OUT.stat().st_size/1024:.0f} KB, {len(items)} answers,"
          f" {len({i['qid'] for i in items})} questions, share {args.share})")


if __name__ == "__main__":
    main()
