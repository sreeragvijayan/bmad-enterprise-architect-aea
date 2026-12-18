#!/usr/bin/env python3
"""aea_explorer: a self-contained, offline HTML explorer for the aea architecture model (v2.3).

`render_explorer(model, pack, ...)`, behind `aea_model.py explore`, turns the model into one HTML file that opens in any
browser with no network: inline CSS, vanilla JavaScript and the model data embedded as JSON. It has four views:

  model       every element, filtered by layer, type, gap, trust zone, TIME disposition, sunset state, personal or
              sensitive data, and a text search
  processes   the L1-L5 process tree (aea_process), baseline or target
  impact      pick an element to see what it reaches downstream, upstream or both, hop by hop, with the trust zone
              crossings on the way and the sensitive data reached (across a zone boundary or not)
  governance  the ADRs with their status, what they govern, the Principles and Constraints they depart from, the state of
              the dispensation they rely on and any review due; the Principles, Constraints and dispensations themselves

The impact walk runs in the browser over the embedded relationships, following each one by the shared dependency
direction contract (each relationship row carries its `provider` end from aea_impact.dependency_ends: downstream runs
provider to dependent, upstream the reverse), as aea_impact.analyze_impact does (without its process and ADR
co-mentions). `explorer_reach` is the same walk in Python,
so tests can hold the two to the same rules. TIME and sunset come from aea_decision, so the explorer agrees with
`decision-pack`; nothing here adds a finding to `check`.

Safety: the data is serialised with `<`, `>`, `&`, U+2028 and U+2029 escaped, inside a `type="application/json"` block
read with JSON.parse; the script writes model text with `textContent` only; a Content-Security-Policy forbids every
network request. Every function is pure (no printing, exiting, writing or changing its input) and deterministic: the
same model and `today` give the same bytes. `core` is the aea_model namespace, bound once by `bind`, so this module
never imports aea_model. Standard library only.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections import deque
from html import escape as html_escape
from pathlib import Path

core = None  # the aea_model namespace, set by bind()


class _Namespace:
    """Attribute access to a module's globals, read at call time so names defined after `bind` resolve."""

    def __init__(self, names: dict):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name) from None


def bind(namespace) -> None:
    """Hands this module the aea_model helpers it uses: its globals() (read live) or any namespace object."""
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


def _sibling(name: str):
    """A sibling module (aea_impact, aea_process, aea_adr or aea_decision): from the bound namespace, else already
    loaded, else loaded from beside this file under its own name, as aea_model loads it."""
    if core is not None:
        module = getattr(core, name, None)
        if module is not None:
            return module
    path = str(Path(__file__).resolve().parent / f"{name}.py")
    if name in sys.modules and getattr(sys.modules[name], "__file__", None) == path:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


EXPLORER_SCHEMA = "aea-explorer/1"
EXPLORER_VIEWS = ("model", "processes", "impact", "governance")
EXPLORER_DIRECTIONS = ("both", "downstream", "upstream")
DEFAULT_TITLE = "Architecture explorer"
SUNSET_STATES = ("past", "within-horizon", "future")
REACH_CLASSES = ("direct", "indirect", "potential", "unknown")  # best first, as aea_impact.IMPACT_CLASSIFICATIONS


# ---------------------------------------------------------------- data


def _natural(value) -> tuple:
    return _sibling("aea_impact").natural_key(value)


def _str(value):
    return None if value in (None, "") else str(value)


def _error(message: str) -> dict:
    return {"ok": False, "error": message}


def _element_row(eid: str, el: dict, pack, time_row, sunset_row) -> dict:
    impact = _sibling("aea_impact")
    kind = el.get("type")
    if core is not None and pack is not None and hasattr(core, "archimate_type"):
        kind = core.archimate_type(el, pack) or kind
    classification = impact.data_classification(el)
    return {"id": eid, "name": _str(el.get("name")), "type": _str(el.get("type")), "archimate_type": _str(kind),
            "layer": _str(el.get("_layer") or el.get("layer")), "gap": _str(el.get("gap")), "trust_zone": impact.trust_zone(el),
            "pii": impact.is_pii(el), "data_classification": classification,
            "sensitive": impact.is_pii(el) or classification in impact.SENSITIVE_CLASSIFICATIONS,
            "is_data": impact._is_data_type(el, pack), "unverified": el.get("evidence") == "unknown",
            "time": {"disposition": time_row["disposition"], "rule": time_row["rule"]} if time_row else None,
            "sunset": {"date": sunset_row["sunset"], "state": sunset_row["state"]} if sunset_row else None,
            "file": _str(el.get("_file"))}


def _relationship_rows(model, strong) -> list[dict]:
    impact = _sibling("aea_impact")
    relationships = impact._field(model, "relationships")
    rows = []
    for r in relationships if isinstance(relationships, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("source"), str) or not isinstance(r.get("target"), str):
            continue
        if r["source"] == r["target"]:
            continue
        kind = str(r.get("type") or "")
        provider = "source" if impact.dependency_ends(r)[0] == r["source"] else "target"
        rows.append({"source": r["source"], "target": r["target"], "type": kind, "strong": kind in strong,
                     "unverified": r.get("evidence") == "unknown", "provider": provider})
    return sorted(rows, key=lambda r: (_natural(r["source"]), r["type"], _natural(r["target"]), r["unverified"]))


def _governance(model, elements: dict, today, horizon_days: int) -> tuple[list, list, list, list]:
    """(ADR rows, review flags, Principles and Constraints, dispensations), each naturally sorted."""
    adr, decision, impact = _sibling("aea_adr"), _sibling("aea_decision"), _sibling("aea_impact")
    records = [a for a in adr.adrs_of(model) if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"].strip()]
    view = decision.governance_view(model, [a["id"] for a in records], today, None, horizon_days)
    reviews = [{"adr": f.get("adr_id"), "trigger": f.get("trigger"), "message": f.get("message")} for f in view["review_required"]]
    naming: dict[str, set] = {}
    departing: dict[str, set] = {}
    for record in records:
        for field, into in (("principles", naming), ("conflicts_with", naming), ("conflicts_with", departing)):
            for pid in adr._as_ids(record.get(field)) or []:
                into.setdefault(pid, set()).add(record["id"])
    principles = []
    for eid in sorted(elements, key=_natural):
        el = elements[eid]
        if isinstance(el, dict) and el.get("type") in adr.PRINCIPLE_TYPES:
            principles.append({"id": eid, "type": el["type"], "name": _str(el.get("name")),
                               "code": _str(impact.element_property(el, "code")),
                               "adrs": sorted(naming.get(eid, ()), key=_natural), "departed_by": sorted(departing.get(eid, ()), key=_natural)})
    cited_by: dict[str, set] = {}
    for row in view["adrs"]:
        for did in (row["dispensation"] or {}).get("cited") or []:
            cited_by.setdefault(did, set()).add(row["id"])
    known = {d for d in adr.dispensation_labels(elements) if d in elements} | set(cited_by)
    dispensations = []
    for did in sorted(known, key=_natural):
        el = elements.get(did)
        if not isinstance(el, dict):
            continue
        state, expires = adr._dispensation_state(el, today)
        if state == "active" and expires is not None and (expires - today).days <= horizon_days:
            state = "expiring"
        dispensations.append({"id": did, "name": _str(el.get("name")), "state": state,
                              "expires": expires.isoformat() if expires else None, "cited_by": sorted(cited_by.get(did, ()), key=_natural)})
    return view["adrs"], reviews, principles, dispensations


def build_explorer_data(model, pack=None, *, today=None, horizon_days: int = 90, max_depth: int = 3, scope=None) -> dict:
    """{ok: True, data} with the `aea-explorer/1` data the page embeds, or {ok: False, error} for a bad `today`,
    `horizon_days` or `max_depth`. `scope` is None or {"initiative": id}."""
    impact, process, adr, decision = (_sibling(n) for n in ("aea_impact", "aea_process", "aea_adr", "aea_decision"))
    if decision._bad_horizon(horizon_days):
        return _error(f"horizon_days must be a whole number of 0 or more, not {horizon_days!r}")
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1:
        return _error(f"max_depth must be a whole number of 1 or more, not {max_depth!r}")
    try:
        today = adr.resolve_today(today)
    except ValueError as exc:
        return _error(str(exc))
    elements = impact._elements(model)
    ids = sorted((e for e in elements if isinstance(elements[e], dict)), key=_natural)
    time_rows = {r["id"]: r for r in decision.time_flags(model, pack, ids)}
    sunset_rows = {r["id"]: r for r in decision.sunset_flags(elements, ids, today, horizon_days)}
    rows = [_element_row(eid, elements[eid], pack, time_rows.get(eid), sunset_rows.get(eid)) for eid in ids]
    strong = list(impact.STRONG_RELATIONSHIPS)
    relationships = _relationship_rows(model, set(strong))
    adrs, reviews, principles, dispensations = _governance(model, elements, today, horizon_days)
    processes = {state: process.build_process_tree(model, state) for state in process.PROCESS_STATES}
    processes["summary"] = process.summarize_process_states(model)

    def facet(key):
        return sorted({r[key] for r in rows if r[key] is not None}, key=_natural)

    version = core.module_version() if core is not None and hasattr(core, "module_version") else None
    data = {"schema": EXPLORER_SCHEMA, "module_version": version, "as_of": today.isoformat(), "horizon_days": horizon_days,
            "max_depth": max_depth, "scope": dict(scope) if scope else None,
            "facets": {"layers": facet("layer"), "types": facet("type"), "gaps": facet("gap"), "zones": facet("trust_zone"),
                       "time": sorted({r["time"]["disposition"] for r in rows if r["time"]}, key=_natural),
                       "sunset_states": list(SUNSET_STATES)},
            "elements": rows, "relationships": relationships, "strong_types": strong, "processes": processes,
            "adrs": adrs, "reviews": reviews, "principles": principles, "dispensations": dispensations,
            "counts": {"elements": len(rows), "relationships": len(relationships), "processes": processes["summary"]["total"],
                       "adrs": len(adrs), "principles": len(principles), "dispensations": len(dispensations)}}
    return {"ok": True, "data": data}


# ---------------------------------------------------------------- the walk (the Python twin of the page's script)


def explorer_reach(data: dict, start: str, direction: str = "both", max_depth: int = 3) -> dict:
    """What `start` reaches over the embedded relationships, by the rules the page's script applies (and
    aea_impact.analyze_impact applies to relationships): {ok, start, direction, max_depth, reached: {direct, indirect,
    potential, unknown}, crossings, sensitive}; or {ok: False, error}."""
    if direction not in EXPLORER_DIRECTIONS:
        return _error(f"direction must be one of {', '.join(EXPLORER_DIRECTIONS)}, not {direction!r}")
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1:
        return _error(f"max_depth must be a whole number of 1 or more, not {max_depth!r}")
    elements = {e["id"]: e for e in data["elements"]}
    if start not in elements:
        return _error(f"{start!r} is not an element of the model")
    strong = set(data["strong_types"])
    adjacency: dict[str, list] = {}
    for r in data["relationships"]:
        provider, dependent = (r["source"], r["target"]) if r.get("provider", "source") == "source" else (r["target"], r["source"])
        if direction in ("both", "downstream"):
            adjacency.setdefault(provider, []).append((dependent, r, "downstream"))
        if direction in ("both", "upstream"):
            adjacency.setdefault(dependent, []).append((provider, r, "upstream"))
    for pairs in adjacency.values():
        pairs.sort(key=lambda p: (_natural(p[0]), p[1]["type"], p[2]))

    def rank(rec):
        return (REACH_CLASSES.index(rec["classification"]), rec["hop"],
                [(_natural(s["from"]), _natural(s["to"]), s["relationship_type"]) for s in rec["path"]])

    best, crossings = {}, {}

    def offer(rec):
        if rec["id"] != start and (rec["id"] not in best or rank(rec) < rank(best[rec["id"]])):
            best[rec["id"]] = rec

    seen, queue = {(start, False)}, deque([(start, False, 0, (), False)])
    while queue:
        node, weak, hop, path, unverified = queue.popleft()
        if hop >= max_depth:
            continue
        for other, rel, edge in adjacency.get(node, []):
            step = {"from": node, "to": other, "relationship_type": rel["type"], "direction": edge}
            next_path, next_hop, next_unverified = path + (step,), hop + 1, unverified or rel["unverified"]
            if other not in elements:
                offer({"id": other, "classification": "unknown", "hop": next_hop, "path": list(next_path), "unverified": True})
                continue
            a, b = elements[node]["trust_zone"], elements[other]["trust_zone"]
            if a and b and a != b:
                key = (node, other, rel["type"])
                if key not in crossings or next_hop < crossings[key]["hop"]:
                    crossings[key] = {"from_id": node, "to_id": other, "from_zone": a, "to_zone": b, "relationship_type": rel["type"], "hop": next_hop}
            next_weak = weak or rel["type"] not in strong
            cls = "potential" if next_weak else ("direct" if next_hop == 1 else "indirect")
            offer({"id": other, "classification": cls, "hop": next_hop, "path": list(next_path),
                   "unverified": elements[other]["unverified"] or next_unverified})
            if (other, next_weak) not in seen:
                seen.add((other, next_weak))
                queue.append((other, next_weak, next_hop, next_path, next_unverified))
    reached = {c: [] for c in REACH_CLASSES}
    for rec in best.values():
        reached[rec["classification"]].append(rec)
    for bucket in reached.values():
        bucket.sort(key=lambda r: (r["hop"], _natural(r["id"])))
    crossing_keys = set(crossings)
    sensitive = []
    for eid in sorted(({start} | set(best)) & set(elements), key=_natural):
        if elements[eid]["sensitive"]:
            path = best[eid]["path"] if eid in best else []
            sensitive.append({"id": eid, "hop": best[eid]["hop"] if eid in best else 0,
                              "crosses_zone": any((s["from"], s["to"], s["relationship_type"]) in crossing_keys for s in path)})
    sensitive.sort(key=lambda r: (r["hop"], _natural(r["id"])))
    return {"ok": True, "start": start, "direction": direction, "max_depth": max_depth, "reached": reached,
            "crossings": sorted(crossings.values(), key=lambda c: (c["hop"], _natural(c["from_id"]), _natural(c["to_id"]), c["relationship_type"])),
            "sensitive": sensitive}


# ---------------------------------------------------------------- the page


def embed_json(data) -> str:
    """`data` as compact JSON that is safe inside <script type="application/json">: `<`, `>` and `&` (so no `</script>`
    or `<!--`), U+2028 and U+2029 written as \\u escapes. JSON.parse reads back exactly the same values."""
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    for raw, escaped in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e"), (" ", "\\u2028"), (" ", "\\u2029")):
        text = text.replace(raw, escaped)
    return text


CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"
FOOTER = ("A browsing aid generated from the model; the review board decides. TOGAF® and ArchiMate® are registered trademarks "
          "of The Open Group; aea is an independent project not affiliated with The Open Group.")
_STYLE = (
    "body{margin:0;font:14px/1.45 'Segoe UI','Helvetica Neue',Arial,sans-serif;color:#1f2933;background:#f5f7fa}"
    "header,main,footer{max-width:1400px;margin:0 auto;padding:12px 24px}h1{margin:6px 0;font-size:22px}h2{font-size:17px;margin:14px 0 8px}"
    ".meta,.muted{color:#52606d;font-size:13px}nav{display:flex;gap:6px;flex-wrap:wrap}"
    "nav button{border:1px solid #bcccdc;background:#fff;border-radius:6px;padding:6px 12px;cursor:pointer}nav button.on{background:#334e68;color:#fff}"
    "section{background:#fff;border:1px solid #d9e2ec;border-radius:10px;padding:14px 18px;margin:12px 0}section[hidden]{display:none}"
    ".bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}select,input{padding:4px 6px;border:1px solid #bcccdc;border-radius:5px}"
    "table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e4e7eb;padding:4px 8px;text-align:left;vertical-align:top}"
    "tbody tr.pick{cursor:pointer}tbody tr.pick:hover{background:#f0f4f8}"
    ".b{display:inline-block;border-radius:9px;padding:0 7px;margin:0 3px 0 0;font-size:12px;background:#e4e7eb}"
    ".b.err{background:#facdcd;color:#8a041a}.b.warn{background:#ffe8a3;color:#7c5e10}.b.ok{background:#c6f7e2;color:#05606e}.b.info{background:#dceefb;color:#0b4f8a}"
    ".cols{display:flex;gap:12px;overflow-x:auto}.col{min-width:200px;flex:0 0 auto}.col h3{font-size:14px;margin:4px 0}"
    ".node{border:1px solid #d9e2ec;border-radius:7px;padding:5px 8px;margin:0 0 6px;cursor:pointer;background:#fff}"
    ".node.start{border-color:#334e68;background:#f0f4f8}.node.hot{border-color:#cf1124;background:#fff5f5}"
    "details{margin-left:16px}details>summary{cursor:pointer}ul{margin:4px 0 8px 18px;padding:0}"
    "@media print{nav,.bar{display:none}section[hidden]{display:block}}")
_SCRIPT = r"""(function(){"use strict";
var D=JSON.parse(document.getElementById("aea-data").textContent),byId={};D.elements.forEach(function(e){byId[e.id]=e;});
var STRONG={};D.strong_types.forEach(function(t){STRONG[t]=true;});var CLS=["direct","indirect","potential","unknown"];
function el(tag,cls,text){var n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined&&text!==null)n.textContent=String(text);return n;}
function add(p){for(var i=1;i<arguments.length;i++){if(arguments[i])p.appendChild(arguments[i]);}return p;}
function clear(n){while(n.firstChild)n.removeChild(n.firstChild);}
function badge(text,kind){return el("span","b"+(kind?" "+kind:""),text);}
function tok(s){return String(s==null?"":s).split(/(\d+)/).filter(function(p){return p!=="";});}
function nat(a,b){var x=tok(a),y=tok(b),i,p,q,dp,dq;for(i=0;i<Math.min(x.length,y.length);i++){p=x[i];q=y[i];dp=/^\d+$/.test(p);dq=/^\d+$/.test(q);
if(dp&&dq){if(+p!==+q)return +p<+q?-1:1;}else if(dp!==dq){return dp?-1:1;}else{p=p.toLowerCase();q=q.toLowerCase();if(p!==q)return p<q?-1:1;}}
if(x.length!==y.length)return x.length<y.length?-1:1;a=String(a==null?"":a);b=String(b==null?"":b);return a<b?-1:a>b?1:0;}
function cmpStr(a,b){return a<b?-1:a>b?1:0;}
function label(id){var e=byId[id];return e&&e.name?e.name+" ("+id+")":id;}
function option(sel,value,text){var o=el("option",null,text);o.value=value;sel.appendChild(o);return o;}
function select(values,all){var s=el("select");option(s,"",all);values.forEach(function(v){option(s,v,v);});return s;}
// ---- tabs
var tabs=document.querySelectorAll("nav button");function show(view){Array.prototype.forEach.call(tabs,function(b){b.className=b.getAttribute("data-view")===view?"on":"";});
Array.prototype.forEach.call(document.querySelectorAll("main section"),function(s){s.hidden=s.id!=="v-"+view;});}
Array.prototype.forEach.call(tabs,function(b){b.addEventListener("click",function(){show(b.getAttribute("data-view"));});});
// ---- model browser
(function(){var root=document.getElementById("v-model"),f=D.facets,bar=add(el("div","bar")),out=el("div");
var q=el("input");q.type="search";q.placeholder="Search id or name";var sel={layer:select(f.layers,"Any layer"),type:select(f.types,"Any type"),gap:select(f.gaps,"Any gap"),
trust_zone:select(f.zones,"Any trust zone"),time:select(f.time,"Any TIME"),sunset:select(f.sunset_states,"Any sunset")};
var pii=el("input");pii.type="checkbox";var lab=add(el("label"),pii,document.createTextNode(" personal or sensitive data only"));
add(bar,q,sel.layer,sel.type,sel.gap,sel.trust_zone,sel.time,sel.sunset,lab);add(root,bar,out);
function keep(e){var t=q.value.trim().toLowerCase();if(t&&(e.id+" "+(e.name||"")).toLowerCase().indexOf(t)<0)return false;
var k;for(k in {layer:1,type:1,gap:1,trust_zone:1}){if(sel[k].value&&e[k]!==sel[k].value)return false;}
if(sel.time.value&&!(e.time&&e.time.disposition===sel.time.value))return false;if(sel.sunset.value&&!(e.sunset&&e.sunset.state===sel.sunset.value))return false;
return !pii.checked||e.sensitive;}
function draw(){clear(out);var rows=D.elements.filter(keep);add(out,el("p","muted",rows.length+" of "+D.elements.length+" elements"));if(!rows.length)return;
var t=el("table"),h=add(el("tr"));["Id","Name","Type","Layer","Gap","Trust zone","Data","TIME","Sunset"].forEach(function(c){h.appendChild(el("th",null,c));});
var body=el("tbody");rows.forEach(function(e){var r=el("tr","pick");r.title="Open in the impact view";var data=el("td");
if(e.pii)data.appendChild(badge("PII","err"));if(e.data_classification)data.appendChild(badge(e.data_classification,e.sensitive?"warn":""));
var sun=el("td");if(e.sunset)sun.appendChild(badge(e.sunset.date+" "+e.sunset.state,e.sunset.state==="past"?"err":e.sunset.state==="within-horizon"?"warn":""));
add(r,el("td",null,e.id),el("td",null,e.name),el("td",null,e.type),el("td",null,e.layer),el("td",null,e.gap),el("td",null,e.trust_zone),data,
el("td",null,e.time?e.time.disposition+" ("+e.time.rule+")":""),sun);r.addEventListener("click",function(){openImpact(e.id);});body.appendChild(r);});
add(out,add(t,add(el("thead"),h),body));}
[q,pii].concat(Object.keys(sel).map(function(k){return sel[k];})).forEach(function(c){c.addEventListener("input",draw);c.addEventListener("change",draw);});draw();})();
// ---- processes
(function(){var root=document.getElementById("v-processes"),s=el("select"),out=el("div");option(s,"baseline","Baseline");option(s,"target","Target");
add(root,add(el("div","bar"),s),out);
function node(n){var d=el("details");d.open=n.level==="L1";var sm=add(el("summary"),el("strong",null,n.id),document.createTextNode(" "+n.level+" "+(n.name||"")));
if(n.orphan)sm.appendChild(badge("no parent here","warn"));d.appendChild(sm);if(n.owner)d.appendChild(el("div","muted","Owner: "+n.owner));
var ul=el("ul");["capabilities","applications","data_objects"].forEach(function(k){(n[k]||[]).forEach(function(id){var li=el("li","pick",k.replace("_"," ")+": "+label(id));
li.style.cursor="pointer";li.addEventListener("click",function(){openImpact(id);});ul.appendChild(li);});});if(ul.firstChild)d.appendChild(ul);
n.children.forEach(function(c){d.appendChild(node(c));});return d;}
function draw(){clear(out);var tree=D.processes[s.value];add(out,el("p","muted",tree.count+" "+s.value+" process(es)"));
if(!tree.roots.length){out.appendChild(el("p",null,"The model records no "+s.value+" processes."));return;}tree.roots.forEach(function(r){out.appendChild(node(r));});}
s.addEventListener("change",draw);draw();})();
// ---- impact
function reach(start,direction,depth){var adj={},best={},cross={},seen={},queue=[[start,false,0,[],false]];
D.relationships.forEach(function(r){var pv=r.provider==="target"?r.target:r.source,dp=r.provider==="target"?r.source:r.target;
if(direction!=="upstream")(adj[pv]=adj[pv]||[]).push([dp,r,"downstream"]);
if(direction!=="downstream")(adj[dp]=adj[dp]||[]).push([pv,r,"upstream"]);});
Object.keys(adj).forEach(function(k){adj[k].sort(function(a,b){return nat(a[0],b[0])||cmpStr(a[1].type,b[1].type)||cmpStr(a[2],b[2]);});});
function rank(a,b){var d=CLS.indexOf(a.classification)-CLS.indexOf(b.classification)||a.hop-b.hop;if(d)return d;
for(var i=0;i<Math.min(a.path.length,b.path.length);i++){d=nat(a.path[i].from,b.path[i].from)||nat(a.path[i].to,b.path[i].to)||cmpStr(a.path[i].relationship_type,b.path[i].relationship_type);if(d)return d;}
return a.path.length-b.path.length;}
function offer(r){if(r.id!==start&&(!best[r.id]||rank(r,best[r.id])<0))best[r.id]=r;}
seen[start+"\u0000false"]=true;while(queue.length){var it=queue.shift(),node=it[0],weak=it[1],hop=it[2],path=it[3],unv=it[4];if(hop>=depth)continue;
(adj[node]||[]).forEach(function(p){var other=p[0],rel=p[1],step={from:node,to:other,relationship_type:rel.type,direction:p[2]},np=path.concat([step]),nh=hop+1,nu=unv||rel.unverified;
if(!byId[other]){offer({id:other,classification:"unknown",hop:nh,path:np,unverified:true});return;}
var a=byId[node].trust_zone,b=byId[other].trust_zone,key=node+"\u0000"+other+"\u0000"+rel.type;
if(a&&b&&a!==b&&(!cross[key]||nh<cross[key].hop))cross[key]={from_id:node,to_id:other,from_zone:a,to_zone:b,relationship_type:rel.type,hop:nh};
var nw=weak||!STRONG[rel.type];offer({id:other,classification:nw?"potential":nh===1?"direct":"indirect",hop:nh,path:np,unverified:byId[other].unverified||nu});
if(!seen[other+"\u0000"+nw]){seen[other+"\u0000"+nw]=true;queue.push([other,nw,nh,np,nu]);}});}
var crossings=Object.keys(cross).map(function(k){return cross[k];}).sort(function(a,b){return a.hop-b.hop||nat(a.from_id,b.from_id)||nat(a.to_id,b.to_id)||cmpStr(a.relationship_type,b.relationship_type);});
var ck={};crossings.forEach(function(c){ck[c.from_id+"\u0000"+c.to_id+"\u0000"+c.relationship_type]=true;});
var sens=[start].concat(Object.keys(best)).filter(function(id){return byId[id]&&byId[id].sensitive;}).map(function(id){var r=best[id],p=r?r.path:[];
return {id:id,hop:r?r.hop:0,crosses_zone:p.some(function(s){return ck[s.from+"\u0000"+s.to+"\u0000"+s.relationship_type];})};}).sort(function(a,b){return a.hop-b.hop||nat(a.id,b.id);});
return {records:Object.keys(best).map(function(k){return best[k];}).sort(function(a,b){return a.hop-b.hop||nat(a.id,b.id);}),crossings:crossings,sensitive:sens};}
var impactRoot=document.getElementById("v-impact"),pick=el("select"),dir=el("select"),depth=el("input"),impactOut=el("div");
D.elements.forEach(function(e){option(pick,e.id,label(e.id));});["both","downstream","upstream"].forEach(function(d){option(dir,d,d);});
depth.type="number";depth.min="1";depth.max="10";depth.value=String(D.max_depth);
add(impactRoot,add(el("div","bar"),pick,dir,add(el("label",null,"max depth "),depth)),impactOut);
function drawImpact(){clear(impactOut);if(!pick.value){impactOut.appendChild(el("p",null,"The model has no elements."));return;}
var start=pick.value,r=reach(start,dir.value,Math.max(1,parseInt(depth.value,10)||1)),hot={},cols={},hops=[0];
r.sensitive.forEach(function(s){if(s.crosses_zone)hot[s.id]=true;});cols[0]=[{id:start,classification:"start",unverified:byId[start].unverified}];
r.records.forEach(function(x){if(!cols[x.hop]){cols[x.hop]=[];hops.push(x.hop);}cols[x.hop].push(x);});
var wrap=el("div","cols");hops.forEach(function(h){var c=add(el("div","col"),el("h3",null,h?"Hop "+h:"Selected"));cols[h].forEach(function(x){
var n=el("div","node"+(h?"":" start")+(hot[x.id]?" hot":""),label(x.id));n.appendChild(document.createElement("br"));n.appendChild(badge(x.classification,x.classification==="unknown"?"warn":"info"));
if(x.unverified)n.appendChild(badge("unverified","warn"));if(byId[x.id]&&byId[x.id].sensitive)n.appendChild(badge("sensitive data",hot[x.id]?"err":"warn"));
if(x.path&&x.path.length){var last=x.path[x.path.length-1];n.title="via "+last.from+" "+last.relationship_type+" ("+last.direction+")";}
if(byId[x.id])n.addEventListener("click",function(){openImpact(x.id);});c.appendChild(n);});wrap.appendChild(c);});
add(impactOut,el("p","muted",r.records.length+" element(s) reached; "+r.crossings.length+" trust zone crossing(s); "+r.sensitive.length+" sensitive data element(s)"),wrap);
impactOut.appendChild(el("h2",null,"Trust zone crossings"));var ul=el("ul");r.crossings.forEach(function(c){ul.appendChild(el("li",null,"hop "+c.hop+": "+c.from_id+" ("+c.from_zone+") to "+c.to_id+" ("+c.to_zone+") over "+c.relationship_type));});
impactOut.appendChild(ul.firstChild?ul:el("p","muted","None."));impactOut.appendChild(el("h2",null,"Sensitive data reached"));ul=el("ul");
r.sensitive.forEach(function(s){var li=el("li",null,label(s.id)+", hop "+s.hop+" ");if(s.crosses_zone)li.appendChild(badge("reached across a trust zone boundary","err"));ul.appendChild(li);});
impactOut.appendChild(ul.firstChild?ul:el("p","muted","None."));}
function openImpact(id){if(!byId[id])return;pick.value=id;show("impact");drawImpact();}
[pick,dir,depth].forEach(function(c){c.addEventListener("change",drawImpact);});drawImpact();
// ---- governance
(function(){var root=document.getElementById("v-governance");root.appendChild(el("h2",null,"Architecture decisions"));
if(!D.adrs.length){root.appendChild(el("p",null,"The model records no ADRs."));}else{var t=el("table"),h=el("tr"),b=el("tbody");
["ADR","Status","Governs","Departs from","Dispensation","Flags"].forEach(function(c){h.appendChild(el("th",null,c));});
D.adrs.forEach(function(a){var d=a.dispensation,dc=el("td"),fl=el("td");if(d){dc.appendChild(badge(d.label+": "+d.state+(d.expires?" ("+d.expires+")":""),d.state==="active"?"ok":d.state==="expiring"?"warn":"err"));}
if(a.departs_without_cover)fl.appendChild(badge("departure without cover","err"));if(a.review_required)fl.appendChild(badge("review due","warn"));
add(b,add(el("tr"),el("td",null,a.id+" "+(a.title||"")),el("td",null,a.status),el("td",null,a.governs.join(", ")),el("td",null,a.conflicts_with.join(", ")),dc,fl));});
add(root,add(t,add(el("thead"),h),b));}
if(D.reviews.length){root.appendChild(el("h2",null,"Reviews due"));var ru=el("ul");D.reviews.forEach(function(r){ru.appendChild(el("li",null,r.message));});root.appendChild(ru);}
root.appendChild(el("h2",null,"Principles and constraints"));if(!D.principles.length){root.appendChild(el("p",null,"The model records no Principles or Constraints."));}
else{var pu=el("ul");D.principles.forEach(function(p){var li=el("li",null,p.id+" "+(p.name||"")+" ("+p.type+(p.code?", "+p.code:"")+")"+(p.adrs.length?"; named by "+p.adrs.join(", "):""));
if(p.departed_by.length)li.appendChild(badge("departed from by "+p.departed_by.join(", "),"warn"));pu.appendChild(li);});root.appendChild(pu);}
root.appendChild(el("h2",null,"Dispensations"));if(!D.dispensations.length){root.appendChild(el("p",null,"The model records no dispensations."));}
else{var du=el("ul");D.dispensations.forEach(function(d){var li=el("li",null,d.id+" "+(d.name||"")+" ");li.appendChild(badge(d.state+(d.expires?" "+d.expires:""),d.state==="active"?"ok":d.state==="expiring"?"warn":"err"));
if(d.cited_by.length)li.appendChild(document.createTextNode(" cited by "+d.cited_by.join(", ")));du.appendChild(li);});root.appendChild(du);}})();
show("model");})();
"""


def explorer_html(data: dict, title: str = DEFAULT_TITLE) -> str:
    """The whole page for `aea-explorer/1` data: the same bytes for the same data and title."""
    counts = data["counts"]
    scope = data.get("scope") or {}
    meta = (f"Generated by aea_model.py explore from model/*.yaml as of {data['as_of']}; horizon {data['horizon_days']} days. "
            f"{counts['elements']} elements, {counts['relationships']} relationships, {counts['processes']} processes, "
            f"{counts['adrs']} ADRs. Edit the YAML, not this file.")
    tabs = "".join(f'<button type="button" data-view="{v}">{label}</button>'
                   for v, label in zip(EXPLORER_VIEWS, ("Model", "Processes", "Impact", "Governance")))
    sections = "".join(f'<section id="v-{v}"></section>' for v in EXPLORER_VIEWS)
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{CSP}\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{html_escape(title)}</title><style>{_STYLE}</style></head><body>"
            f"<header><h1>{html_escape(title)}</h1><p class=\"meta\">{html_escape(meta)}</p>"
            + (f"<p class=\"meta\">Scope: initiative {html_escape(str(scope.get('initiative')))}</p>" if scope.get("initiative") else "")
            + f"<nav>{tabs}</nav></header><main>{sections}</main>"
            f"<footer><p class=\"muted\">{html_escape(FOOTER)}</p></footer>"
            f"<script type=\"application/json\" id=\"aea-data\">{embed_json(data)}</script>"
            f"<script>{_SCRIPT}</script></body></html>\n")


def render_explorer(model, pack=None, *, today=None, horizon_days: int = 90, max_depth: int = 3, scope=None,
                    title: str = DEFAULT_TITLE) -> dict:
    """{ok: True, html, as_of, counts} for the explorer page, or {ok: False, error}."""
    built = build_explorer_data(model, pack, today=today, horizon_days=horizon_days, max_depth=max_depth, scope=scope)
    if not built["ok"]:
        return built
    data = built["data"]
    return {"ok": True, "html": explorer_html(data, title or DEFAULT_TITLE), "as_of": data["as_of"], "counts": dict(data["counts"])}
