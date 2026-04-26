"""Render a Graph to a single self-contained HTML file.

We use vis-network for the visualisation: drag, zoom, pan, and click
all work out of the box. The HTML is self-contained — only the
vis-network library is loaded from a CDN URL (configurable, can be
swapped for a local copy).
"""
from __future__ import annotations

import colorsys
import html as _html
import json
from pathlib import Path

from .graph import Graph


def _color_for_predicate(predicate: str) -> str:
    """Stable-but-varied colour from a predicate name."""
    h = abs(hash(predicate)) % 360
    r, g, b = colorsys.hls_to_rgb(h / 360, 0.45, 0.6)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255),
                                          int(b * 255))


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{title}</title>
  <script src="{vis_source}"></script>
  <style>
    body {{ margin: 0; font-family: -apple-system, "Segoe UI", system-ui, sans-serif;
            background: #0f1115; color: #e6e6e6; }}
    header {{ padding: 12px 16px; border-bottom: 1px solid #1c1f26;
             display: flex; align-items: center; justify-content: space-between; }}
    header h1 {{ margin: 0; font-size: 16px; font-weight: 600; }}
    header .meta {{ color: #8a93a3; font-size: 12px; }}
    #graph {{ width: 100vw; height: calc(100vh - 50px); }}
    #legend {{ position: absolute; top: 60px; right: 16px;
              background: #161a22; border: 1px solid #232833;
              border-radius: 6px; padding: 10px 12px; font-size: 12px;
              max-height: 60vh; overflow: auto; }}
    #legend h2 {{ margin: 0 0 6px; font-size: 12px; color: #8a93a3; font-weight: normal; }}
    #legend .swatch {{ display: inline-block; width: 12px; height: 12px;
                       margin-right: 6px; border-radius: 2px; vertical-align: middle; }}
    #legend .row {{ margin-bottom: 4px; }}
    #legend .inferred {{ color: #8a93a3; font-style: italic; }}
    #info {{ position: absolute; bottom: 16px; left: 16px;
             background: #161a22; border: 1px solid #232833;
             border-radius: 6px; padding: 10px 12px; font-size: 12px;
             max-width: 480px; max-height: 35vh; overflow: auto;
             display: none; }}
    #info h3 {{ margin: 0 0 6px; font-size: 13px; }}
    #info ul {{ margin: 4px 0; padding-left: 18px; }}
    #info li {{ margin-bottom: 2px; }}
    #info .ev {{ color: #8a93a3; font-size: 11px; }}
  </style>
</head>
<body>
  <header>
    <h1>{title}</h1>
    <span class="meta">{node_count} entities, {edge_count} edges
      ({inferred_count} inferred)</span>
  </header>
  <div id="graph"></div>
  <aside id="legend">
    <h2>predicates</h2>
    <div id="legend-body"></div>
  </aside>
  <aside id="info"></aside>
  <script>
const NODES = {nodes_json};
const EDGES = {edges_json};
const PRED_COLOR = {pred_color_json};
const PHYSICS = {physics_json};

const visNodes = new vis.DataSet(NODES.map(n => ({{
  id: n.id, label: n.label,
  title: n.aliases && n.aliases.length
    ? `${{n.id}}\\n(also: ${{n.aliases.join(', ')}})`
    : n.id,
  value: 1 + Math.log(1 + (n.mentions || 1)),
  font: {{ color: '#e6e6e6', size: 14 }},
  color: {{ background: '#1f2530', border: '#3b4254',
           highlight: {{ background: '#2a3142', border: '#5b647a' }} }},
}})));
const visEdges = new vis.DataSet(EDGES.map((e, i) => ({{
  id: i, from: e.source, to: e.target,
  label: e.predicate,
  arrows: 'to',
  color: {{ color: PRED_COLOR[e.predicate] || '#7aa2f7',
           highlight: '#ffffff' }},
  dashes: !!e.inferred,
  font: {{ color: '#a3aac0', size: 11, strokeWidth: 0,
          align: 'middle' }},
  smooth: {{ type: 'continuous' }},
}})));

const container = document.getElementById('graph');
const data = {{ nodes: visNodes, edges: visEdges }};
const options = {{
  physics: {{ enabled: PHYSICS,
             barnesHut: {{ gravitationalConstant: -8000,
                          springLength: 140 }} }},
  nodes: {{ shape: 'dot', borderWidth: 1, scaling: {{ min: 8, max: 28 }} }},
  edges: {{ width: 1.2 }},
  interaction: {{ hover: true, dragNodes: true, zoomView: true }},
}};
const network = new vis.Network(container, data, options);

const legendBody = document.getElementById('legend-body');
Object.keys(PRED_COLOR).sort().forEach(p => {{
  const row = document.createElement('div');
  row.className = 'row';
  row.innerHTML = `<span class="swatch" style="background:${{PRED_COLOR[p]}}"></span>${{p}}`;
  legendBody.appendChild(row);
}});
const infRow = document.createElement('div');
infRow.className = 'row inferred';
infRow.innerHTML = '<span class="swatch" style="background:transparent;border:1px dashed #8a93a3"></span>dashed = inferred';
legendBody.appendChild(infRow);

const info = document.getElementById('info');
network.on('selectNode', params => {{
  const id = params.nodes[0];
  const node = NODES.find(n => n.id === id);
  const incident = EDGES.filter(e => e.source === id || e.target === id);
  info.style.display = 'block';
  info.innerHTML = `<h3>${{node.label}}</h3>` +
    (node.aliases && node.aliases.length
      ? `<div class="ev">also known as: ${{node.aliases.join(', ')}}</div>` : '') +
    `<ul>${{incident.map(e => {{
       const dir = e.source === id ? '→' : '←';
       const other = e.source === id ? e.target : e.source;
       const tag = e.inferred ? ' <em>(inferred)</em>' : '';
       const ev = (e.evidence || []).map(x => `<div class="ev">"${{x}}"</div>`).join('');
       return `<li>${{dir}} <b>${{e.predicate}}</b> ${{other}}${{tag}}${{ev}}</li>`;
     }}).join('')}}</ul>`;
}});
network.on('deselectNode', () => {{ info.style.display = 'none'; }});
  </script>
</body>
</html>
"""


def render_graph(graph: Graph, *, title: str = "knowledge graph",
                  vis_source: str = (
                      "https://unpkg.com/vis-network@9.1.9/standalone/umd/"
                      "vis-network.min.js"),
                  physics: bool = True) -> str:
    g = graph.to_dict()
    pred_color = {e["predicate"]: _color_for_predicate(e["predicate"])
                  for e in g["edges"]}
    inferred_count = sum(1 for e in g["edges"] if e["inferred"])
    return HTML_TEMPLATE.format(
        title=_html.escape(title),
        vis_source=_html.escape(vis_source, quote=True),
        node_count=len(g["nodes"]),
        edge_count=len(g["edges"]),
        inferred_count=inferred_count,
        nodes_json=json.dumps(g["nodes"], ensure_ascii=False),
        edges_json=json.dumps(g["edges"], ensure_ascii=False),
        pred_color_json=json.dumps(pred_color, ensure_ascii=False),
        physics_json=json.dumps(physics),
    )


def write_html(graph: Graph, out_path: Path, **kwargs) -> Path:
    html = render_graph(graph, **kwargs)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path
