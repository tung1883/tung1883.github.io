"""Turn a mermaid flowchart into a plain {nodes, edges, groups} model for the diagram editor."""
import hashlib
import re

SHAPES = [("[(", ")]", "cylinder"), ("([", "])", "stadium"), ("((", "))", "circle"), ("[", "]", "rect"), ("{", "}", "diamond"), ("(", ")", "round")]
ID = re.compile(r"\s*([A-Za-z]\w*)")
LINK = re.compile(r'''\s*(<-->|-\.->(?:\|"?([^|"]*)"?\|)?|-\.\s+"?([^."]+?)"?\s+\.->|-->\|"?([^|"]*)"?\||-->|---|--\s+"?([^>|"]+?)"?\s+-->|==>)\s*''')


def key_of(src):
    return hashlib.sha1(src.strip().encode("utf8")).hexdigest()[:12]


def _node(line, pos):
    m = ID.match(line, pos)
    if not m:
        return None
    node, pos, label, shape = m[1], m.end(), None, None
    for left, right, name in SHAPES:
        if line.startswith(left, pos):
            start = pos + len(left)
            if line.startswith('"', start):
                end = line.index('"', start + 1)
                label, end = line[start + 1:end], end + 1
            else:
                end = line.index(right, start)
                label = line[start:end]
            if not line.startswith(right, end):
                return None
            pos, shape = end + len(right), name
            break
    return node, label, shape, pos


def model(src):
    """None when the diagram uses something the editor does not understand."""
    lines = [l.strip() for l in src.strip().splitlines() if l.strip() and not l.strip().startswith("%%")]
    head = re.match(r"(?:flowchart|graph)\s+(LR|RL|TB|TD|BT)", lines[0])
    if not head:
        return None
    nodes, edges, groups, stack = {}, [], {}, []

    def add(node, label, shape):
        n = nodes.setdefault(node, {"id": node, "label": node, "shape": "rect", "group": None})
        if label is not None:
            n["label"], n["shape"] = re.sub(r"<br\s*/?>", "\n", label), shape
        if stack and n["group"] is None:
            n["group"] = stack[-1]

    try:
        for line in lines[1:]:
            g = re.match(r'subgraph\s+(\w+)(?:\s*\[\s*"?(.*?)"?\s*\])?$', line)
            if g:
                groups[g[1]] = {"id": g[1], "label": g[2] or g[1]}
                stack.append(g[1])
                continue
            if line == "end":
                stack.pop()
                continue
            if line.startswith(("direction ", "style ", "classDef ", "class ", "linkStyle ")):
                continue
            pos, prev, link = 0, None, None
            while True:
                found = _node(line, pos)
                if not found:
                    return None
                node, label, shape, pos = found
                if node not in groups:
                    add(node, label, shape)
                if prev:
                    edges.append({"from": prev, "to": node, "label": (link[2] or link[3] or link[4] or link[5] or "").strip(),
                                  "plain": link[1] == "---",
                                  "dashed": link[1].startswith("-."), "both": link[1] == "<-->"})
                if not line[pos:].strip():
                    break
                link = LINK.match(line, pos)
                if not link:
                    return None
                prev, pos = node, link.end()
    except (ValueError, IndexError):
        return None
    for g in groups:  # a group used as an edge end must not also exist as a box
        nodes.pop(g, None)
    return {"direction": head[1].replace("TD", "TB"), "nodes": list(nodes.values()), "edges": edges, "groups": list(groups.values())}
