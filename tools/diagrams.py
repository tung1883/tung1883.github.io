"""A mermaid fan-out (one parent, many children) is unreadable as a diagram. Draw it as an icon list instead."""
import html, re

ICONS = {  # 24x24 line icons
    "folder": "M3 6h6l2 3h10v10H3Z",
    "gear": "M12 9a3 3 0 1 0 .1 0M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M5 19l3-3M16 8l3-3",
    "stack": "M12 3l9 5-9 5-9-5ZM3 12l9 5 9-5M3 16l9 5 9-5",
    "package": "M12 3l8 4v10l-8 4-8-4V7ZM4 7l8 4 8-4M12 11v10",
    "user": "M12 4a4 4 0 1 0 .1 0M4 21c0-5 4-7 8-7s8 2 8 7",
    "plus": "M4 4h16v16H4ZM12 8v8M8 12h8",
    "clock": "M12 3a9 9 0 1 0 .1 0M12 7v5l4 2",
    "pulse": "M2 12h5l3-7 4 14 3-7h5",
    "chip": "M7 7h10v10H7ZM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
    "power": "M12 3v9M7 6a8 8 0 1 0 10 0",
    "dot": "M12 8a4 4 0 1 0 .1 0",
}
PATHS = {"/etc": "gear", "/var": "stack", "/usr": "package", "/home": "user", "/opt": "plus", "/tmp": "clock", "/proc": "pulse", "/dev": "chip", "/boot": "power"}
TOKEN = re.compile(r'\s*([A-Za-z]\w*)(?:(\(\[|\[\(|\(\(|\[|\(|\{)(?:"([^"]*)"|([^\]\)\}"]*))(?:\]\)|\)\]|\)\)|\]|\)|\}))?\s*')
LINK = re.compile(r'-->(?:\|"?([^|"]*)"?\|)?|--\s+"?([^->"][^>"]*?)"?\s+-->')

def parse(src):
    """(direction, labels, children) for a flowchart that is a plain tree, else None."""
    lines = [l.strip() for l in src.strip().splitlines() if l.strip()]
    head = re.match(r"(?:flowchart|graph)\s+(\w\w)$", lines[0])
    if not head:
        return None
    labels, kids, parent = {}, {}, {}
    for line in lines[1:]:
        pos, prev, edge = 0, None, ""
        while True:
            m = TOKEN.match(line, pos)
            if not m:
                return None
            node, label = m[1], m[3] if m[3] is not None else m[4]
            labels.setdefault(node, node)
            kids.setdefault(node, [])
            if label is not None:
                labels[node] = re.sub(r"<br\s*/?>", " ", label)
            if prev:
                if parent.get(node, prev) != prev:
                    return None
                if node not in parent:
                    parent[node] = prev
                    kids[prev].append((node, edge))
            pos = m.end()
            if pos == len(line):
                break
            l = LINK.match(line, pos)
            if not l:
                return None
            prev, edge, pos = node, (l[1] or l[2] or "").strip(), l.end()
    roots = [n for n in labels if n not in parent]
    if len(roots) != 1:
        return None
    seen, todo = set(), [roots[0]]
    while todo:
        n = todo.pop()
        if n in seen:
            return None
        seen.add(n)
        todo += [c for c, _ in kids[n]]
    return (head[1], labels, kids, roots[0]) if len(seen) == len(labels) else None

def icon(label):
    name = next((v for k, v in PATHS.items() if label.startswith(k)), None)
    name = name or next((n for n, rx in WORDS if re.search(rx, label, re.I)), "dot")
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{ICONS[name]}"/></svg>'

def text(label):
    name, sep, desc = label.partition(": ")
    return f"<b>{html.escape(name)}</b>" + (f"<span>{html.escape(desc)}</span>" if sep else "")

def fanout(src):
    """HTML for a long chain or a large tree, which mermaid draws too tall or too wide. Else None."""
    t = parse(src)
    if not t:
        return None
    direction, labels, kids, root = t
    chain = all(len(v) <= 1 for v in kids.values())
    if chain and len(labels) >= 4:
        items, n, edge = [], root, ""
        while n:
            tag = f"<em>{html.escape(edge)}</em>" if edge else ""
            items.append(f"<li>{icon(labels[n])}<div>{tag}{text(labels[n])}</div></li>")
            n, edge = kids[n][0] if kids[n] else (None, "")
        up = direction == "BT"
        return '<ol class="steps%s">%s</ol>' % (" up" if up else "", "".join(items[::-1] if up else items))
    if chain or direction == "BT" or len(labels) < 6:
        return None
    def branch(n, edge):
        tag = f"<em>{html.escape(edge)}</em>" if edge else ""
        sub = "".join(branch(c, e) for c, e in kids[n])
        return f'<li><div class="row">{tag}{icon(labels[n])}<div>{text(labels[n])}</div></div>{"<ul>" + sub + "</ul>" if sub else ""}</li>'
    return '<div class="tree"><ul>%s</ul></div>' % branch(root, "")


# ---- icons inside flowchart boxes -------------------------------------------------------------
ICONS.update({
    "db": "M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0",
    "server": "M4 4h16v7H4ZM4 13h16v7H4ZM8 7.5h.1M8 16.5h.1", "lock": "M6 11h12v9H6ZM9 11V8a3 3 0 0 1 6 0v3",
    "key": "M8 8a4 4 0 1 0 .1 0M12 12h9M18 12v4M21 12v3", "shield": "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6Z",
    "file": "M6 3h8l4 4v14H6ZM14 3v4h4M9 12h6M9 16h6", "globe": "M12 3a9 9 0 1 0 .1 0M3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18",
    "check": "M4 13l5 5L20 6", "cross": "M5 5l14 14M19 5L5 19", "search": "M10 4a6 6 0 1 0 .1 0M15 15l6 6",
    "code": "M9 7l-5 5 5 5M15 7l5 5-5 5", "queue": "M4 6h16M4 12h16M4 18h10", "bolt": "M13 2L5 14h6l-1 8 9-13h-6Z",
    "scale": "M4 20h16M7 20v-6M12 20V9M17 20V4", "warn": "M12 3l10 18H2ZM12 10v5M12 18h.1",
})
WORDS = [  # first match wins; a box with no match gets no icon
    ("shield", r"firewall|defen[cs]|protect|safe|guard"), ("key", r"(ssh|public|private|host|secret) keys?|passphrase|credential"), ("lock", r"ssh|encrypt|auth|lock|permission|password|tls"),
    ("db", r"database|\bdb\b|postgres|storage|\bstore|table|replica|shard|data\b"), ("warn", r"fail|fault|crash|error|attack|risk|problem|slow"),
    ("cross", r"reject|deny|drop|refus|block|\bno\b"), ("check", r"test|verif|check|correct|pass(es)?\b|done|valid|proof|prove"),
    ("user", r"\buser|client|human|developer|people|\byou\b|follower"), ("search", r"search|find|query|detect|analy|inspect|debug|explor"),
    ("chip", r"\bcpu|\bgpu|kernel|memory|\bram\b|cache|hardware|register|tensor|device"), ("server", r"server|machine|node|host|cluster|service|boot|instance|worker"),
    ("globe", r"network|internet|request|http|\bweb\b|\bapi\b|\bdns\b"), ("clock", r"time|latency|wait|timeout|schedul|later"),
    ("code", r"code|program|compil|rust|python|function|source|implement|library"), ("file", r"file|log|document|spec|config|text|cover|picture|image"),
    ("queue", r"queue|list|token|stream|batch|sequence|order"), ("scale", r"scal|perform|load|throughput|measure|cost|grow|metric|bench"),
    ("bolt", r"fast|run|start|execut|speed|generat|hide|embed"), ("gear", r"model|system|process|engine|build|design|maint|operat|tool"),
]
DEF = re.compile(r'\b([A-Za-z]\w*)(\(\[|\[\(|\(\(|\[|\()"([^"\n]*)"(\]\)|\)\]|\)\)|\]|\))|\b([A-Za-z]\w*)\[([^\[\]"()\n]+)\]')

def decorate(src):
    """Reserve a blank first line in boxes that deserve an icon. Returns (source, {node id: icon path})."""
    if not re.match(r"\s*(flowchart|graph)\b", src):
        return src, {}
    found = {}
    def one(m):
        node, label = (m[1], m[3]) if m[1] else (m[5], m[6])
        name = next((n for n, rx in WORDS if re.search(rx, label, re.I)), None)
        if not name:
            return m[0]
        found[node] = ICONS[name]
        new = '"&nbsp;<br/>%s"' % label
        return node + (m[2] + new + m[4] if m[1] else "[" + new + "]")
    lines = [l if l.lstrip().startswith(("subgraph", "%%", "style", "classDef")) else DEF.sub(one, l) for l in src.split("\n")]
    return "\n".join(lines), found


# ---- two more shapes that mermaid draws very tall ----------------------------------------------
def checklist(src):
    """Questions in a row, each with an optional action before moving on: draw as cards."""
    lines = [l.strip() for l in src.strip().splitlines() if l.strip()]
    if not re.match(r"(flowchart|graph)\s+T[DB]$", lines[0]):
        return None
    labels, out, asks = {}, {}, set()
    for line in lines[1:]:
        pos, prev, edge = 0, None, ""
        while True:
            m = TOKEN.match(line, pos)
            if not m:
                return None
            n, label = m[1], m[3] if m[3] is not None else m[4]
            if label is not None:
                labels[n] = label
            if m[2] == "{":
                asks.add(n)
            out.setdefault(n, [])
            if prev:
                out[prev].append((n, edge))
            pos = m.end()
            if pos == len(line):
                break
            l = LINK.match(line, pos)
            if not l:
                return None
            prev, edge, pos = n, (l[1] or l[2] or "").strip(), l.end()
    if len(asks) < 3:
        return None
    targets = {t for v in out.values() for t, _ in v}
    roots = [n for n in out if n not in targets]
    if len(roots) != 1:
        return None
    n, items, used = roots[0], [], set()
    while n:
        if n in used:
            return None
        used.add(n)
        body, nxt = text(labels.get(n, n)), None
        if n in asks and len(out[n]) != 1:
            if len(out[n]) != 2:
                return None
            for (a, e), (other, _) in (out[n], out[n][::-1]):
                if len(out[a]) == 1 and out[a][0][0] in (other, n):
                    used.add(a)
                    body += f'<span><em>{html.escape(e or "otherwise")}</em>{html.escape(labels.get(a, a))}</span>'
                    nxt = other
                    break
            else:
                return None
        elif out[n]:
            if len(out[n]) != 1:
                return None
            nxt = out[n][0][0]
        items.append(f"<li>{icon(labels.get(n, n))}<div>{body}</div></li>")
        n = nxt
    return '<ol class="steps">%s</ol>' % "".join(items) if used == set(out) else None

def with_aside(src):
    """A chain plus one separate subgraph that is also a chain: two lists."""
    m = re.search(r'^\s*subgraph \w+\["([^"]+)"\]\n(.*?)^\s*end\s*$', src, re.S | re.M)
    if not m or src.count("subgraph") != 1:
        return None
    head = src.strip().splitlines()[0]
    main = fanout(src[:m.start()] + src[m.end():])
    inner = fanout(head + "\n" + re.sub(r"^\s*direction \w\w\s*$", "", m[2], flags=re.M))
    return main + f"<h4>{html.escape(m[1])}</h4>" + inner if main and inner else None

def as_list(src):
    return fanout(src) or checklist(src) or with_aside(src)


def flat(out):
    """A step list with only short names reads better as a row that wraps."""
    if out and out.startswith('<ol class="steps">') and all(len(x) <= 22 for x in re.findall(r"<span>([^<]*)</span>", out)) and "<em>" not in out and "<h4>" not in out:
        return out.replace('class="steps"', 'class="steps across"')
    return out

_as_list = as_list
def as_list(src):
    out = _as_list(src)
    if out and "<h4>" in out:
        first, rest = out.split("<h4>", 1)
        title, second = rest.split("</h4>", 1)
        return flat(first) + "<h4>" + title + "</h4>" + flat(second)
    return flat(out)


_flat_list = as_list
def as_list(src):
    """One root with only leaves under it: lay the leaves out in columns instead of one tall list."""
    out = _flat_list(src)
    if out and out.startswith('<div class="tree">') and out.count("<ul>") == 2 and out.count('class="row"') >= 6:
        return out.replace('class="tree"', 'class="tree grid"', 1)
    return out


_grid_list = as_list
def as_list(src):
    """A short bottom-to-top ladder reads left to right, lowest rung first."""
    out = _grid_list(src)
    if out and out.startswith('<ol class="steps up">') and all(len(x) <= 22 for x in re.findall(r"<span>([^<]*)</span>", out)) and "<em>" not in out:
        items = re.findall(r"<li>.*?</li>", out, re.S)
        return '<ol class="steps across">%s</ol>' % "".join(items[::-1])
    return out


_ladder_list = as_list
def as_list(src):
    """A bottom-to-top chain is a ladder: draw it as a staircase, each rung one step up and to the right."""
    t = parse(src)
    if not t or t[0] != "BT" or not all(len(v) <= 1 for v in t[2].values()) or len(t[1]) < 4:
        return _ladder_list(src)
    _, labels, kids, n = t
    rungs = []
    while n:
        rungs.append(labels[n])
        n = kids[n][0][0] if kids[n] else None
    items = "".join(f'<li style="--k:{k}">{icon(l)}{text(l)}</li>' for k, l in reversed(list(enumerate(rungs))))
    note = '<figcaption>higher rung: more effort, stronger guarantee</figcaption>' if "Types" in rungs[0] else ""
    return f'<figure class="stairs"><ol style="--n:{len(rungs)}">{items}</ol>{note}</figure>'


# A row of cards must never wrap: a wrapped row leaves arrows pointing at nothing.
_row_list = as_list
def as_list(src):
    t = parse(src)
    if t and all(len(v) <= 1 for v in t[2].values()):
        _, labels, kids, n = t
        chain = []
        while n:
            chain.append(labels[n])
            n = kids[n][0][0] if kids[n] else None
        if sum(bool(re.search(r"cycles|\b[nmu]s\b", l)) for l in chain) >= 4:  # a memory hierarchy: fastest and smallest on top
            rows = "".join(f'<li style="--k:{k}">{text(l)}</li>' for k, l in enumerate(chain))
            return f'<figure class="pyramid"><ol style="--n:{len(chain)}">{rows}</ol><figcaption>lower: bigger and slower</figcaption></figure>'
    out = _row_list(src)
    if not out:
        return out
    def fix(m):
        items = re.findall(r"<li>.*?</li>", m[1], re.S)
        width = sum(70 + 8 * max(len(x) for x in (re.findall(r"<(?:b|span)>([^<]*)<", li) or [""])) for li in items)
        kind = "across" if width <= 620 else "line"
        return '<ol class="steps %s">%s</ol>' % (kind, m[1])
    return re.sub(r'<ol class="steps across">(.*?)</ol>', fix, out, flags=re.S)


_tall_list = as_list
def as_list(src):
    """A checklist with several questions is very tall as one column: lay it out as numbered cards, three across."""
    out = _tall_list(src)
    if out and out.startswith('<ol class="steps">') and out.count("<li>") >= 5 and "<em>yes</em>" in out:
        out = re.sub(r"<b>\d+\. ", "<b>", out)
        return out.replace('<ol class="steps">', '<ol class="steps cards">', 1)
    return out
