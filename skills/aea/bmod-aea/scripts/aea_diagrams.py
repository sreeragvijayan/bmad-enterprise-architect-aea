#!/usr/bin/env python3
"""aea_diagrams: phase-appropriate visual diagrams of the aea architecture model.

`aea_model.py render` loads this file from beside itself and writes, for each diagram the model holds the
elements for, Mermaid source (`views/diagrams/<slug>.mmd`) and a self-contained SVG picture
(`views/diagrams/<slug>.svg`), plus `views/diagrams.md` (every picture with its Mermaid source) and
`views/diagrams.html` (one browser page, no scripts or network). Standard library only.

    Preliminary and Phase A   motivation line of sight; scope and context
    Phase B                   capability heat map (maturity gap, owner); value stream flow
    Phase C                   application integration flow
    Phase D                   deployment and trust zones
    Phases B to D             operating model transition: a four-tier interaction model (channels, value streams and processes,
                              capabilities, enablers) with baseline-to-target change on every element
    Phases E and F            transition plateaus; migration roadmap (a Gantt chart when Work Packages carry dates)
    Phases G and H            governance and drift

Labels are display names; ids appear only as tooltips. `core` is the aea_model namespace (its helper
functions and constants), passed in so this module never imports aea_model and stays testable on its own.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from html import escape as html_escape
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

INK, MUTED, PANEL, PANEL_EDGE = "#1f2933", "#52606d", "#f5f7fa", "#d9e2ec"
LAYER_STYLE = {  # fill, stroke per model layer
    "motivation": ("#efe3fb", "#8e5cc4"),
    "strategy": ("#fbe9cf", "#c27c1e"),
    "business": ("#fff7c7", "#b89400"),
    "application": ("#dbeefc", "#2f80c2"),
    "technology": ("#dcf3d4", "#4a9a35"),
    "implementation": ("#fde3e6", "#c25566"),
    "other": ("#eceff3", "#7b8794"),
}
HEAT = {  # maturity gap band -> legend label, fill, stroke
    "unrated": ("Maturity not rated", "#eef0f3", "#9aa5b1"),
    "0": ("At or above target maturity", "#d3f0dc", "#2f9e5b"),
    "1": ("Maturity gap of 1 level", "#fff0b3", "#c9a400"),
    "2": ("Maturity gap of 2 levels", "#ffd8a8", "#e0782b"),
    "3": ("Maturity gap of 3 or more levels", "#f9c0c0", "#c43c3c"),
}
GAP_STYLE = {
    "new": ("New", "#d3f0dc", "#2f9e5b"),
    "enhanced": ("Enhanced", "#dbeefc", "#2f80c2"),
    "unchanged": ("Unchanged", "#eef0f3", "#9aa5b1"),
    "eliminated": ("Eliminated", "#f9d6d6", "#c43c3c"),
}
GAP_RANK = {"new": 0, "enhanced": 1, "unchanged": 2, "eliminated": 3}
EDGE_STYLE = {  # relationship type -> stroke colour, dash pattern
    "realization": ("#52606d", "6 3"), "influence": ("#8e5cc4", "2 3"), "flow": ("#2f80c2", "7 4"),
    "triggering": ("#2f80c2", ""), "serving": ("#52606d", ""), "access": ("#52606d", "1 3"),
    "assignment": ("#52606d", ""), "composition": ("#52606d", ""), "aggregation": ("#52606d", ""),
    "specialization": ("#52606d", ""), "association": ("#9aa5b1", ""),
}
DASHED = {"realization", "influence", "flow", "access"}
ZONE_KEYS = ("trust_zone", "zone", "security_zone", "network_zone")
START_KEYS, END_KEYS, DATE_KEYS = ("start", "start_date", "begin"), ("end", "end_date", "finish", "due"), ("date", "due", "on")
MAX_HELD = 14  # elements listed per Plateau before "+N more"
LIST_ROWS = 8  # cards per governance column before the list continues in the next one
HEAT_COLUMNS = 6  # top-level capabilities per row of the heat map
MARGIN, COL_W, COL_GAP, PAD = 20, 220, 64, 12
ZONE_HEAD_CHARS, ZONE_HEAD_LINES = 26, 4  # trust zone headings: about 7.5px a bold 13px character in a 220px column


# ---------------------------------------------------------------- shapes


@dataclass
class Node:
    key: str
    title: str
    lines: list[str] = field(default_factory=list)
    style: tuple[str, str] = ("#ffffff", "#7b8794")
    dashed: bool = False
    badge: str | None = None
    indent: int = 0
    tooltip: str = ""


@dataclass
class Column:
    heading: str
    nodes: list[Node]
    note: str = ""
    head_chars: int = 30  # heading characters per line
    head_lines: int = 2  # heading lines before an ellipsis; the full heading stays in the tooltip


@dataclass
class Edge:
    source: str
    target: str
    kind: str = "association"
    label: str = ""


@dataclass
class Board:
    """Columns of node cards, optionally linked by edges: the layout most diagrams share."""
    columns: list[Column]
    edges: list[Edge] = field(default_factory=list)
    heading: str = ""
    chevrons: bool = False  # column headings drawn as a left-to-right sequence
    reorder: bool = True  # reorder nodes within columns to shorten edges


@dataclass
class Part:
    width: int
    height: int
    body: str


@dataclass
class Diagram:
    slug: str
    title: str
    phase: str
    summary: str
    mermaid: str
    svg: str


# ---------------------------------------------------------------- text


def wrap(text: str, chars: int, max_lines: int | None = None) -> list[str]:
    """Greedy word wrap at `chars`; long words are split; past `max_lines` the last line ends in an ellipsis."""
    chars = max(chars, 4)
    lines, current = [], ""
    for word in str(text).split():
        while len(word) > chars:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:chars - 1] + "-")
            word = word[chars - 1:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= chars:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:chars - 1].rstrip() + "…"
    return lines or [""]


def clip(text: str, chars: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= chars else text[:chars - 1].rstrip() + "…"


def x(text) -> str:
    return xml_escape(str(text), {'"': "&quot;"})


def mtext(text) -> str:
    """Text safe inside a quoted Mermaid label."""
    text = " ".join(str(text).split())
    return text.replace("#", "#35;").replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;").replace("|", "#124;")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# ---------------------------------------------------------------- model access


class Context:
    """The loaded model and rule pack, with the aea_model helpers the builders use."""

    def __init__(self, model, pack, core):
        self.model, self.pack, self.core = model, pack, core
        self.el = model.elements
        self.kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
        self.rels = [r for r in model.relationships if r.get("source") in self.el and r.get("target") in self.el]
        self.owned = core.owners(model, pack)

    def name(self, eid: str) -> str:
        el = self.el.get(eid) or {}
        return el.get("name") or eid.replace("-", " ").capitalize()

    def of(self, *kinds) -> list[str]:
        return sorted((e for e in self.el if self.kind[e] in kinds), key=lambda e: (self.name(e), e))

    def gap(self, eid: str):
        return self.el[eid].get("gap")

    def attrs(self, item: dict) -> dict:
        return self.core.attributes_of(item)

    def attribute_lines(self, eid: str, limit: int = 2) -> list[str]:
        return [clip(p, 60) for p in self.core.attribute_parts(self.el[eid])[:limit]]

    def owner_line(self, eid: str) -> str:
        owners = self.owned.get(eid) or []
        if owners:
            return "owner: " + ", ".join(self.name(o) for o in owners)
        owner = self.attrs(self.el[eid]).get("owner")
        return f"owner: {self.core.attribute_value(owner)}" if owner else "no owner"

    def layer_style(self, eid: str) -> tuple[str, str]:
        return LAYER_STYLE.get(self.el[eid].get("_layer"), LAYER_STYLE["other"])

    def node(self, eid: str, lines: list[str] | None = None, style=None, indent: int = 0) -> Node:
        el = self.el[eid]
        gap = self.gap(eid)
        if lines is None:
            lines = [el.get("type", "")] + self.attribute_lines(eid)
        return Node(eid, self.name(eid), [l for l in lines if l], style or self.layer_style(eid), gap == "eliminated", gap if gap in ("new", "enhanced", "eliminated") else None, indent, f"{self.name(eid)} ({el.get('type', '')}, id {eid})")

    def linked(self, eid: str, kinds: tuple | None = None, relationships: tuple | None = None) -> list[str]:
        """Elements one relationship away, either direction, of any (or the given) ArchiMate® element types."""
        found = []
        for rel in self.rels:
            if relationships and rel["type"] not in relationships:
                continue
            for near, far in ((rel["source"], rel["target"]), (rel["target"], rel["source"])):
                if near == eid and far != eid and (kinds is None or self.kind[far] in kinds):
                    found.append(far)
        return sorted(set(found), key=lambda e: (self.name(e), e))

    def edges_among(self, keys, relationships: tuple | None = None) -> list[Edge]:
        keys, edges, seen = set(keys), [], set()
        for rel in self.rels:
            if rel["source"] in keys and rel["target"] in keys and rel["source"] != rel["target"] and (relationships is None or rel["type"] in relationships):
                if self.core.plans_change(self.model, self.pack, rel) and not (self.kind[rel["source"]] in self.core.IMPLEMENTATION_TYPES and self.kind[rel["target"]] in self.core.IMPLEMENTATION_TYPES):
                    continue
                key = (rel["source"], rel["target"], rel["type"])
                if key not in seen:
                    seen.add(key)
                    edges.append(Edge(rel["source"], rel["target"], rel["type"], self.edge_label(rel)))
        return edges

    def edge_label(self, rel: dict) -> str:
        parts = [rel["label"]] if rel.get("label") else []
        if rel.get("access"):
            parts.append(rel["access"])
        parts += self.core.attribute_parts(rel)[:1]
        return clip("; ".join(parts), 40)


def number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value)) if value is not None else None
    return float(match.group()) if match else None


def heat_band(ctx: Context, eid: str) -> str:
    values = ctx.attrs(ctx.el[eid])
    baseline, target = number(values.get("baseline_maturity")), number(values.get("target_maturity"))
    if baseline is None or target is None:
        return "unrated"
    gap = target - baseline
    return "0" if gap <= 0 else "1" if gap <= 1 else "2" if gap <= 2 else "3"


def maturity_line(ctx: Context, eid: str) -> str:
    values = ctx.attrs(ctx.el[eid])
    if "baseline_maturity" in values and "target_maturity" in values:
        v = ctx.core.attribute_value
        return f"maturity {v(values['baseline_maturity'])} → {v(values['target_maturity'])}"
    return "maturity not rated"


def as_date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def first_date(values: dict, keys: tuple):
    for key in keys:
        if as_date(values.get(key)) is not None:
            return as_date(values[key])
    return None


# ---------------------------------------------------------------- SVG


def arrange(board: Board) -> list[list[Node]]:
    """Node order per column: as given, or by barycentre of linked nodes in other columns (a few sweeps)."""
    cols = [list(c.nodes) for c in board.columns]
    if not board.reorder or not board.edges or len(cols) < 2:
        return cols
    where = {n.key: i for i, c in enumerate(cols) for n in c}
    neighbours = defaultdict(set)
    for e in board.edges:
        if e.source in where and e.target in where:
            neighbours[e.source].add(e.target)
            neighbours[e.target].add(e.source)
    for sweep in range(4):
        for i in (range(1, len(cols)) if sweep % 2 == 0 else range(len(cols) - 2, -1, -1)):
            index = {n.key: j for c in cols for j, n in enumerate(c)}

            def centre(pair, i=i, index=index):
                j, node = pair
                ref = [index[m] for m in neighbours[node.key] if where[m] != i]
                return (sum(ref) / len(ref) if ref else j, j)

            cols[i] = [n for _, n in sorted(enumerate(cols[i]), key=centre)]
    return cols


def markers(uid: str) -> str:
    out = []
    for colour in sorted({c for c, _ in EDGE_STYLE.values()}):
        out.append(f'<marker id="{uid}-arr-{colour[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                   f'<path d="M0,0 L10,5 L0,10 z" fill="{colour}"/></marker>')
    return "".join(out)


def node_svg(node: Node, x0: int, y0: int, w: int, title_lines: list[str], sub_lines: list[str], h: int) -> str:
    fill, stroke = node.style
    dash = ' stroke-dasharray="5 3"' if node.dashed else ""
    out = [f'<g><title>{x(node.tooltip or node.title)}</title>',
           f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.4"{dash}/>']
    y = y0 + 18
    for line in title_lines:
        out.append(f'<text class="t" x="{x0 + 8}" y="{y}">{x(line)}</text>')
        y += 15
    for line in sub_lines:
        out.append(f'<text class="s" x="{x0 + 8}" y="{y}">{x(line)}</text>')
        y += 13
    if node.badge:
        bw = 12 + int(len(node.badge) * 6.2)
        out.append(f'<rect x="{x0 + w - bw - 6}" y="{y0 - 8}" width="{bw}" height="16" rx="8" fill="#ffffff" stroke="{stroke}"/>'
                   f'<text class="b" x="{x0 + w - 6 - bw // 2}" y="{y0 + 4}" text-anchor="middle">{x(node.badge)}</text>')
    out.append("</g>")
    return "".join(out)


def board_part(board: Board, uid: str) -> Part:
    cols = arrange(board)
    n = len(cols)
    gap = COL_GAP + (50 if any(e.label for e in board.edges) else 0)  # room for edge labels between columns
    title_h = 26 if board.heading else 0
    heads = [wrap(c.heading, c.head_chars, c.head_lines) if c.heading else [] for c in board.columns]
    notes = [wrap(c.note, 36, 3) if c.note else [] for c in board.columns]
    head_h = 12 + 16 * max([len(h) for h in heads] + [0]) + 13 * max([len(t) for t in notes] + [0]) + (8 if any(heads) or any(notes) else 0)
    placed, cards, heights = {}, [], []
    for i, column in enumerate(cols):
        cx = i * (COL_W + gap)
        y = title_h + head_h + 8
        for node in column:
            w = COL_W - 2 * PAD - node.indent * 14
            nx = cx + PAD + node.indent * 14
            title_lines = wrap(node.title, int((w - 16) / 7.0), 3)
            sub_lines = [s for line in node.lines for s in wrap(line, int((w - 16) / 6.0), 2)]
            h = 12 + 15 * len(title_lines) + 13 * len(sub_lines) + 4
            placed.setdefault(node.key, (i, nx, y, w, h))
            cards.append(node_svg(node, nx, y, w, title_lines, sub_lines, h))
            y += h + 12
        if not column:
            cards.append(f'<text class="s i" x="{cx + COL_W // 2}" y="{y + 14}" text-anchor="middle">none</text>')
            y += 24
        heights.append(y)
    height = max(heights + [title_h + head_h + 30]) + 4
    width = max(n * COL_W + (n - 1) * gap, COL_W)
    out = []
    if board.heading:
        out.append(f'<text class="h" x="0" y="17">{x(board.heading)}</text>')
    for i, column in enumerate(board.columns):
        cx = i * (COL_W + gap)
        out.append(f'<rect x="{cx}" y="{title_h}" width="{COL_W}" height="{height - title_h}" rx="8" fill="{PANEL}" stroke="{PANEL_EDGE}"/>')
        if board.chevrons and heads[i]:
            top, bottom, mid = title_h + 4, title_h + 8 + 16 * len(heads[i]), title_h + 6 + 8 * len(heads[i])
            notch = cx + 12 if i else cx + 4
            out.append(f'<polygon points="{cx + 4},{top} {cx + COL_W - 10},{top} {cx + COL_W + 8},{mid} {cx + COL_W - 10},{bottom} {cx + 4},{bottom} {notch},{mid}" fill="#334e68"/>')
            cls = "hc"
        else:
            cls = "h"
        y = title_h + 20
        clipped = bool(heads[i]) and heads[i][-1].endswith("…")
        for line in heads[i]:
            tip = f"<title>{x(column.heading)}</title>" if clipped else ""
            out.append(f'<text class="{cls}" x="{cx + COL_W // 2}" y="{y}" text-anchor="middle">{tip}{x(line)}</text>')
            y += 16
        y += 4 if board.chevrons and heads[i] else 0
        for line in notes[i]:
            out.append(f'<text class="s i" x="{cx + COL_W // 2}" y="{y}" text-anchor="middle">{x(line)}</text>')
            y += 13
    labels, stacked = [], Counter()
    for e in board.edges:
        if e.source not in placed or e.target not in placed:
            continue
        (cs, sx, sy, sw, sh), (ct, tx, ty, tw, th) = placed[e.source], placed[e.target]
        y1, y2 = sy + sh // 2, ty + th // 2
        if cs < ct:
            x1, x2 = sx + sw, tx
            bend = max(30, (x2 - x1) // 2)
            d = f"M{x1},{y1} C{x1 + bend},{y1} {x2 - bend},{y2} {x2},{y2}"
        elif cs > ct:
            x1, x2 = sx, tx + tw
            bend = max(30, (x1 - x2) // 2)
            d = f"M{x1},{y1} C{x1 - bend},{y1} {x2 + bend},{y2} {x2},{y2}"
        else:
            x1, x2 = sx + sw, tx + tw
            bulge = max(x1, x2) + 26 + min(abs(y2 - y1) // 8, 20)
            d = f"M{x1},{y1} C{bulge},{y1} {bulge},{y2} {x2},{y2}"
        colour, dash = EDGE_STYLE.get(e.kind, EDGE_STYLE["association"])
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="1.3"{dash_attr} marker-end="url(#{uid}-arr-{colour[1:]})"><title>{x(e.kind)}</title></path>')
        if e.label:  # in the gutter beside the source, where the edge still runs level; stacked per source and side
            side = 0 if cs < ct else 1 if cs > ct else 2
            lx = x1 + gap // 2 if side == 0 else x1 - gap // 2 if side == 1 else bulge
            ly = (y1 - 4 if side < 2 else (y1 + y2) // 2) - 11 * stacked[(e.source, side)]
            stacked[(e.source, side)] += 1
            labels.append(f'<text class="e" x="{lx}" y="{ly}" text-anchor="middle"><title>{x(e.label)}</title>{x(clip(e.label, 20))}</text>')
    return Part(width, height, "".join(out + cards + labels))


def tiles_part(tiles: list[tuple[str, str, str]]) -> Part:
    """KPI tiles: (value, label, accent colour)."""
    w, h, gap = 168, 86, 12
    out = []
    for i, (value, label, accent) in enumerate(tiles):
        tx = i * (w + gap)
        out.append(f'<rect x="{tx}" y="0" width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="{PANEL_EDGE}"/>'
                   f'<rect x="{tx}" y="0" width="6" height="{h}" rx="3" fill="{accent}"/>'
                   f'<text class="k" x="{tx + 18}" y="34">{x(value)}</text>')
        for j, line in enumerate(wrap(label, 25, 3)):
            out.append(f'<text class="s" x="{tx + 18}" y="{52 + 13 * j}">{x(line)}</text>')
    return Part(len(tiles) * (w + gap) - gap, h, "".join(out))


def svg_document(uid: str, title: str, subtitle: str, parts: list[Part], legend: list[tuple]) -> str:
    """One self-contained SVG: title, subtitle, the parts stacked, and a legend of (label, fill, stroke, dashed);
    a fill of "line" draws a relationship sample, its `dashed` the dash pattern."""
    content = max([p.width for p in parts] + [600])
    width = content + 2 * MARGIN
    sub = wrap(subtitle, int(content / 6.3)) if subtitle else []
    y = MARGIN + 18
    body = [f'<text class="T" x="{MARGIN}" y="{y}">{x(title)}</text>']
    for line in sub:
        y += 17
        body.append(f'<text class="s" x="{MARGIN}" y="{y}">{x(line)}</text>')
    y += 22
    for part in parts:
        body.append(f'<g transform="translate({MARGIN},{y})">{part.body}</g>')
        y += part.height + 26
    if legend:
        lx = 0
        for label, fill, stroke, dashed in legend:
            item = 26 + int(len(label) * 6.2) + 18
            if lx and lx + item > content:
                lx, y = 0, y + 22
            if fill == "line":  # a relationship: a line sample in its colour and dash
                dash = f' stroke-dasharray="{dashed}"' if dashed else ""
                body.append(f'<line x1="{MARGIN + lx}" y1="{y - 4}" x2="{MARGIN + lx + 16}" y2="{y - 4}" stroke="{stroke}" stroke-width="2"{dash}/>')
            else:
                dash = ' stroke-dasharray="4 2"' if dashed else ""
                body.append(f'<rect x="{MARGIN + lx}" y="{y - 11}" width="16" height="14" rx="3" fill="{fill}" stroke="{stroke}"{dash}/>')
            body.append(f'<text class="s" x="{MARGIN + lx + 22}" y="{y}">{x(label)}</text>')
            lx += item
        y += 14
    height = y + MARGIN
    style = (f"text{{font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif;fill:{INK}}}"
             f".T{{font-size:18px;font-weight:700}}.h{{font-size:13px;font-weight:700}}.hc{{font-size:12px;font-weight:700;fill:#ffffff}}"
             f".t{{font-size:12px;font-weight:600}}.s{{font-size:11px;fill:{MUTED}}}.i{{font-style:italic}}.b{{font-size:10px;font-weight:600}}"
             f".k{{font-size:24px;font-weight:700}}.e{{font-size:10px;fill:{MUTED};paint-order:stroke;stroke:#ffffff;stroke-width:3px}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="{uid}-title {uid}-desc">'
            f'<title id="{uid}-title">{x(title)}</title><desc id="{uid}-desc">{x(subtitle)}</desc>'
            f'<defs><style>{style}</style>{markers(uid)}</defs>'
            f'<rect width="{width}" height="{height}" fill="#ffffff"/>' + "".join(body) + "</svg>")


# ---------------------------------------------------------------- Mermaid


class MermaidIds:
    """Mermaid node ids from element ids; an element placed twice gets a suffixed second id."""

    def __init__(self):
        self.used, self.first = Counter(), {}

    def place(self, key: str) -> str:
        base = "n_" + re.sub(r"[^A-Za-z0-9]", "_", key)
        self.used[base] += 1
        mid = base if self.used[base] == 1 else f"{base}_{self.used[base]}"
        self.first.setdefault(key, mid)
        return mid


def node_label(node: Node) -> str:
    title = mtext(node.title) + (f" ({mtext(node.badge)})" if node.badge else "")
    return "<br/>".join([title] + [mtext(line) for line in node.lines])


def mermaid_boards(boards: list[Board], direction: str = "LR") -> str:
    lines, ids, classes, group = [f"flowchart {direction}"], MermaidIds(), {}, 0
    for b, board in enumerate(boards):
        indent = "    "
        if board.heading and len(boards) > 1:
            lines += [f'    subgraph b{b}["{mtext(board.heading)}"]', "        direction LR"]
            indent = "        "
        for column in board.columns:
            group += 1
            lines += [f'{indent}subgraph g{group}["{mtext(column.heading) or " "}"]', f"{indent}    direction TB"]
            for node in column.nodes:
                mid = ids.place(node.key)
                lines.append(f'{indent}    {mid}["{node_label(node)}"]')
                classes.setdefault((node.style, node.dashed), []).append(mid)
            if not column.nodes:
                lines.append(f'{indent}    empty{group}["none"]')
            lines.append(f"{indent}end")
        if board.heading and len(boards) > 1:
            lines.append("    end")
        for e in board.edges:
            s, t = ids.first.get(e.source), ids.first.get(e.target)
            if s and t:
                arrow = "-.->" if e.kind in DASHED else "-->"
                lines.append(f"    {s} {arrow}{'|' + mtext(e.label) + '|' if e.label else ''} {t}")
    lines += mermaid_classes(classes)
    return "\n".join(lines)


def text_on(fill: str) -> str:
    """Ink or white, whichever reads on `fill` (#rrggbb)."""
    r, g, b = (int(fill[i:i + 2], 16) for i in (1, 3, 5))
    return INK if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "#ffffff"


def mermaid_classes(classes: dict) -> list[str]:
    out = []
    for i, (((fill, stroke), dashed), members) in enumerate(classes.items()):
        out.append(f"    classDef c{i} fill:{fill},stroke:{stroke},color:{text_on(fill)}" + (",stroke-dasharray:5 3" if dashed else ""))
        out.append(f"    class {','.join(members)} c{i}")
    return out


def legend_for_layers(ctx: Context, keys) -> list[tuple[str, str, str, bool]]:
    used = sorted({ctx.el[k].get("_layer") for k in keys if k in ctx.el} & set(LAYER_STYLE), key=list(LAYER_STYLE).index)
    return [(f"{layer.capitalize()} layer", *LAYER_STYLE[layer], False) for layer in used]


def legend_for_edges(edges: list[Edge]) -> list[tuple[str, str, str, bool]]:
    kinds = sorted({e.kind for e in edges})
    return [(kind, "line", *EDGE_STYLE.get(kind, EDGE_STYLE["association"])) for kind in kinds]


def board_diagram(slug, title, phase, summary, boards: list[Board], legend, extra_parts=()) -> Diagram:
    parts = list(extra_parts) + [board_part(b, slug) for b in boards]
    return Diagram(slug, title, phase, summary, mermaid_boards(boards), svg_document(slug, title, summary, parts, legend))


# ---------------------------------------------------------------- Preliminary and Phase A


def build_motivation(ctx: Context) -> Diagram | None:
    spec = [("Stakeholders", ("Stakeholder",)), ("Drivers and assessments", ("Driver", "Assessment")), ("Goals", ("Goal",)),
            ("Objectives", ("Outcome",)), ("Principles", ("Principle",))]
    columns = [(heading, ctx.of(*kinds)) for heading, kinds in spec]
    motivation = [e for _, ids in columns for e in ids]
    if not motivation:
        return None
    caps = sorted({c for m in motivation for c in ctx.linked(m, ("Capability",))}, key=lambda e: (ctx.name(e), e))
    if not caps:
        parents = ctx.core.capability_parents(ctx.model, ctx.pack)
        caps = [c for c in ctx.of("Capability") if c not in parents]
    columns.append(("Capabilities", caps))
    nodes = lambda ids: [ctx.node(e, [ctx.el[e].get("type", "")] + ([ctx.owner_line(e)] if ctx.kind[e] == "Capability" else []) + ctx.attribute_lines(e, 1)) for e in ids]
    keys = motivation + caps
    board = Board([Column(h, nodes(ids)) for h, ids in columns if ids], ctx.edges_among(keys))
    summary = "Line of sight from stakeholders and drivers through goals and objectives to the capabilities that realize them."
    return board_diagram("motivation-line-of-sight", "Motivation line of sight", "Preliminary and Phase A", summary, [board],
                         legend_for_layers(ctx, keys) + legend_for_edges(board.edges))


def build_scope(ctx: Context) -> Diagram | None:
    cap_parents = ctx.core.capability_parents(ctx.model, ctx.pack)
    vs_parents = ctx.core.value_stream_parents(ctx.model, ctx.pack)
    caps = [c for c in ctx.of("Capability") if c not in cap_parents]
    streams = [v for v in ctx.of("Value Stream") if v not in vs_parents]
    if not caps and not streams:
        return None
    columns = [("Stakeholders", ctx.of("Stakeholder")), ("Capabilities in scope", caps), ("Value streams", streams),
               ("Organization units", [e for e in ctx.of("Business Actor") if ctx.el[e].get("type") == "Organization Unit"]),
               ("Locations", ctx.of("Location")), ("Constraints", ctx.of("Constraint"))]
    keys = [e for _, ids in columns for e in ids]

    def lines(e):
        out = [ctx.el[e].get("type", "")]
        if ctx.kind[e] == "Capability":
            out.append(ctx.owner_line(e))
        return out + ctx.attribute_lines(e, 1)

    board = Board([Column(h, [ctx.node(e, lines(e)) for e in ids]) for h, ids in columns if ids], ctx.edges_among(keys))
    summary = "What the architecture covers: top-level capabilities and value streams in scope, with the stakeholders, organization units, locations and constraints around them."
    return board_diagram("scope-and-context", "Scope and context", "Phase A", summary, [board], legend_for_layers(ctx, keys) + legend_for_edges(board.edges))


# ---------------------------------------------------------------- Phase B


def heat_node(ctx: Context, eid: str, indent: int = 0) -> Node:
    band = heat_band(ctx, eid)
    _, fill, stroke = HEAT[band]
    lines = [ctx.owner_line(eid), maturity_line(ctx, eid)]
    lines += [clip(p, 60) for p in ctx.core.attribute_parts(ctx.el[eid]) if not p.startswith("maturity:")][:1]
    return ctx.node(eid, lines, (fill, stroke), indent)


def build_capability_heatmap(ctx: Context) -> Diagram | None:
    caps = ctx.of("Capability")
    if not caps:
        return None
    parents = ctx.core.capability_parents(ctx.model, ctx.pack)
    children = defaultdict(list)
    for child, parent in parents.items():
        children[parent].append(child)
    seen, columns = set(), []

    def walk(eid, depth, out):
        seen.add(eid)
        out.append(heat_node(ctx, eid, min(depth, 3)))
        for child in sorted(children[eid], key=lambda c: (ctx.name(c), c)):
            if child not in seen:
                walk(child, depth + 1, out)

    for root in (c for c in caps if c not in parents):
        nodes = []
        walk(root, 0, nodes)
        columns.append(Column(ctx.name(root), nodes))
    rest = [c for c in caps if c not in seen]  # caught in a decomposition cycle
    if rest:
        columns.append(Column("Other capabilities", [heat_node(ctx, c) for c in rest]))
    boards = [Board(columns[i:i + HEAT_COLUMNS], reorder=False) for i in range(0, len(columns), HEAT_COLUMNS)]
    used = sorted({heat_band(ctx, c) for c in caps}, key=list(HEAT).index)
    legend = [(HEAT[b][0], HEAT[b][1], HEAT[b][2], False) for b in used]
    if any(ctx.gap(c) == "eliminated" for c in caps):
        legend.append(("Being eliminated", "#ffffff", "#7b8794", True))
    summary = "Each top-level capability with its decomposition beneath it, coloured by the gap between baseline and target maturity, with each capability's owner."
    return board_diagram("capability-heat-map", "Capability heat map", "Phase B", summary, boards, legend)


def build_value_streams(ctx: Context) -> Diagram | None:
    parents = ctx.core.value_stream_parents(ctx.model, ctx.pack)
    streams = [v for v in ctx.of("Value Stream") if v not in parents]
    if not streams:
        return None
    stages = defaultdict(list)
    for stage, parent in parents.items():
        stages[parent].append(stage)
    serving = defaultdict(list)
    for rel in ctx.rels:
        if rel["type"] == "serving" and ctx.kind[rel["source"]] == "Capability" and ctx.kind[rel["target"]] == "Value Stream":
            serving[rel["target"]].append(rel["source"])
    order = lambda s: (ctx.el[s].get("order") if isinstance(ctx.el[s].get("order"), int) else 10**6, ctx.name(s), s)
    boards, mermaid, ids, classes = [], ["flowchart LR"], MermaidIds(), {}
    for vs in streams:
        ordered = sorted(stages[vs], key=order) or [vs]
        columns = []
        for i, stage in enumerate(ordered, 1):
            caps = sorted(set(serving[stage]), key=lambda c: (ctx.name(c), c))
            note = "; ".join(clip(p, 50) for p in ctx.core.attribute_parts(ctx.el[stage])[:2])
            heading = f"{ctx.el[stage].get('order', i)}. {ctx.name(stage)}" if stage != vs else ctx.name(vs)
            columns.append(Column(heading, [heat_node(ctx, c) for c in caps], note))
        boards.append(Board(columns, heading=ctx.name(vs), chevrons=True, reorder=False))
        mermaid.append(f'    subgraph {ids.place(vs)}_s["{mtext(ctx.name(vs))}"]')
        mermaid.append("        direction LR")
        stage_ids = []
        for stage in ordered:
            sid = ids.place(stage) if stage != vs else ids.place(vs + "-stage")
            stage_ids.append(sid)
            mermaid.append(f'        {sid}>"{mtext(ctx.name(stage))}"]')
            classes.setdefault((("#334e68", "#334e68"), False), []).append(sid)
        mermaid.append("    end")
        mermaid += [f"    {a} --> {b}" for a, b in zip(stage_ids, stage_ids[1:])]
        for stage, sid in zip(ordered, stage_ids):
            for cap in sorted(set(serving[stage]), key=lambda c: (ctx.name(c), c)):
                if cap not in ids.first:
                    node = heat_node(ctx, cap)
                    mermaid.append(f'    {ids.place(cap)}["{node_label(node)}"]')
                    classes.setdefault((node.style, node.dashed), []).append(ids.first[cap])
                mermaid.append(f"    {ids.first[cap]} -.->|serves| {sid}")
    mermaid += mermaid_classes(classes)
    caps = {c for v in serving.values() for c in v}
    legend = [(HEAT[b][0], HEAT[b][1], HEAT[b][2], False) for b in sorted({heat_band(ctx, c) for c in caps}, key=list(HEAT).index)]
    summary = "Each value stream's stages in order, with the capabilities that enable each stage, coloured by maturity gap."
    parts = [board_part(b, "value-stream-flow") for b in boards]
    return Diagram("value-stream-flow", "Value stream flow", "Phase B", summary, "\n".join(mermaid),
                   svg_document("value-stream-flow", "Value stream flow", summary, parts, legend))


# ---------------------------------------------------------------- Phases C and D


def ranks(nodes: list[str], edges: list[Edge]) -> dict[str, int]:
    """Longest-path layering left to right; edges closing a cycle are ignored."""
    succ = defaultdict(list)
    for e in edges:
        succ[e.source].append(e.target)
    state, order, forward = {}, [], defaultdict(list)

    def visit(n):
        state[n] = 1
        for m in sorted(set(succ[n])):
            if m not in state:
                forward[n].append(m)
                visit(m)
            elif state[m] == 2:
                forward[n].append(m)
        state[n] = 2
        order.append(n)

    for n in nodes:
        if n not in state:
            visit(n)
    rank = {n: 0 for n in nodes}
    for n in reversed(order):
        for m in forward[n]:
            rank[m] = max(rank[m], rank[n] + 1)
    return rank


def build_application_flow(ctx: Context) -> Diagram | None:
    components = ctx.of("Application Component")
    if not components:
        return None
    apps = components + ctx.of("Application Interface", "Application Service")
    data = sorted({d for a in apps for d in ctx.linked(a, ("Data Object",), ("access",))}, key=lambda e: (ctx.name(e), e))
    edges = ctx.edges_among(apps + data, ("flow", "triggering", "serving", "access", "realization", "assignment", "composition", "aggregation"))
    layered = [e for e in edges if e.kind in ("flow", "triggering", "serving", "realization", "assignment", "composition", "aggregation") and e.source in apps and e.target in apps]
    rank = ranks(apps, layered)
    width = max(rank.values()) + 1
    columns = [Column("Upstream" if i == 0 and width > 1 else "Downstream" if i == width - 1 and width > 1 else "", []) for i in range(width)]
    for a in apps:
        lines = [ctx.el[a].get("type", "")] + ctx.attribute_lines(a)
        columns[rank[a]].nodes.append(ctx.node(a, lines))
    if data:
        columns.append(Column("Data", [ctx.node(d) for d in data]))
    board = Board(columns, edges)
    summary = "Application components, interfaces and services laid out along their flows, triggers and serving relationships, with the data they access."
    return board_diagram("application-integration-flow", "Application integration flow", "Phase C", summary, [board],
                         legend_for_layers(ctx, apps + data) + legend_for_edges(edges))


def build_deployment(ctx: Context) -> Diagram | None:
    infra_kinds = ("Node", "Device", "System Software")
    infra = ctx.of(*infra_kinds)
    if not infra:
        return None
    parent = {}
    for rel in ctx.rels:
        if rel["type"] in ("composition", "aggregation") and ctx.kind[rel["source"]] in infra_kinds and ctx.kind[rel["target"]] in infra_kinds:
            parent.setdefault(rel["target"], rel["source"])

    def top(e):
        trail = set()
        while e in parent and e not in trail:
            trail.add(e)
            e = parent[e]
        return e

    tops = [e for e in infra if e not in parent] or infra
    members = defaultdict(list)
    for e in infra:
        members[top(e) if top(e) in tops else e].append(e)
    zones = defaultdict(list)
    for t in tops:
        values = ctx.attrs(ctx.el[t])
        zone = next((ctx.core.attribute_value(values[k]) for k in ZONE_KEYS if k in values), None)
        if zone is None:
            zone = next((ctx.name(loc) for m in members[t] for loc in ctx.linked(m, ("Location",))), None)
        zones[f"Zone: {zone}" if zone else "Zone not stated"].append(t)
    names = lambda ids: ", ".join(ctx.name(i) for i in ids)
    columns = []
    for zone in sorted(zones, key=lambda z: (z == "Zone not stated", z)):
        nodes = []
        for t in zones[zone]:
            inside = [m for m in members[t] if m != t]
            artifacts = sorted({a for m in members[t] for a in ctx.linked(m, ("Artifact",), ("assignment",))}, key=ctx.name)
            hosted = sorted({h for a in artifacts for h in ctx.linked(a, ("Application Component", "Data Object"), ("realization",))}, key=ctx.name)
            providers = members[t] + [f for m in members[t] for f in ctx.linked(m, ("Technology Function",), ("assignment",))]
            services = sorted({s for m in providers for s in ctx.linked(m, ("Technology Service",), ("realization",))}, key=ctx.name)
            lines = [ctx.el[t].get("type", "")]
            for label, ids in (("runs", [m for m in inside if ctx.kind[m] == "System Software"]), ("devices", [m for m in inside if ctx.kind[m] != "System Software"]),
                               ("artifacts", artifacts), ("hosts", hosted), ("provides", services)):
                if ids:
                    lines.append(clip(f"{label}: {names(ids)}", 90))
            # the zone is the column heading already, so the card's attribute line skips it
            extra = [clip(p, 60) for p in ctx.core.attribute_parts(ctx.el[t]) if p.split(":")[0] not in ZONE_KEYS][:1]
            nodes.append(ctx.node(t, lines + extra))
        # Trust zone names run long ("PCI cardholder data environment (segmented)"): wrap them at the width a bold
        # heading fits in a column, over up to four lines, before any ellipsis.
        columns.append(Column(zone, nodes, head_chars=ZONE_HEAD_CHARS, head_lines=ZONE_HEAD_LINES))
    links = ctx.of("Communication Network", "Path")
    if links:
        columns.append(Column("Networks and paths", [ctx.node(n) for n in links]))
    owner = {m: t for t in tops for m in members[t]}
    edges, seen, ends = [], set(), set(tops) | set(links)
    for rel in ctx.rels:
        s, t = owner.get(rel["source"], rel["source"]), owner.get(rel["target"], rel["target"])
        if s == t or s not in ends or t not in ends or (s, t, rel["type"]) in seen:
            continue
        if rel["type"] in ("composition", "aggregation") and s not in links and t not in links:
            continue  # nesting is shown inside the node cards
        seen.add((s, t, rel["type"]))
        edges.append(Edge(s, t, rel["type"], ctx.edge_label(rel)))
    board = Board(columns, edges)
    summary = "Nodes, devices and system software grouped by trust zone (a `trust_zone` or `zone` attribute, else a linked Location), with what each runs, hosts and provides, and the networks and paths between them."
    return board_diagram("deployment-and-trust-zones", "Deployment and trust zones", "Phase D", summary, [board],
                         legend_for_layers(ctx, infra + links) + legend_for_edges(edges))


# ---------------------------------------------------------------- baseline and target operating model

# The operating model as four interacting tiers (aea_model.operating_interactions): channels and touchpoints, value
# streams and core processes, business capabilities, and enablers, top to bottom, with directed edges between and
# within them and each element styled by how it changes from baseline to target.
TIER_CAP = 6  # cards per tier when the whole repository is drawn: the picture stays legible at 4 inches tall
ROW_MAX = 8  # cards per row of a tier when nothing is capped (an initiative's scope), before the tier wraps
CARD_W, CARD_GAP, TIER_PAD, TIER_HEAD, BAND_GAP = 172, 22, 14, 30, 54
# change -> (badge, fill, stroke, stroke width, dashed)
TRANSITION = {
    "new": ("NEW", "#d3f0dc", "#2f9e5b", 2.6, False),
    "enhanced": ("ENHANCED", "#dbeefc", "#2f80c2", 2.6, False),
    "carried": (None, "#ffffff", "#9aa5b1", 1.2, False),
    "eliminated": ("RETIRING", "#f5f7fa", "#9aa5b1", 1.4, True),
}
TRANSITION_LEGEND = {"new": "NEW: in the target only", "enhanced": "ENHANCED: changed for the target",
                     "carried": "Carried over: unchanged or not assessed", "eliminated": "RETIRING: in the baseline only"}
MERMAID_CLASS = {"new": "tierNew", "enhanced": "tierEnhanced", "carried": "tierCarried", "eliminated": "tierRetiring"}
DERIVED_DASH = "3 3"
HALO = ' style="paint-order:stroke;stroke:#f5f7fa;stroke-width:5px"'  # band headings stay readable over the edges


def transition_of(change: str) -> str:
    return change if change in ("new", "enhanced", "eliminated") else "carried"


def tier_card(node: dict) -> Node:
    """One element of a tier: its name, type and detail, styled and badged by its change."""
    state = transition_of(node["change"])
    badge, fill, stroke, _, dashed = TRANSITION[state]
    lines = [node["type"]] + ([node["detail"]] if node["detail"] else [])
    return Node(node["id"], node["name"], lines, (fill, stroke), dashed, badge, tooltip=f"{node['name']} ({node['type']}, id {node['id']}): {node['change']}")


def more_card(tier: dict, hidden: int) -> Node:
    return Node(f"{tier['key']}--more", f"+{hidden} more", ["see operating-model.md"], ("#ffffff", "#cbd2d9"), True, tooltip=", ".join(tier["omitted"]))


def tier_note(tier: dict) -> str:
    shown = len(tier["nodes"])
    parts = []
    if tier["rolled_up"]:
        parts.append("rolled up to the top level")
    if tier["omitted"]:
        parts.append(f"{shown} of {shown + len(tier['omitted'])} shown, those with a roadmap delta or cross-tier links first")
    return "; ".join(parts)


def tier_card_svg(node: Node, x0: int, y0: int, h: int, title_lines: list[str], sub_lines: list[str], width: float) -> str:
    fill, stroke = node.style
    dash = ' stroke-dasharray="5 3"' if node.dashed else ""
    muted = node.badge == "RETIRING"
    muted_ink = ' style="fill:#7b8794"' if muted else ""
    out = [f'<g><title>{x(node.tooltip or node.title)}</title>',
           f'<rect x="{x0}" y="{y0}" width="{CARD_W}" height="{h}" rx="7" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dash}/>']
    y = y0 + 18
    for line in title_lines:
        out.append(f'<text class="t" x="{x0 + 9}" y="{y}"{muted_ink}>{x(line)}</text>')
        y += 15
    for line in sub_lines:
        out.append(f'<text class="s" x="{x0 + 9}" y="{y}">{x(line)}</text>')
        y += 13
    if node.badge:
        bw = 14 + int(len(node.badge) * 6.4)
        out.append(f'<rect x="{x0 + CARD_W - bw - 6}" y="{y0 - 8}" width="{bw}" height="16" rx="8" fill="{stroke if not muted else "#7b8794"}"/>'
                   f'<text class="b" x="{x0 + CARD_W - 6 - bw // 2}" y="{y0 + 4}" text-anchor="middle" fill="#ffffff" style="fill:#ffffff">{x(node.badge)}</text>')
    out.append("</g>")
    return "".join(out)


def order_tiers(tiers: list[list[Node]], edges: list[dict]) -> list[list[Node]]:
    """Tier 2 keeps its order (value stream stages in sequence); the other tiers follow the barycentre of their links,
    first to Tier 2, then Tier 3 to Tier 2, Tier 1 to Tier 2 and 3, Tier 4 to Tiers 2 and 3."""
    where = {n.key: i for i, t in enumerate(tiers) for n in t}
    near = defaultdict(set)
    for e in edges:
        if e["source"] in where and e["target"] in where:
            near[e["source"]].add(e["target"])
            near[e["target"]].add(e["source"])
    pos = {n.key: j for j, n in enumerate(tiers[1])}
    ordered = list(tiers)
    for i in (2, 0, 3):
        def centre(pair, i=i):
            j, node = pair
            if node.key.endswith("--more"):
                return (10 ** 6, j)
            ref = [pos[m] for m in near[node.key] if m in pos and where[m] != i]
            return (sum(ref) / len(ref) if ref else 10 ** 5 + j, j)
        ordered[i] = [n for _, n in sorted(enumerate(tiers[i]), key=centre)]
        count = len(ordered[i]) or 1
        for j, n in enumerate(ordered[i]):  # positions on the scale of Tier 2, so barycentres stay comparable
            pos[n.key] = j * max(len(tiers[1]), 1) / count
    return ordered


def tiers_part(tiers: list[dict], rows: list[list[Node]], edges: list[dict], uid: str) -> Part:
    """The four tiers as horizontal bands, top to bottom, with the edges between and within them."""
    per_row = max([min(len(r), ROW_MAX) for r in rows] + [3])
    width = per_row * (CARD_W + CARD_GAP) - CARD_GAP + 2 * TIER_PAD
    title_chars, sub_chars = int((CARD_W - 18) / 7.0), int((CARD_W - 18) / 6.0)
    placed, out, cards, heads, y = {}, [], [], [], 0
    for t, nodes in zip(tiers, rows):
        chunks = [nodes[i:i + ROW_MAX] for i in range(0, len(nodes), ROW_MAX)] or [[]]
        texts = {n.key: (wrap(n.title, title_chars, 2), [clip(line, sub_chars) for line in n.lines[:2]]) for n in nodes}
        card_h = max([12 + 15 * len(a) + 13 * len(b) + 6 for a, b in texts.values()] + [44 if nodes else 24])
        band_h = TIER_HEAD + len(chunks) * (card_h + 16) + TIER_PAD - 16 + 6
        out.append(f'<rect x="0" y="{y}" width="{width}" height="{band_h}" rx="10" fill="{PANEL}" stroke="{PANEL_EDGE}"/>')
        heads.append(f'<text class="h" x="{TIER_PAD}" y="{y + 20}"{HALO}>{x(t["title"])}</text>')
        note = tier_note(t)
        if note:
            heads.append(f'<text class="s i" x="{width - TIER_PAD}" y="{y + 20}" text-anchor="end"{HALO}>{x(note)}</text>')
        if not nodes:
            kinds = " or ".join(t["types"]) if t["key"] != "channels" else "channel interface, touchpoint or `channel` tag"
            out.append(f'<text class="s i" x="{width // 2}" y="{y + TIER_HEAD + card_h // 2}" text-anchor="middle">Not modelled yet: no {x(kinds)} in the model.</text>')
        for r, chunk in enumerate(chunks):
            row_w = len(chunk) * (CARD_W + CARD_GAP) - CARD_GAP
            x0 = (width - row_w) // 2
            cy = y + TIER_HEAD + r * (card_h + 16)
            for j, n in enumerate(chunk):
                cx = x0 + j * (CARD_W + CARD_GAP)
                state = {"NEW": "new", "ENHANCED": "enhanced", "RETIRING": "eliminated"}.get(n.badge, "carried")
                stroke_w = TRANSITION[state][3] if not n.key.endswith("--more") else 1.2
                cards.append(tier_card_svg(n, cx, cy, card_h, *texts[n.key], stroke_w))
                placed[n.key] = (None, cx, cy, card_h, (t["key"], r, j))
        y += band_h + BAND_GAP
    height = y - BAND_GAP
    band_of = {k: v[4] for k, v in placed.items()}
    order = [t["key"] for t in tiers]
    # ports: edges leave and enter a card spread along its top or bottom, sorted by where the other end sits
    ports = defaultdict(list)
    plan = []
    for e in edges:
        s, t = e["source"], e["target"]
        if s not in placed or t not in placed:
            continue
        (ts, rs, js), (tt, rt, jt) = band_of[s], band_of[t]
        ks, kt = (order.index(ts), rs), (order.index(tt), rt)
        if ks == kt:
            plan.append((e, "row"))
            if abs(js - jt) > 1:
                ports[(s, "bottom")].append((placed[t][1], e))
                ports[(t, "bottom")].append((placed[s][1], e))
            continue
        down = ks < kt
        ports[(s, "bottom" if down else "top")].append((placed[t][1], e))
        ports[(t, "top" if down else "bottom")].append((placed[s][1], e))
        plan.append((e, "down" if down else "up"))
    at = {}
    for (key, side), items in ports.items():
        items.sort(key=lambda p: p[0])
        _, cx, cy, h, _ = placed[key]
        for k, (_, e) in enumerate(items):
            px = cx + CARD_W * (0.15 + 0.7 * (k + 1) / (len(items) + 1))
            at[(key, side, id(e))] = (px, cy + h if side == "bottom" else cy)
    lines = []
    for e, how in plan:
        s, t = e["source"], e["target"]
        _, sx, sy, sh, (_, _, js) = placed[s]
        _, tx, ty, th, (_, _, jt) = placed[t]
        if how in ("down", "up"):
            (x1, y1), (x2, y2) = at[(s, "bottom" if how == "down" else "top", id(e))], at[(t, "top" if how == "down" else "bottom", id(e))]
            bend = max(24, abs(y2 - y1) * 0.45)
            sign = 1 if how == "down" else -1
            d = f"M{x1:.0f},{y1} C{x1:.0f},{y1 + sign * bend:.0f} {x2:.0f},{y2 - sign * bend:.0f} {x2:.0f},{y2}"
        elif abs(js - jt) == 1:  # neighbours in a row: straight across the gap between them
            lift = -6 if js > jt else 6
            x1, x2 = (sx + CARD_W, tx) if js < jt else (sx, tx + CARD_W)
            d = f"M{x1},{sy + sh // 2 + lift} L{x2},{ty + th // 2 + lift}"
        else:  # further along the row: an arc under the cards
            (x1, y1), (x2, y2) = at[(s, "bottom", id(e))], at[(t, "bottom", id(e))]
            dip = 16 + min(abs(js - jt) * 4, 18)
            d = f"M{x1:.0f},{y1} C{x1:.0f},{y1 + dip} {x2:.0f},{y2 + dip} {x2:.0f},{y2}"
        colour, dash = EDGE_STYLE.get(e["type"], EDGE_STYLE["association"])
        dash = DERIVED_DASH if e["derived"] else dash
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        fade = ' opacity="0.5"' if any(placed_badge == "RETIRING" for placed_badge in (e.get("_sb"), e.get("_tb"))) else ""
        via = f" via {e['_via']}" if e.get("_via") else ""
        tip = f"{e['_sn']} → {e['_tn']}: {', '.join(e['types'])}{via}"
        lines.append(f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="1.4"{dash_attr}{fade} marker-end="url(#{uid}-arr-{colour[1:]})"><title>{x(tip)}</title></path>')
    return Part(width, height, "".join(out + lines + heads + cards))


def build_operating_model(ctx: Context) -> Diagram | None:
    """The operating model as a four-tier operational interaction model: channels and touchpoints, value streams and
    core processes, business capabilities, and enablers (platforms, core applications and shared data), with the
    directed interactions between and within the tiers read from the model's relationships (two-step paths through an
    element no tier shows collapsed into one edge), and every element styled by its `gap`: NEW and ENHANCED stand out,
    RETIRING is dashed and muted, the rest carry over. The whole repository is capped at TIER_CAP cards a tier; an
    `--initiative` scope is drawn in full. The same graph as the End-to-end interaction matrix of operating-model.md."""
    core = ctx.core
    if not hasattr(core, "operating_interactions") or not core.has_assessed_gaps(ctx.model, ctx.pack):
        return None
    graph = core.operating_interactions(ctx.model, ctx.pack, None if getattr(ctx.model, "initiative", None) else TIER_CAP)
    if not any(t["nodes"] for t in graph["tiers"]):
        return None
    rows = []
    for t in graph["tiers"]:
        cards = [tier_card(n) for n in t["nodes"]]
        if t["omitted"]:
            cards.append(more_card(t, len(t["omitted"])))
        rows.append(cards)
    rows = order_tiers(rows, graph["edges"])
    badge = {n.key: n.badge for r in rows for n in r}
    edges = []
    for e in graph["edges"]:
        edges.append(dict(e, _sn=ctx.name(e["source"]), _tn=ctx.name(e["target"]), _sb=badge.get(e["source"]), _tb=badge.get(e["target"]),
                          _via=", ".join(ctx.name(v) for v in e["via"])))
    uid = "operating-model-transition"
    part = tiers_part(graph["tiers"], rows, edges, uid)
    # Mermaid: one subgraph a tier, stacked top to bottom
    mermaid, ids, members = ["flowchart TB"], MermaidIds(), defaultdict(list)
    for i, (t, nodes) in enumerate(zip(graph["tiers"], rows), 1):
        mermaid += [f'    subgraph tier{i}["{mtext(t["title"])}"]', "        direction LR"]
        for n in nodes:
            mid = ids.place(n.key)
            mermaid.append(f'        {mid}["{node_label(n)}"]')
            state = {"NEW": "new", "ENHANCED": "enhanced", "RETIRING": "eliminated"}.get(n.badge, "carried")
            members["tierMore" if n.key.endswith("--more") else MERMAID_CLASS[state]].append(mid)
        if not nodes:
            mermaid.append(f'        tier{i}_empty["Not modelled yet"]')
        mermaid.append("    end")
    for e in edges:
        s, t = ids.first.get(e["source"]), ids.first.get(e["target"])
        if s and t:
            label = f"via {e['_via']}" if e["derived"] else e["type"]
            arrow = "-.->" if e["derived"] or e["type"] in DASHED else "-->"
            mermaid.append(f"    {s} {arrow}|{mtext(clip(label, 40))}| {t}")
    styles = {"tierNew": TRANSITION["new"], "tierEnhanced": TRANSITION["enhanced"], "tierCarried": TRANSITION["carried"], "tierRetiring": TRANSITION["eliminated"]}
    for cls, (_, fill, stroke, w, dashed) in styles.items():
        mermaid.append(f"    classDef {cls} fill:{fill},stroke:{stroke},stroke-width:{w:g}px,color:{INK}" + (",stroke-dasharray:5 3" if dashed else ""))
    mermaid.append(f"    classDef tierMore fill:#ffffff,stroke:#cbd2d9,color:{MUTED},stroke-dasharray:5 3")
    for cls in list(styles) + ["tierMore"]:
        if members[cls]:
            mermaid.append(f"    class {','.join(members[cls])} {cls}")
    used = {transition_of(n["change"]) for t in graph["tiers"] for n in t["nodes"]}
    legend = [(TRANSITION_LEGEND[s], TRANSITION[s][1], TRANSITION[s][2], TRANSITION[s][4]) for s in TRANSITION if s in used]
    legend += legend_for_edges([Edge(e["source"], e["target"], e["type"]) for e in edges if not e["derived"]])
    if any(e["derived"] for e in edges):
        legend.append(("collapsed two-step path (via)", "line", "#52606d", DERIVED_DASH))
    summary = ("How the operating model works end to end, and what changes: channels and touchpoints, value streams and core processes, "
               "business capabilities, and the enablers beneath them (platforms, core applications and shared data), with the interactions "
               "between them read from the model's relationships. NEW and ENHANCED elements are highlighted, RETIRING ones dashed; "
               "the rest carry over unchanged.")
    title = "Operating model transition: four-tier interaction model"
    return Diagram(uid, title, "Phases B to D", summary, "\n".join(mermaid), svg_document(uid, title, summary, [part], legend))


# ---------------------------------------------------------------- Phases E to H


def gap_node(ctx: Context, eid: str) -> Node:
    gap = ctx.gap(eid)
    style = GAP_STYLE[gap][1:] if gap in GAP_STYLE else ("#ffffff", "#9aa5b1")
    return ctx.node(eid, [ctx.el[eid].get("type", "")], style)


def build_plateaus(ctx: Context) -> Diagram | None:
    sequence = ctx.core.plateau_sequence(ctx.model, ctx.pack)
    if not sequence:
        return None
    holds = {p: ctx.core.targets(ctx.model, ctx.pack, p, ("aggregation", "composition")) for p in sequence}
    gaps_between = defaultdict(list)
    rank = {p: i for i, p in enumerate(sequence)}
    for g in ctx.of("Gap"):
        plateaus = sorted({p for p in ctx.linked(g, ("Plateau",)) if p in rank}, key=rank.get)
        if len(plateaus) >= 2:
            gaps_between[plateaus[-1]].append(g)
    columns, held_all = [], set()
    for i, p in enumerate(sequence, 1):
        held = sorted(holds[p], key=lambda e: (GAP_RANK.get(ctx.gap(e), 4), ctx.name(e), e))
        held_all |= set(held)
        nodes = [gap_node(ctx, e) for e in held[:MAX_HELD]]
        if len(held) > MAX_HELD:
            nodes.append(Node(f"{p}--more", f"+{len(held) - MAX_HELD} more", ["see roadmap.md"], ("#ffffff", "#cbd2d9")))
        note = "via " + ", ".join(ctx.name(g) for g in gaps_between[p]) if gaps_between[p] else ""
        extra = "; ".join(clip(a, 40) for a in ctx.core.attribute_parts(ctx.el[p])[:1])
        columns.append(Column(f"{i}. {ctx.name(p)}", nodes, "; ".join(t for t in (note, extra) if t)))
    board = Board(columns, chevrons=True, reorder=False)
    mermaid, ids, classes = ["flowchart LR"], MermaidIds(), {}
    for i, p in enumerate(sequence, 1):
        mermaid += [f'    subgraph P{i}["{i}. {mtext(ctx.name(p))}"]', "        direction TB"]
        for node in columns[i - 1].nodes:
            mid = ids.place(node.key)
            mermaid.append(f'        {mid}["{node_label(node)}"]')
            classes.setdefault((node.style, node.dashed), []).append(mid)
        if not columns[i - 1].nodes:
            mermaid.append(f'        P{i}_empty["holds nothing yet"]')
        mermaid.append("    end")
    for i in range(1, len(sequence)):
        via = ", ".join(ctx.name(g) for g in gaps_between[sequence[i]])
        mermaid.append(f"    P{i} ==>{'|' + mtext(via) + '|' if via else ''} P{i + 1}")
    mermaid += mermaid_classes(classes)
    used = sorted({ctx.gap(e) for e in held_all if ctx.gap(e) in GAP_STYLE}, key=list(GAP_STYLE).index)
    legend = [(GAP_STYLE[g][0], GAP_STYLE[g][1], GAP_STYLE[g][2], g == "eliminated") for g in used]
    summary = "Plateaus in migration order, each with the elements it holds coloured by gap status, and the Gaps crossed between them."
    return Diagram("transition-plateaus", "Transition plateaus", "Phases E and F", summary, "\n".join(mermaid),
                   svg_document("transition-plateaus", "Transition plateaus", summary, [board_part(board, "transition-plateaus")], legend))


def gantt_part(uid: str, lanes: list[tuple[str, list[dict]]], ticks: list[tuple[float, str]], scale: float, span: float, deps: list[tuple[str, str]]) -> Part:
    label_w, row_h, lane_h, top = 250, 26, 24, 26
    width = int(label_w + span * scale) + 10
    rows, y, out, at = [], top, [], {}
    for lane, items in lanes:
        rows.append(f'<rect x="0" y="{y}" width="{width}" height="{lane_h}" fill="{PANEL}"/><text class="h" x="6" y="{y + 16}">{x(clip(lane, 70))}</text>')
        y += lane_h
        for item in items:
            mid = y + row_h // 2
            rows.append(f'<text class="t" x="10" y="{mid + 4}">{x(clip(item["label"], 36))}</text>')
            x1 = label_w + item["start"] * scale
            fill, stroke = item["style"]
            if item.get("milestone"):
                rows.append(f'<g><title>{x(item["tooltip"])}</title><polygon points="{x1:.0f},{mid - 8} {x1 + 8:.0f},{mid} {x1:.0f},{mid + 8} {x1 - 8:.0f},{mid}" fill="{fill}" stroke="{stroke}"/></g>')
                at[item["key"]] = (x1 + 8, x1 - 8, mid)
            else:
                w = max(6.0, (item["end"] - item["start"]) * scale)
                rows.append(f'<g><title>{x(item["tooltip"])}</title><rect x="{x1:.0f}" y="{mid - 8}" width="{w:.0f}" height="16" rx="4" fill="{fill}" stroke="{stroke}"/></g>')
                if item.get("text") and w > 6.2 * len(item["text"]) + 20:
                    rows.append(f'<text class="s" x="{x1 + 14:.0f}" y="{mid + 4}">{x(item["text"])}</text>')
                at[item["key"]] = (x1 + w, x1, mid)
            y += row_h
    height = y + 6
    for pos, label in ticks:
        gx = label_w + pos * scale
        out.append(f'<line x1="{gx:.0f}" y1="{top - 4}" x2="{gx:.0f}" y2="{height}" stroke="#e4e7eb"/><text class="s" x="{gx + 4:.0f}" y="{top - 8}">{x(label)}</text>')
    out += rows
    colour = EDGE_STYLE["triggering"][0]
    for s, t in deps:
        if s in at and t in at:
            (x1, _, y1), (_, x2, y2) = at[s], at[t]
            elbow = x1 + 8 if x2 >= x1 + 16 else max(x1, x2) + 12
            out.append(f'<path d="M{x1:.0f},{y1} H{elbow:.0f} V{y2} H{x2:.0f}" fill="none" stroke="{colour}" stroke-width="1.2" marker-end="url(#{uid}-arr-{colour[1:]})"/>')
    return Part(width, height, "".join(out))


def build_roadmap(ctx: Context) -> Diagram | None:
    wps = ctx.of("Work Package")
    if not wps:
        return None
    core = ctx.core
    sequence = core.plateau_sequence(ctx.model, ctx.pack)
    placed = core.work_package_plateaus(ctx.model, ctx.pack, sequence)
    events = ctx.of("Implementation Event")
    lane_keys = [p for p in sequence if p in placed.values()] + ([None] if None in placed.values() else [])
    lane_title = lambda p: f"Towards {ctx.name(p)}" if p else "Not placed on a Plateau"
    order = core.triggering_order(ctx.model, wps + events)
    preds = defaultdict(list)
    for rel in ctx.rels:
        if rel["type"] == "triggering" and rel["source"] in order and rel["target"] in order and rel["source"] != rel["target"]:
            preds[rel["target"]].append(rel["source"])
    deps = [(s, t) for t in order for s in preds[t]]
    dates = {}
    for w in wps:
        values = ctx.attrs(ctx.el[w])
        start, end = first_date(values, START_KEYS), first_date(values, END_KEYS)
        if start and end and end >= start:
            dates[w] = (start, end)
    dated = len(dates) == len(wps)
    deliverables = {w: core.targets(ctx.model, ctx.pack, w, ("realization",), kinds=("Deliverable",)) for w in wps}
    tooltip = lambda w: f"{ctx.name(w)}: delivers {', '.join(ctx.name(d) for d in deliverables[w]) or 'nothing modelled yet'}"
    palette = [LAYER_STYLE["implementation"], LAYER_STYLE["application"], LAYER_STYLE["technology"], LAYER_STYLE["strategy"]]
    style_of = {p: palette[i % len(palette)] for i, p in enumerate(lane_keys)}
    lanes, mermaid = [], []
    if dated:
        ev_dates = {e: first_date(ctx.attrs(ctx.el[e]), DATE_KEYS) for e in events}
        ev_dates = {e: d for e, d in ev_dates.items() if d}
        origin = min([s for s, _ in dates.values()] + list(ev_dates.values()))
        finish = max([e for _, e in dates.values()] + list(ev_dates.values()))
        span = (finish - origin).days + 1
        scale = min(8.0, 760 / span)
        for p in lane_keys:
            items = [{"key": w, "label": ctx.name(w), "start": (dates[w][0] - origin).days, "end": (dates[w][1] - origin).days + 1, "style": style_of[p],
                      "tooltip": f"{tooltip(w)} ({dates[w][0]} to {dates[w][1]})"} for w in order if w in placed and placed[w] == p]
            lanes.append((lane_title(p), items))
        if ev_dates:
            lanes.append(("Milestones", [{"key": e, "label": ctx.name(e), "start": (ev_dates[e] - origin).days, "milestone": True, "style": ("#334e68", "#334e68"), "tooltip": f"{ctx.name(e)} ({ev_dates[e]})"} for e in order if e in ev_dates]))
        ticks, month, last = [], dt.date(origin.year, origin.month, 1), -999.0
        while month <= finish:
            pos = (month - origin).days
            if pos >= 0 and (pos - last) * scale >= 56:
                ticks.append((pos, month.strftime("%b %Y")))
                last = pos
            month = dt.date(month.year + month.month // 12, month.month % 12 + 1, 1)
        basis = "Bars run from each Work Package's `start` to `end` date."
        mermaid = ["gantt", "    title Migration roadmap", "    dateFormat YYYY-MM-DD", "    axisFormat %b %Y"]
        for title, items in lanes:
            mermaid.append(f"    section {mtext(title).replace(':', ' -')}")
            for item in items:
                mid = "n_" + re.sub(r"[^A-Za-z0-9]", "_", item["key"])
                label = mtext(item["label"]).replace(":", " -")
                if item.get("milestone"):
                    mermaid.append(f"    {label} :milestone, {mid}, {ev_dates[item['key']]}, 0d")
                else:
                    mermaid.append(f"    {label} :{mid}, {dates[item['key']][0]}, {dates[item['key']][1]}")
    else:
        lane_of = {w: placed.get(w) for w in wps}
        triggered = any(preds[w] for w in wps)
        slot = {}
        for item in order:
            floor = lane_keys.index(lane_of[item]) if not triggered and item in lane_of else 0
            slot[item] = max([floor] + [slot[p] + 1 for p in preds[item] if p in slot])
        span = max(slot.values()) + 1
        scale = 120.0
        for p in lane_keys:
            lanes.append((lane_title(p), [{"key": w, "label": ctx.name(w), "start": slot[w] + 0.06, "end": slot[w] + 0.94, "style": style_of[p], "tooltip": tooltip(w),
                                           "text": f"{len(deliverables[w])} deliverable{'' if len(deliverables[w]) == 1 else 's'}"} for w in order if w in lane_of and lane_of[w] == p]))
        if events:
            lanes.append(("Milestones", [{"key": e, "label": ctx.name(e), "start": slot[e], "milestone": True, "style": ("#334e68", "#334e68"), "tooltip": ctx.name(e)} for e in order if e in events]))
        ticks = [(i, f"Step {i + 1}") for i in range(span)]
        basis = ("No dates: bars are placed in `triggering` order, one step per Work Package; add `start` and `end` attributes for a dated Gantt chart."
                 if triggered else "No dates and no `triggering` between Work Packages: bars are placed one step per Plateau, in migration order; add `start` and `end` attributes for a dated Gantt chart.")
        board = Board([Column(title, [ctx.node(i["key"], [ctx.el[i["key"]].get("type", "")] + ([f"delivers: {clip(', '.join(ctx.name(d) for d in deliverables[i['key']]), 70)}"] if deliverables.get(i["key"]) else []))
                                      for i in items]) for title, items in lanes], [Edge(s, t, "triggering") for s, t in deps])
        mermaid = mermaid_boards([board]).split("\n")
    summary = f"Work Packages under the Plateau they complete towards, with the triggering between them. {basis}"
    part = gantt_part("migration-roadmap", lanes, ticks, scale, span, deps)
    legend = [(lane_title(p), *style_of[p], False) for p in lane_keys] + ([("Implementation event", "#334e68", "#334e68", False)] if any(t == "Milestones" for t, _ in lanes) else [])
    return Diagram("migration-roadmap", "Migration roadmap", "Phases E and F", summary, "\n".join(mermaid),
                   svg_document("migration-roadmap", "Migration roadmap", summary, [part], legend))


def build_governance(ctx: Context) -> Diagram | None:
    source = lambda e: str(ctx.el[e].get("source", "")).strip().lower()
    governed = [e for e in sorted(ctx.el, key=lambda e: (ctx.name(e), e)) if source(e).startswith("implementation governance")]
    changes = [e for e in sorted(ctx.el, key=lambda e: (ctx.name(e), e)) if source(e).startswith("change management")]
    implementation = [e for e in ctx.el if ctx.kind[e] in ctx.core.IMPLEMENTATION_TYPES]
    if not (governed or changes or implementation):
        return None
    reached, gap_types = ctx.core.delivered(ctx.model, ctx.pack), set(ctx.pack.gap_types())
    missing = [e for e in sorted(ctx.el, key=lambda e: (ctx.name(e), e)) if ctx.gap(e) in ("new", "enhanced") and ctx.el[e]["type"] in gap_types and e not in reached] if implementation else []
    sequence = ctx.core.plateau_sequence(ctx.model, ctx.pack)
    final = set(ctx.core.targets(ctx.model, ctx.pack, sequence[-1], ("aggregation", "composition"))) if len(sequence) > 1 else set()
    lingering = sorted((e for e in final if ctx.gap(e) == "eliminated"), key=lambda e: (ctx.name(e), e))
    unowned = [c for c in ctx.of("Capability") if not ctx.owned.get(c) and ctx.gap(c) != "eliminated"]
    questions = ctx.model.open_questions
    unowned_q = [q for q in questions if not q.get("owner")]

    def item(e):
        applies = [a for a in ctx.linked(e) if a not in governed and a not in changes]
        status = [clip(p, 50) for p in ctx.core.attribute_parts(ctx.el[e]) if p.split(":")[0] in ("status", "compliance", "drift", "decision", "severity", "triage")][:2]
        lines = [ctx.el[e].get("type", "")] + status + ([clip("applies to: " + ", ".join(ctx.name(a) for a in applies), 90)] if applies else [])
        return ctx.node(e, lines)

    amber = HEAT["1"][1:]
    ordered_questions = sorted(enumerate(questions), key=lambda iq: (bool(iq[1].get("owner")), iq[0]))  # unowned first
    lists = [("Implementation governance", [item(e) for e in governed]), ("Change management", [item(e) for e in changes]),
             ("Not on the roadmap yet", [gap_node(ctx, e) for e in missing]),
             ("Retired but still in the target", [gap_node(ctx, e) for e in lingering]),
             ("Capabilities without an owner", [ctx.node(c, [ctx.el[c].get("type", ""), "no owner"], HEAT["2"][1:]) for c in unowned]),
             ("Open questions", [Node(f"q-{i}", clip(q["question"], 110), [f"about: {ctx.name(q['about']) if q['about'] in ctx.el else q['about']}", f"owner: {q['owner']}" if q.get("owner") else "no owner"],
                                      ("#ffffff", "#9aa5b1") if q.get("owner") else amber, tooltip=q["question"]) for i, q in ordered_questions])]
    columns = [Column(heading if not start else f"{heading} (continued)", nodes[start:start + LIST_ROWS])
               for heading, nodes in lists for start in range(0, len(nodes), LIST_ROWS)]
    columns = columns or [Column("Nothing outstanding", [Node("none", "No governance item, drift or open question recorded", [], ("#ffffff", "#9aa5b1"))])]
    tiles = [(str(len(governed)), "governance conditions and dispensations", LAYER_STYLE["motivation"][1]),
             (str(len(changes)), "change requests and their requirements", LAYER_STYLE["application"][1]),
             (str(len(missing)), "new or enhanced elements no Work Package reaches", HEAT["3"][2] if missing else HEAT["0"][2]),
             (str(len(lingering)), "eliminated elements still in the target Plateau", HEAT["3"][2] if lingering else HEAT["0"][2]),
             (str(len(unowned)), "capabilities without an owner", HEAT["2"][2] if unowned else HEAT["0"][2]),
             (f"{len(questions)}", f"open questions, {len(unowned_q)} without an owner", HEAT["2"][2] if unowned_q else HEAT["0"][2])]
    boards = [Board(columns[i:i + HEAT_COLUMNS], reorder=False) for i in range(0, len(columns), HEAT_COLUMNS)]
    summary = "Governance conditions and change requests recorded by Phases G and H, with drift between the model and its roadmap and the open questions still standing."
    mermaid_board = Board([Column("Summary", [Node(f"kpi-{i}", f"{v} {label}", [], ("#ffffff", accent)) for i, (v, label, accent) in enumerate(tiles)])] + columns, reorder=False)
    legend = [(GAP_STYLE[g][0], GAP_STYLE[g][1], GAP_STYLE[g][2], g == "eliminated") for g in ("new", "enhanced", "eliminated") if any(ctx.gap(e) == g for e in missing + lingering)]
    if unowned:
        legend.append(("Capability without an owner", *HEAT["2"][1:], False))
    if unowned_q:
        legend.append(("Open question without an owner", *amber, False))
    return Diagram("governance-and-drift", "Governance and drift", "Phases G and H", summary, mermaid_boards([mermaid_board]),
                   svg_document("governance-and-drift", "Governance and drift", summary, [tiles_part(tiles)] + [board_part(b, "governance-and-drift") for b in boards], legend))


BUILDERS = (build_motivation, build_scope, build_capability_heatmap, build_value_streams, build_application_flow, build_deployment,
            build_operating_model, build_plateaus, build_roadmap, build_governance)
SLUGS = ("motivation-line-of-sight", "scope-and-context", "capability-heat-map", "value-stream-flow", "application-integration-flow",
         "deployment-and-trust-zones", "operating-model-transition", "transition-plateaus", "migration-roadmap", "governance-and-drift")


def build_diagrams(model, pack, core) -> list[Diagram]:
    """Every diagram the model holds the elements for, in ADM phase order."""
    ctx = Context(model, pack, core)
    return [d for d in (build(ctx) for build in BUILDERS) if d is not None]


# ---------------------------------------------------------------- files


def diagrams_markdown(diagrams: list[Diagram], note: str) -> str:
    lines = ["# Architecture diagrams", "", note, "",
             "Each diagram is a self-contained SVG picture, which any Markdown viewer or browser shows, with its Mermaid source beside it. `diagrams.html` shows them all on one page.", "",
             "| Diagram | Phase | Files |", "|---|---|---|"]
    lines += [f"| [{d.title}](#{slugify(d.title)}) | {d.phase} | [SVG](diagrams/{d.slug}.svg), [Mermaid](diagrams/{d.slug}.mmd) |" for d in diagrams]
    for d in diagrams:
        lines += ["", f"## {d.title}", "", f"_{d.phase}._ {d.summary}", "", f"![{d.title}](diagrams/{d.slug}.svg)", "",
                  "<details><summary>Mermaid source</summary>", "", "```mermaid", d.mermaid, "```", "", "</details>"]
    return "\n".join(lines) + "\n"


def diagrams_html(diagrams: list[Diagram], scope: str | None = None) -> str:
    toc = "".join(f'<li><a href="#{d.slug}">{html_escape(d.title)}</a> <span>{html_escape(d.phase)}</span></li>' for d in diagrams)
    sections = "".join(
        f'<section id="{d.slug}"><h2>{html_escape(d.title)}</h2><p class="phase">{html_escape(d.phase)}</p><p>{html_escape(d.summary)}</p>'
        f'<figure>{d.svg}</figure><details><summary>Mermaid source</summary><pre>{html_escape(d.mermaid)}</pre></details></section>'
        for d in diagrams)
    style = ("body{margin:0;font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif;color:#1f2933;background:#f5f7fa}"
             "header,main{max-width:1400px;margin:0 auto;padding:16px 24px}h1{margin:8px 0}nav ol{columns:2;padding-left:20px}nav span,.phase{color:#52606d;font-size:13px}"
             "section{background:#fff;border:1px solid #d9e2ec;border-radius:10px;padding:16px 20px;margin:0 0 24px}figure{margin:12px 0;overflow-x:auto}"
             "figure svg{max-width:100%;height:auto}pre{background:#f5f7fa;padding:12px;overflow-x:auto;font-size:12px}"
             "@media print{body{background:#fff}section{break-inside:avoid;border:none}details{display:none}}")
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>Architecture diagrams</title><style>{style}</style></head><body><header><h1>Architecture diagrams</h1>"
            "<p>Generated by <code>aea_model.py render</code> from <code>model/*.yaml</code>. Edit the YAML, not this file.</p>"
            + (f'<p class="phase">{html_escape(scope)}</p>' if scope else "")
            + f"<nav><ol>{toc}</ol></nav></header><main>{sections}</main></body></html>\n")


def write_diagrams(views: Path, diagrams: list[Diagram], note: str, scope: str | None = None) -> list[str]:
    """Writes views/diagrams/<slug>.mmd and .svg, views/diagrams.md and views/diagrams.html; removes files of
    diagrams the model no longer has the elements for (only this module's own file names). `scope`, a line of plain
    text such as an initiative scope, goes under the heading of diagrams.html (`note` carries it in diagrams.md)."""
    folder, written = views / "diagrams", []
    produced = {d.slug for d in diagrams}
    for slug in SLUGS:
        if slug not in produced:
            for ext in (".mmd", ".svg"):
                (folder / f"{slug}{ext}").unlink(missing_ok=True)
    if not diagrams:
        for file in ("diagrams.md", "diagrams.html"):
            (views / file).unlink(missing_ok=True)
        return written
    folder.mkdir(parents=True, exist_ok=True)
    for d in diagrams:
        for ext, text in ((".mmd", d.mermaid + "\n"), (".svg", d.svg + "\n")):
            (folder / f"{d.slug}{ext}").write_text(text, encoding="utf-8", newline="\n")
            written.append(str(folder / f"{d.slug}{ext}"))
    for file, text in (("diagrams.md", diagrams_markdown(diagrams, note)), ("diagrams.html", diagrams_html(diagrams, scope))):
        (views / file).write_text(text, encoding="utf-8", newline="\n")
        written.append(str(views / file))
    return written
