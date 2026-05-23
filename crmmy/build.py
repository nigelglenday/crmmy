#!/usr/bin/env python3
"""crmmy build: markdown records -> state.json + dashboard.html.

Reads <root>/deals/*.md and <root>/contacts/*.md, validates frontmatter against
the Pydantic schema (models.py), reconciles deal<->contact links both ways,
computes due-for-touch, writes <root>/state.json, and renders a self-contained
<root>/dashboard.html.

Usage:
    python -m crmmy.build [root]        # root defaults to current directory
    python crmmy/build.py example
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import yaml
from pydantic import ValidationError

try:
    from .models import (CLOSED_STAGES, STAGE_LABEL, STAGE_ORDER, Contact, Deal)
except ImportError:  # run as a plain script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from models import (CLOSED_STAGES, STAGE_LABEL, STAGE_ORDER, Contact, Deal)

TODAY = date.today()


def split_frontmatter(text: str):
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    return (yaml.safe_load(parts[1]) or {}), parts[2].lstrip("\n")


def load(dir_path: Path, model, kind: str):
    records, bodies, errors = {}, {}, []
    if not dir_path.is_dir():
        return records, bodies, errors
    for path in sorted(dir_path.glob("*.md")):
        slug = path.stem
        fm, body = split_frontmatter(path.read_text())
        fm["slug"] = slug
        try:
            records[slug] = model(**fm)
            bodies[slug] = body.strip()
        except ValidationError as e:
            errors.append((f"{kind}/{slug}.md", e))
    return records, bodies, errors


def days_between(d):
    return None if d is None else (TODAY - d).days


def touch_flags(nt):
    if nt is None:
        return {"overdue": False, "due_soon": False, "days_until_touch": None}
    delta = (nt - TODAY).days
    return {"overdue": delta < 0, "due_soon": 0 <= delta <= 7, "days_until_touch": delta}


def build(root: Path) -> int:
    deals_dir, contacts_dir = root / "deals", root / "contacts"
    cfg_path = root / "crmmy.config.yaml"
    title = "crmmy"
    if cfg_path.exists():
        title = (yaml.safe_load(cfg_path.read_text()) or {}).get("title", title)

    deals, deal_bodies, e1 = load(deals_dir, Deal, "deals")
    contacts, contact_bodies, e2 = load(contacts_dir, Contact, "contacts")

    if e1 + e2:
        print("BUILD FAILED — schema validation errors:\n")
        for name, err in e1 + e2:
            print(f"  {name}:")
            for line in str(err).splitlines():
                print(f"    {line}")
            print()
        return 1

    # reconcile deal <-> contact links both ways
    for slug, d in deals.items():
        for c_slug in set(d.contacts) | ({d.champion} if d.champion else set()):
            if c_slug in contacts and slug not in contacts[c_slug].deals:
                contacts[c_slug].deals.append(slug)
    for slug, c in contacts.items():
        for d_slug in c.deals:
            if d_slug in deals and slug not in deals[d_slug].contacts:
                deals[d_slug].contacts.append(slug)

    dangling = []
    for slug, d in deals.items():
        for c_slug in set(d.contacts) | ({d.champion} if d.champion else set()):
            if c_slug not in contacts:
                dangling.append(f"deal '{slug}' -> missing contact '{c_slug}'")
    for slug, c in contacts.items():
        for d_slug in c.deals:
            if d_slug not in deals:
                dangling.append(f"contact '{slug}' -> missing deal '{d_slug}'")

    def deal_row(slug, d):
        row = d.model_dump(mode="json")
        row.update(touch_flags(d.next_touch))
        row["days_since_contact"] = days_between(d.last_contact)
        row["notes"] = deal_bodies.get(slug, "")
        row["link_resolved"] = resolve_link(d.link, root) if d.link else None
        return row

    def contact_row(slug, c):
        row = c.model_dump(mode="json")
        row.update(touch_flags(c.next_touch))
        row["days_since_contact"] = days_between(c.last_contact)
        row["notes"] = contact_bodies.get(slug, "")
        return row

    deals_out = {s: deal_row(s, d) for s, d in deals.items()}
    contacts_out = {s: contact_row(s, c) for s, c in contacts.items()}

    stage_counts, status_counts = {}, {}
    for d in deals_out.values():
        stage_counts[d["stage"]] = stage_counts.get(d["stage"], 0) + 1
    for c in contacts_out.values():
        status_counts[c["status"]] = status_counts.get(c["status"], 0) + 1
    open_overdue = [d for d in deals_out.values() if d["overdue"] and d["stage"] not in CLOSED_STAGES]
    open_due_soon = [d for d in deals_out.values() if d["due_soon"] and d["stage"] not in CLOSED_STAGES]

    state = {
        "title": title,
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "today": TODAY.isoformat(),
        "summary": {"n_deals": len(deals_out), "n_contacts": len(contacts_out),
                    "stage_counts": stage_counts, "status_counts": status_counts,
                    "n_overdue": len(open_overdue), "n_due_soon": len(open_due_soon)},
        "deals": deals_out, "contacts": contacts_out, "dangling_refs": dangling,
    }

    (root / "state.json").write_text(json.dumps(state, indent=2))
    (root / "dashboard.html").write_text(render(state))

    print(f"OK  {len(deals_out)} deals, {len(contacts_out)} contacts")
    print(f"    overdue (open): {len(open_overdue)}   due this week: {len(open_due_soon)}")
    if dangling:
        print(f"\nWARNING — {len(dangling)} dangling reference(s):")
        for w in dangling:
            print(f"    {w}")
    print(f"\n    -> {root/'state.json'}\n    -> {root/'dashboard.html'}")
    return 0


def resolve_link(link: str, root: Path) -> str:
    if link.startswith(("http://", "https://", "file://")):
        return link
    p = Path(link)
    if not p.is_absolute():
        p = (root / link).resolve()
    return "file://" + str(p)


def render(state: dict) -> str:
    payload = json.dumps(state)
    stage_order = json.dumps(STAGE_ORDER)
    stage_label = json.dumps(STAGE_LABEL)
    closed = json.dumps(sorted(CLOSED_STAGES))
    return TEMPLATE.replace("/*PAYLOAD*/", payload) \
                   .replace("/*STAGE_ORDER*/", stage_order) \
                   .replace("/*STAGE_LABEL*/", stage_label) \
                   .replace("/*CLOSED*/", closed)


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>crmmy</title>
<style>
  :root{--accent:#0B5394;--ink:#1a1a1a;--gray:#666;--line:#e4e4e7;--bg:#fafafa;--red:#c0392b;--amber:#b9770e;}
  *{box-sizing:border-box}
  body{font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;color:var(--ink);margin:0;background:var(--bg)}
  header{padding:18px 28px;border-bottom:2px solid var(--accent);background:#fff;display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
  header h1{font-size:18px;margin:0}header h1 b{color:var(--accent)}
  header .meta{color:var(--gray);font-size:12px}
  .wrap{padding:22px 28px;max-width:1200px}
  h2{font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--gray);margin:28px 0 10px}
  .counts{color:var(--gray);font-size:12px;font-weight:400;text-transform:none;letter-spacing:0}
  .touch{display:grid;grid-template-columns:1fr 1fr;gap:18px}
  .panel{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px}
  .panel.overdue{border-left:4px solid var(--red)}.panel.soon{border-left:4px solid var(--amber)}
  .panel h3{margin:0 0 8px;font-size:13px}.panel .ot{color:var(--red)}.panel .st{color:var(--amber)}
  ul.touchlist{list-style:none;margin:0;padding:0}
  ul.touchlist li{padding:5px 0;border-top:1px solid var(--line);display:flex;justify-content:space-between;gap:10px}
  ul.touchlist li:first-child{border-top:none}
  .board{display:flex;gap:14px;overflow-x:auto;padding-bottom:6px}
  .col{min-width:240px;flex:1}.col h4{font-size:12px;margin:0 0 8px;color:var(--accent);border-bottom:1px solid var(--line);padding-bottom:5px}
  .card{background:#fff;border:1px solid var(--line);border-radius:7px;padding:10px 12px;margin-bottom:9px}
  .card .co{font-weight:600}.card .sub{color:var(--gray);font-size:12px;margin-top:2px}
  .card .na{font-size:12px;margin-top:6px}.card .row{font-size:11px;color:var(--gray);margin-top:6px;display:flex;justify-content:space-between}
  .pill{display:inline-block;font-size:10px;padding:1px 7px;border-radius:10px;background:#eef2f7;color:var(--accent)}
  .pill.od{background:#fdecea;color:var(--red)}.pill.ds{background:#fcf3e3;color:var(--amber)}
  a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
  table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:8px;overflow:hidden}
  th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);font-size:13px}
  th{background:#f3f4f6;cursor:pointer;user-select:none;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--gray)}
  tr:last-child td{border-bottom:none}
  #q{padding:7px 10px;border:1px solid var(--line);border-radius:6px;width:240px;font-size:13px}
</style></head>
<body>
<header><h1 id="title">crm<b>my</b></h1><span class="meta" id="meta"></span></header>
<div class="wrap">
  <h2>Due for touch <span class="counts" id="touchcounts"></span></h2>
  <div class="touch">
    <div class="panel overdue"><h3 class="ot">Overdue</h3><ul class="touchlist" id="overdue"></ul></div>
    <div class="panel soon"><h3 class="st">Due this week</h3><ul class="touchlist" id="soon"></ul></div>
  </div>
  <h2>Pipeline <span class="counts" id="stagecounts"></span></h2>
  <div class="board" id="board"></div>
  <h2>Contacts <span class="counts" id="contactcounts"></span> &nbsp; <input id="q" placeholder="filter contacts..."></h2>
  <table id="ctable"><thead><tr>
    <th data-k="name">Name</th><th data-k="company">Company</th><th data-k="status">Status</th>
    <th data-k="last_contact">Last contact</th><th data-k="next_touch">Next touch</th><th data-k="days_until_touch">Days</th>
  </tr></thead><tbody></tbody></table>
</div>
<script>
const STATE=/*PAYLOAD*/, STAGE_ORDER=/*STAGE_ORDER*/, STAGE_LABEL=/*STAGE_LABEL*/, CLOSED=/*CLOSED*/;
const fmt=d=>d||"—";
if(STATE.title){document.getElementById("title").textContent=STATE.title;document.title=STATE.title;}
document.getElementById("meta").textContent="today "+STATE.today+"  ·  generated "+STATE.generated.replace("T"," ").replace("+00:00"," UTC");
const deals=Object.values(STATE.deals);
const isOpen=d=>!CLOSED.includes(d.stage);
const overdue=deals.filter(d=>d.overdue&&isOpen(d)).sort((a,b)=>a.days_until_touch-b.days_until_touch);
const soon=deals.filter(d=>d.due_soon&&isOpen(d)).sort((a,b)=>a.days_until_touch-b.days_until_touch);
const li=(d,k)=>{const days=k==="od"?(-d.days_until_touch)+"d overdue":"in "+d.days_until_touch+"d";const link=d.link_resolved||"#";return `<li><a href="${link}">${d.company}</a><span class="pill ${k}">${days}</span></li>`;};
document.getElementById("overdue").innerHTML=overdue.map(d=>li(d,"od")).join("")||"<li>None</li>";
document.getElementById("soon").innerHTML=soon.map(d=>li(d,"ds")).join("")||"<li>None</li>";
document.getElementById("touchcounts").textContent=`${overdue.length} overdue · ${soon.length} this week`;
const byStage={};STAGE_ORDER.forEach(s=>byStage[s]=[]);deals.forEach(d=>{(byStage[d.stage]=byStage[d.stage]||[]).push(d);});
let board="";STAGE_ORDER.forEach(s=>{const list=byStage[s]||[];if(!list.length)return;
  board+=`<div class="col"><h4>${STAGE_LABEL[s]||s} (${list.length})</h4>`;
  list.forEach(d=>{const link=d.link_resolved||"#";
    const contacts=(d.contacts||[]).map(c=>`${STATE.contacts[c]?.name||c}`).join(", ");
    const flag=d.overdue&&isOpen(d)?`<span class="pill od">overdue</span>`:d.due_soon&&isOpen(d)?`<span class="pill ds">soon</span>`:"";
    board+=`<div class="card"><div class="co"><a href="${link}">${d.company}</a> ${flag}</div>
      <div class="sub">${d.status||""} ${d.value?("· "+d.value):""}</div>
      ${d.next_action?`<div class="na">▸ ${d.next_action}</div>`:""}
      <div class="row"><span>last ${fmt(d.last_contact)}</span><span>next ${fmt(d.next_touch)}</span></div>
      ${contacts?`<div class="row"><span>${contacts}</span></div>`:""}</div>`;});
  board+=`</div>`;});
document.getElementById("board").innerHTML=board;
document.getElementById("stagecounts").textContent=STAGE_ORDER.filter(s=>(byStage[s]||[]).length).map(s=>`${STAGE_LABEL[s]||s}: ${byStage[s].length}`).join("  ·  ");
const contacts=Object.values(STATE.contacts);
document.getElementById("contactcounts").textContent=contacts.length+" total";
let sortK="next_touch",dir=1;
function rows(){const q=document.getElementById("q").value.toLowerCase();
  let r=contacts.filter(c=>!q||(c.name+" "+(c.company||"")+" "+(c.status||"")).toLowerCase().includes(q));
  r.sort((a,b)=>{let x=a[sortK],y=b[sortK];if(x==null)return 1;if(y==null)return -1;return (x>y?1:x<y?-1:0)*dir;});
  document.querySelector("#ctable tbody").innerHTML=r.map(c=>{
    const od=c.overdue?`<span class="pill od">${-c.days_until_touch}d</span>`:c.due_soon?`<span class="pill ds">${c.days_until_touch}d</span>`:(c.days_until_touch==null?"":c.days_until_touch+"d");
    return `<tr><td>${c.name}</td><td>${c.company||""}</td><td><span class="pill">${c.status}</span></td><td>${fmt(c.last_contact)}</td><td>${fmt(c.next_touch)}</td><td>${od}</td></tr>`;}).join("");}
document.querySelectorAll("#ctable th").forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(k===sortK)dir*=-1;else{sortK=k;dir=1;}rows();});
document.getElementById("q").oninput=rows;rows();
</script></body></html>
"""


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    root = Path(argv[0]).resolve() if argv else Path.cwd()
    return build(root)


if __name__ == "__main__":
    raise SystemExit(main())
