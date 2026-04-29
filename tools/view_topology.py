"""Generate a self-contained HTML viewer for topology + IFC geometry.

Reads:
  - The RDF input (for room metadata, adjacency, connection edges).
  - `<debug-dir>/layout.json` (rectangle per space) — created via `topo2ifc --debug`.

Writes:
  - A standalone HTML file using Canvas 2D (no external dependencies, no CORS
    issues on `file://`). Shows three side-by-side views:
      * Isometric overview of all storeys stacked.
      * Per-storey top-down floor plan.
    Topology overlays (adjacency / connection) are drawn over the rooms.

Usage::

    topo2ifc --input sample/sample.ttl --output /tmp/out.ifc --debug /tmp/dbg/
    python tools/view_topology.py --input sample/sample.ttl --debug-dir /tmp/dbg/ \
        --output /tmp/viewer.html
"""

from __future__ import annotations

import json
from pathlib import Path

import click

from topo2ifc.rdf.loader import RDFLoader


def _is_stair(space_id: str, name: str | None) -> bool:
    text = f"{space_id} {name or ''}".lower()
    return "stair" in text or "elevator" in text or "lift" in text


def _build_payload(input_path: Path, debug_dir: Path) -> dict:
    layout = json.loads((debug_dir / "layout.json").read_text())

    loader = RDFLoader(input_path)
    g = loader.load()
    spaces = loader.extract_spaces(g)
    adj_pairs = loader.extract_adjacencies(g)
    conn_pairs = loader.extract_connections(g)

    spec_by_id = {s.space_id: s for s in spaces}

    rooms = []
    for space_id, rect in layout.items():
        spec = spec_by_id.get(space_id)
        elev = (spec.storey_elevation if spec and spec.storey_elevation is not None else 0.0)
        name = (spec.name if spec else None) or space_id.rsplit("/", 1)[-1].rsplit("%2F", 1)[-1]
        rooms.append(
            {
                "id": space_id,
                "name": name,
                "x": float(rect["x"]),
                "y": float(rect["y"]),
                "w": float(rect["width"]),
                "h": float(rect["height"]),
                "z": float(elev),
                "stair": _is_stair(space_id, spec.name if spec else None),
            }
        )

    return {
        "rooms": rooms,
        "adjacencies": [{"a": e.space_a, "b": e.space_b} for e in adj_pairs],
        "connections": [{"a": e.space_a, "b": e.space_b} for e in conn_pairs],
        "wall_height": 2.8,
    }


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>topo2ifc viewer</title>
<style>
  html, body { margin: 0; padding: 0; font-family: system-ui, sans-serif; background: #1a1d21; color: #eee; }
  body { display: flex; flex-direction: column; height: 100vh; }
  header { padding: 8px 14px; background: #23272d; border-bottom: 1px solid #333; display: flex; gap: 16px; flex-wrap: wrap; align-items: center; }
  header h1 { font-size: 14px; margin: 0; color: #9ad; }
  header .stat { font-size: 12px; color: #aaa; }
  header .stat b { color: #fff; }
  header label { font-size: 12px; cursor: pointer; user-select: none; display: inline-flex; align-items: center; gap: 4px; }
  header label input { accent-color: #6ad; }
  header .legend { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; }
  header .swatch { width: 12px; height: 12px; border: 1px solid #555; }
  main { flex: 1; display: grid; grid-template-rows: 1fr auto; min-height: 0; }
  #iso-wrap { position: relative; min-height: 0; overflow: hidden; }
  #iso { width: 100%; height: 100%; display: block; }
  #plans { display: flex; gap: 4px; padding: 4px; background: #15171a; border-top: 1px solid #333; height: 280px; overflow-x: auto; }
  .plan { flex: 1 0 280px; min-width: 220px; background: #23272d; border-radius: 4px; padding: 6px; display: flex; flex-direction: column; }
  .plan h3 { margin: 0 0 4px; font-size: 12px; color: #eb8; }
  .plan canvas { flex: 1; width: 100%; background: #1a1d21; border-radius: 2px; }
  #tooltip { position: absolute; pointer-events: none; padding: 4px 8px; font-size: 12px; background: rgba(0,0,0,0.85); border: 1px solid #555; border-radius: 3px; display: none; white-space: nowrap; }
</style>
</head>
<body>
<header>
  <h1>topo2ifc viewer</h1>
  <span class="stat" id="stats"></span>
  <label><input type="checkbox" id="show-rooms" checked /> Rooms</label>
  <label><input type="checkbox" id="show-stairs" checked /> Stairs</label>
  <label><input type="checkbox" id="show-adj" checked /> Adjacency</label>
  <label><input type="checkbox" id="show-conn" checked /> Connections</label>
  <label><input type="checkbox" id="show-labels" checked /> Labels</label>
  <span class="legend"><span class="swatch" style="background:#d97a4c"></span>Stair</span>
  <span class="legend"><span class="swatch" style="background:#3fcfd4"></span>Adjacency</span>
  <span class="legend"><span class="swatch" style="background:#ff5a5a"></span>Connection</span>
  <span class="stat">drag iso = rotate · wheel = zoom</span>
</header>
<main>
  <div id="iso-wrap">
    <canvas id="iso"></canvas>
    <div id="tooltip"></div>
  </div>
  <div id="plans"></div>
</main>

<script>
"use strict";
const DATA = __DATA__;

// ---------- Helpers ---------- //
const STOREY_PALETTE = ["#4f9eef","#66cdaa","#eec05a","#e87a7a","#b085e7","#8ad8c8","#eec06b"];
const storeyZs = [...new Set(DATA.rooms.map(r => r.z))].sort((a,b) => a-b);
function storeyColor(z) { return STOREY_PALETTE[storeyZs.indexOf(z) % STOREY_PALETTE.length]; }

const roomById = {};
for (const r of DATA.rooms) roomById[r.id] = r;

// Bounds
let xMin = Infinity, yMin = Infinity, zMin = 0, xMax = -Infinity, yMax = -Infinity, zMax = 0;
for (const r of DATA.rooms) {
  xMin = Math.min(xMin, r.x); yMin = Math.min(yMin, r.y); zMin = Math.min(zMin, r.z);
  xMax = Math.max(xMax, r.x + r.w); yMax = Math.max(yMax, r.y + r.h);
  zMax = Math.max(zMax, r.z + DATA.wall_height);
}

const ui = {
  rooms: true, stairs: true, adj: true, conn: true, labels: true,
};
function bindCheckbox(id, key) {
  const el = document.getElementById(id);
  el.addEventListener("change", () => { ui[key] = el.checked; drawAll(); });
}
bindCheckbox("show-rooms", "rooms");
bindCheckbox("show-stairs", "stairs");
bindCheckbox("show-adj", "adj");
bindCheckbox("show-conn", "conn");
bindCheckbox("show-labels", "labels");

document.getElementById("stats").innerHTML =
  `Rooms: <b>${DATA.rooms.filter(r=>!r.stair).length}</b>` +
  ` · Stairs: <b>${DATA.rooms.filter(r=>r.stair).length}</b>` +
  ` · Storeys: <b>${storeyZs.length}</b>` +
  ` · Adj: <b>${DATA.adjacencies.length}</b>` +
  ` · Conn: <b>${DATA.connections.length}</b>`;

// ---------- Isometric view ---------- //
const isoCanvas = document.getElementById("iso");
const isoCtx = isoCanvas.getContext("2d");
let isoState = {
  yawDeg: 35, pitchDeg: 30,  // viewing angles
  scale: 1.0,                 // user zoom factor
  panX: 0, panY: 0,           // user pan offset (pixels)
};

function projectIso(x, y, z) {
  const yaw = isoState.yawDeg * Math.PI / 180;
  const pitch = isoState.pitchDeg * Math.PI / 180;
  // Rotate around Z by yaw, then tilt onto screen.
  const cx = (xMin + xMax) / 2, cy = (yMin + yMax) / 2, cz = (zMin + zMax) / 2;
  const dx = x - cx, dy = y - cy, dz = z - cz;
  const xr = dx * Math.cos(yaw) - dy * Math.sin(yaw);
  const yr = dx * Math.sin(yaw) + dy * Math.cos(yaw);
  // Screen: X = xr (horizontal), Y = -(yr * sin(pitch)) - dz * cos(pitch) (down)
  const sx = xr;
  const sy = -yr * Math.sin(pitch) - dz * Math.cos(pitch);
  return [sx, sy];
}

function drawIso() {
  const dpr = window.devicePixelRatio || 1;
  const rect = isoCanvas.getBoundingClientRect();
  isoCanvas.width = Math.max(1, Math.floor(rect.width * dpr));
  isoCanvas.height = Math.max(1, Math.floor(rect.height * dpr));
  isoCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
  isoCtx.clearRect(0, 0, rect.width, rect.height);

  // Compute scale to fit
  let pxMin = Infinity, pyMin = Infinity, pxMax = -Infinity, pyMax = -Infinity;
  const corners = [
    [xMin,yMin,zMin],[xMax,yMin,zMin],[xMin,yMax,zMin],[xMax,yMax,zMin],
    [xMin,yMin,zMax],[xMax,yMin,zMax],[xMin,yMax,zMax],[xMax,yMax,zMax],
  ];
  for (const [x,y,z] of corners) {
    const [sx, sy] = projectIso(x, y, z);
    pxMin = Math.min(pxMin, sx); pyMin = Math.min(pyMin, sy);
    pxMax = Math.max(pxMax, sx); pyMax = Math.max(pyMax, sy);
  }
  const margin = 40;
  const fitScale = Math.min(
    (rect.width - margin*2) / (pxMax - pxMin || 1),
    (rect.height - margin*2) / (pyMax - pyMin || 1),
  );
  const scale = fitScale * isoState.scale;
  const ox = rect.width / 2 + isoState.panX;
  const oy = rect.height / 2 + isoState.panY;

  function toScreen(x, y, z) {
    const [sx, sy] = projectIso(x, y, z);
    return [ox + sx * scale, oy + sy * scale];
  }

  // Sort rooms back-to-front for painter's algorithm: deeper (farther from camera) first.
  const yawRad = isoState.yawDeg * Math.PI / 180;
  function depthKey(r) {
    const cx = r.x + r.w/2, cy = r.y + r.h/2;
    return cx * Math.cos(yawRad) + cy * Math.sin(yawRad);
  }
  const sortedRooms = [...DATA.rooms].sort((a,b) => depthKey(a) - depthKey(b) || a.z - b.z);

  // Ground grid at zMin
  isoCtx.strokeStyle = "#2a2d33";
  isoCtx.lineWidth = 1;
  const step = 1.0;
  for (let gx = Math.floor(xMin); gx <= Math.ceil(xMax); gx += step) {
    const a = toScreen(gx, yMin, zMin), b = toScreen(gx, yMax, zMin);
    isoCtx.beginPath(); isoCtx.moveTo(a[0],a[1]); isoCtx.lineTo(b[0],b[1]); isoCtx.stroke();
  }
  for (let gy = Math.floor(yMin); gy <= Math.ceil(yMax); gy += step) {
    const a = toScreen(xMin, gy, zMin), b = toScreen(xMax, gy, zMin);
    isoCtx.beginPath(); isoCtx.moveTo(a[0],a[1]); isoCtx.lineTo(b[0],b[1]); isoCtx.stroke();
  }

  // Draw rooms as 3D boxes
  for (const r of sortedRooms) {
    if (r.stair && !ui.stairs) continue;
    if (!r.stair && !ui.rooms) continue;
    drawBox(toScreen, r);
  }

  // Topology edges
  if (ui.adj) drawEdges(toScreen, DATA.adjacencies, "#3fcfd4", true);
  if (ui.conn) drawEdges(toScreen, DATA.connections, "#ff5a5a", false);

  // Labels (top center of each box)
  if (ui.labels) {
    isoCtx.font = "11px system-ui";
    isoCtx.textAlign = "center";
    for (const r of DATA.rooms) {
      if (r.stair && !ui.stairs) continue;
      if (!r.stair && !ui.rooms) continue;
      const [sx, sy] = toScreen(r.x + r.w/2, r.y + r.h/2, r.z + DATA.wall_height + 0.1);
      const label = r.name + (r.stair ? "" : "");
      const w = isoCtx.measureText(label).width;
      isoCtx.fillStyle = "rgba(0,0,0,0.6)";
      isoCtx.fillRect(sx - w/2 - 3, sy - 11, w + 6, 14);
      isoCtx.fillStyle = "#fff";
      isoCtx.fillText(label, sx, sy);
    }
  }
}

function drawBox(toScreen, r) {
  const x1 = r.x, x2 = r.x + r.w;
  const y1 = r.y, y2 = r.y + r.h;
  const z1 = r.z, z2 = r.z + DATA.wall_height;
  const c = [
    toScreen(x1,y1,z1), toScreen(x2,y1,z1), toScreen(x2,y2,z1), toScreen(x1,y2,z1),
    toScreen(x1,y1,z2), toScreen(x2,y1,z2), toScreen(x2,y2,z2), toScreen(x1,y2,z2),
  ];
  const baseColor = r.stair ? "#d97a4c" : storeyColor(r.z);
  // Faces: bottom, top, +x, -x, +y, -y. Draw all but bottom; sort by avg depth would be ideal.
  const faces = [
    {idx: [4,5,6,7], shade: 1.0},   // top
    {idx: [0,1,5,4], shade: 0.75},  // -y
    {idx: [3,2,6,7], shade: 0.55},  // +y
    {idx: [0,3,7,4], shade: 0.85},  // -x
    {idx: [1,2,6,5], shade: 0.65},  // +x
  ];
  for (const f of faces) {
    isoCtx.beginPath();
    for (let i = 0; i < f.idx.length; i++) {
      const p = c[f.idx[i]];
      if (i === 0) isoCtx.moveTo(p[0], p[1]); else isoCtx.lineTo(p[0], p[1]);
    }
    isoCtx.closePath();
    isoCtx.fillStyle = shadeColor(baseColor, f.shade);
    isoCtx.globalAlpha = r.stair ? 0.78 : 0.55;
    isoCtx.fill();
  }
  isoCtx.globalAlpha = 1.0;
  // Edges
  isoCtx.strokeStyle = r.stair ? "#eb6b3a" : "#fff";
  isoCtx.lineWidth = 1.2;
  isoCtx.globalAlpha = 0.7;
  const edges = [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]];
  for (const [a,b] of edges) {
    isoCtx.beginPath();
    isoCtx.moveTo(c[a][0], c[a][1]);
    isoCtx.lineTo(c[b][0], c[b][1]);
    isoCtx.stroke();
  }
  isoCtx.globalAlpha = 1.0;
}

function shadeColor(hex, shade) {
  const m = hex.match(/^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i);
  if (!m) return hex;
  const r = parseInt(m[1], 16), g = parseInt(m[2], 16), b = parseInt(m[3], 16);
  return `rgb(${Math.round(r*shade)},${Math.round(g*shade)},${Math.round(b*shade)})`;
}

function drawEdges(toScreen, edges, color, dashed) {
  isoCtx.save();
  isoCtx.strokeStyle = color;
  isoCtx.lineWidth = 2;
  if (dashed) isoCtx.setLineDash([6, 4]); else isoCtx.setLineDash([]);
  for (const e of edges) {
    const ra = roomById[e.a], rb = roomById[e.b];
    if (!ra || !rb) continue;
    const a = toScreen(ra.x + ra.w/2, ra.y + ra.h/2, ra.z + 0.1);
    const b = toScreen(rb.x + rb.w/2, rb.y + rb.h/2, rb.z + 0.1);
    isoCtx.beginPath(); isoCtx.moveTo(a[0],a[1]); isoCtx.lineTo(b[0],b[1]); isoCtx.stroke();
    // Endpoint dots
    isoCtx.fillStyle = color;
    isoCtx.beginPath(); isoCtx.arc(a[0],a[1],3,0,Math.PI*2); isoCtx.fill();
    isoCtx.beginPath(); isoCtx.arc(b[0],b[1],3,0,Math.PI*2); isoCtx.fill();
  }
  isoCtx.restore();
}

// Iso interaction
let dragMode = null, dragStart = null;
isoCanvas.addEventListener("mousedown", (e) => {
  dragMode = e.button === 2 ? "pan" : "rotate";
  dragStart = { x: e.clientX, y: e.clientY, yaw: isoState.yawDeg, pitch: isoState.pitchDeg, panX: isoState.panX, panY: isoState.panY };
  e.preventDefault();
});
window.addEventListener("mousemove", (e) => {
  if (!dragMode) return;
  const dx = e.clientX - dragStart.x, dy = e.clientY - dragStart.y;
  if (dragMode === "rotate") {
    isoState.yawDeg = dragStart.yaw + dx * 0.5;
    isoState.pitchDeg = Math.max(-85, Math.min(85, dragStart.pitch - dy * 0.4));
  } else {
    isoState.panX = dragStart.panX + dx;
    isoState.panY = dragStart.panY + dy;
  }
  drawIso();
});
window.addEventListener("mouseup", () => { dragMode = null; });
isoCanvas.addEventListener("contextmenu", e => e.preventDefault());
isoCanvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  const factor = Math.exp(-e.deltaY * 0.0015);
  isoState.scale = Math.max(0.1, Math.min(8, isoState.scale * factor));
  drawIso();
}, { passive: false });

// ---------- Per-storey 2D plans ---------- //
function buildPlans() {
  const wrap = document.getElementById("plans");
  wrap.innerHTML = "";
  for (const z of storeyZs) {
    const div = document.createElement("div");
    div.className = "plan";
    const h = document.createElement("h3");
    h.textContent = `Storey z=${z.toFixed(2)} m`;
    h.style.color = storeyColor(z);
    div.appendChild(h);
    const c = document.createElement("canvas");
    div.appendChild(c);
    wrap.appendChild(div);
    div.dataset.z = z;
  }
}

function drawPlans() {
  const wrap = document.getElementById("plans");
  for (const div of wrap.children) {
    const z = parseFloat(div.dataset.z);
    const c = div.querySelector("canvas");
    const dpr = window.devicePixelRatio || 1;
    const rect = c.getBoundingClientRect();
    c.width = Math.max(1, Math.floor(rect.width * dpr));
    c.height = Math.max(1, Math.floor(rect.height * dpr));
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);

    const rooms = DATA.rooms.filter(r => r.z === z);
    if (rooms.length === 0) continue;

    // Use building-wide bounds so per-storey scales are consistent.
    const margin = 8;
    const sx = (rect.width - margin*2) / (xMax - xMin || 1);
    const sy = (rect.height - margin*2) / (yMax - yMin || 1);
    const s = Math.min(sx, sy);
    const ox = margin + ((rect.width - margin*2) - s * (xMax - xMin)) / 2;
    const oy = rect.height - margin - ((rect.height - margin*2) - s * (yMax - yMin)) / 2;
    function tx(x) { return ox + (x - xMin) * s; }
    function ty(y) { return oy - (y - yMin) * s; }

    // Grid
    ctx.strokeStyle = "#2a2d33"; ctx.lineWidth = 1;
    for (let gx = Math.floor(xMin); gx <= Math.ceil(xMax); gx++) {
      ctx.beginPath(); ctx.moveTo(tx(gx), ty(yMin)); ctx.lineTo(tx(gx), ty(yMax)); ctx.stroke();
    }
    for (let gy = Math.floor(yMin); gy <= Math.ceil(yMax); gy++) {
      ctx.beginPath(); ctx.moveTo(tx(xMin), ty(gy)); ctx.lineTo(tx(xMax), ty(gy)); ctx.stroke();
    }

    // Rooms
    for (const r of rooms) {
      if (r.stair && !ui.stairs) continue;
      if (!r.stair && !ui.rooms) continue;
      ctx.fillStyle = r.stair ? "rgba(217,122,76,0.55)" : hexToRgba(storeyColor(z), 0.4);
      ctx.fillRect(tx(r.x), ty(r.y + r.h), s * r.w, s * r.h);
      ctx.strokeStyle = r.stair ? "#eb6b3a" : "#fff";
      ctx.lineWidth = 1.4;
      ctx.strokeRect(tx(r.x), ty(r.y + r.h), s * r.w, s * r.h);
      if (ui.labels) {
        ctx.fillStyle = "#fff";
        ctx.font = "10px system-ui";
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(r.name, tx(r.x + r.w/2), ty(r.y + r.h/2));
      }
    }

    // Edges (only same-storey, since 2D plan)
    function drawPlanEdges(edges, color, dashed) {
      ctx.save();
      ctx.strokeStyle = color; ctx.lineWidth = 2;
      ctx.setLineDash(dashed ? [5,3] : []);
      for (const e of edges) {
        const ra = roomById[e.a], rb = roomById[e.b];
        if (!ra || !rb || ra.z !== z || rb.z !== z) continue;
        const ax = tx(ra.x + ra.w/2), ay = ty(ra.y + ra.h/2);
        const bx = tx(rb.x + rb.w/2), by = ty(rb.y + rb.h/2);
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
        ctx.fillStyle = color;
        ctx.beginPath(); ctx.arc(ax, ay, 2.5, 0, Math.PI*2); ctx.fill();
        ctx.beginPath(); ctx.arc(bx, by, 2.5, 0, Math.PI*2); ctx.fill();
      }
      ctx.restore();
    }
    if (ui.adj) drawPlanEdges(DATA.adjacencies, "#3fcfd4", true);
    if (ui.conn) drawPlanEdges(DATA.connections, "#ff5a5a", false);
  }
}

function hexToRgba(hex, a) {
  const m = hex.match(/^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i);
  if (!m) return hex;
  return `rgba(${parseInt(m[1],16)},${parseInt(m[2],16)},${parseInt(m[3],16)},${a})`;
}

// ---------- Main ---------- //
function drawAll() { drawIso(); drawPlans(); }
buildPlans();
window.addEventListener("resize", drawAll);
drawAll();
// Initial double-draw to ensure layout is settled
setTimeout(drawAll, 50);
</script>
</body>
</html>
"""


@click.command()
@click.option("--input", "-i", "input_path", required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--debug-dir", "debug_dir", required=True, type=click.Path(exists=True, file_okay=False))
@click.option("--output", "-o", "output_path", default="viewer.html", show_default=True)
def main(input_path: str, debug_dir: str, output_path: str) -> None:
    """Generate a self-contained HTML viewer combining topology + geometry."""
    payload = _build_payload(Path(input_path), Path(debug_dir))
    html = HTML_TEMPLATE.replace("__DATA__", json.dumps(payload))
    Path(output_path).write_text(html, encoding="utf-8")
    click.echo(f"Wrote {output_path} ({len(html)/1024:.1f} KB) — open in a browser.")
    click.echo(
        f"  Rooms: {len(payload['rooms'])}, "
        f"adjacencies: {len(payload['adjacencies'])}, "
        f"connections: {len(payload['connections'])}"
    )


if __name__ == "__main__":
    main()
