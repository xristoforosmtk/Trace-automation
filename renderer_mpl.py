# ─────────────────────────────────────────────
#  RevCloud Extractor — Matplotlib Renderer  (v6 — direct per-cloud + INSERT expansion)
#  Collects entity geometry once (expanding INSERT/BLOCK references).
#  Each render_crop() creates a figure zoomed to the exact bbox.
# ─────────────────────────────────────────────

import os
import math
import re
from dataclasses import dataclass, field
from typing import List, Tuple

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.patches as mpatches

from renderer import BaseRenderer
import config


# ── Bulge / arc helpers ───────────────────────────────────────────────────────

def _bulge_to_arc_points(p1, p2, bulge, n: int = 16) -> List[Tuple]:
    if abs(bulge) < 1e-10:
        return [p1, p2]
    x1, y1 = p1
    x2, y2 = p2
    chord = math.hypot(x2 - x1, y2 - y1)
    if chord < 1e-10:
        return [p1]
    theta  = 4.0 * math.atan(abs(bulge))
    radius = chord / (2.0 * math.sin(theta / 2.0))
    mx, my    = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    perp_x    = -(y2 - y1) / chord
    perp_y    =  (x2 - x1) / chord
    sagitta   = radius - math.sqrt(max(0.0, radius**2 - (chord / 2.0)**2))
    if bulge < 0:
        sagitta = -sagitta
    cx = mx + sagitta * perp_x
    cy = my + sagitta * perp_y
    a1 = math.atan2(y1 - cy, x1 - cx)
    a2 = math.atan2(y2 - cy, x2 - cx)
    if bulge > 0:
        while a2 <= a1:
            a2 += 2 * math.pi
    else:
        while a1 <= a2:
            a1 += 2 * math.pi
        a1, a2 = a2, a1
    return [
        (cx + radius * math.cos(a1 + (a2 - a1) * i / n),
         cy + radius * math.sin(a1 + (a2 - a1) * i / n))
        for i in range(n + 1)
    ]


def _lwpoly_to_segments(entity) -> List[List[Tuple]]:
    try:
        pts = list(entity.get_points(format='xyb'))
    except Exception:
        return []
    segments = []
    n = len(pts)
    if n < 2:
        return []
    for i in range(n - 1):
        p1 = (pts[i][0],   pts[i][1])
        p2 = (pts[i+1][0], pts[i+1][1])
        b  = pts[i][2]
        arc = _bulge_to_arc_points(p1, p2, b)
        for j in range(len(arc) - 1):
            segments.append([arc[j], arc[j + 1]])
    if entity.closed and n > 1:
        p1 = (pts[-1][0], pts[-1][1])
        p2 = (pts[0][0],  pts[0][1])
        b  = pts[-1][2]
        arc = _bulge_to_arc_points(p1, p2, b)
        for j in range(len(arc) - 1):
            segments.append([arc[j], arc[j + 1]])
    return segments


def _strip_mtext(raw: str) -> str:
    raw = re.sub(r'\{[^}]*\}', ' ', raw)
    raw = re.sub(r'\\[A-Za-z][^;]*;', '', raw)
    raw = re.sub(r'\\[PpNn]', ' ', raw)
    return raw.strip()


# ── INSERT / block flattening ─────────────────────────────────────────────────

def _flatten_insert(insert, depth: int = 0):
    """
    Yield all simple entities from an INSERT, recursively expanding
    nested INSERTs up to depth 6.  Uses ezdxf virtual_entities() which
    applies the insert transformation to every entity it returns.
    """
    if depth > 6:
        return
    try:
        for ve in insert.virtual_entities():
            if ve.dxftype() == 'INSERT':
                yield from _flatten_insert(ve, depth + 1)
            else:
                yield ve
    except Exception:
        pass


def _iter_entities(msp):
    """
    Iterate modelspace, expanding INSERT entities into their constituent
    geometry so all content (including block content) is visible.
    """
    for entity in msp:
        if entity.dxftype() == 'INSERT':
            yield from _flatten_insert(entity)
        else:
            yield entity


# ── Entity geometry cache ─────────────────────────────────────────────────────

@dataclass
class _GeomCache:
    normal_segs: list = field(default_factory=list)
    rev_segs:    list = field(default_factory=list)
    circles:     list = field(default_factory=list)   # (cx, cy, r)
    texts:       list = field(default_factory=list)   # (x, y, txt, height)


def _add_entity(e, cache: _GeomCache) -> None:
    t = e.dxftype()

    if t == 'LINE':
        try:
            s, end = e.dxf.start, e.dxf.end
            cache.normal_segs.append([(s.x, s.y), (end.x, end.y)])
        except Exception:
            pass

    elif t == 'LWPOLYLINE':
        try:
            segs  = _lwpoly_to_segments(e)
            layer = e.dxf.get('layer', '').upper()
            if 'REV' in layer:
                cache.rev_segs.extend(segs)
            else:
                cache.normal_segs.extend(segs)
        except Exception:
            pass

    elif t == 'POLYLINE':
        # 2-D POLYLINE (older DXF format)
        try:
            pts = [v.dxf.location for v in e.vertices]
            for i in range(len(pts) - 1):
                cache.normal_segs.append(
                    [(pts[i].x, pts[i].y), (pts[i+1].x, pts[i+1].y)]
                )
            if e.is_closed and len(pts) > 1:
                cache.normal_segs.append(
                    [(pts[-1].x, pts[-1].y), (pts[0].x, pts[0].y)]
                )
        except Exception:
            pass

    elif t == 'CIRCLE':
        try:
            c = e.dxf.center
            cache.circles.append((c.x, c.y, e.dxf.radius))
        except Exception:
            pass

    elif t == 'ARC':
        try:
            c  = e.dxf.center
            r  = e.dxf.radius
            a1 = math.radians(e.dxf.start_angle)
            a2 = math.radians(e.dxf.end_angle)
            if a2 <= a1:
                a2 += 2 * math.pi
            steps = max(16, int(abs(a2 - a1) / math.pi * 32))
            pts = [(c.x + r * math.cos(a1 + (a2 - a1) * i / steps),
                    c.y + r * math.sin(a1 + (a2 - a1) * i / steps))
                   for i in range(steps + 1)]
            for i in range(len(pts) - 1):
                cache.normal_segs.append([pts[i], pts[i + 1]])
        except Exception:
            pass

    elif t == 'ELLIPSE':
        try:
            c  = e.dxf.center
            ma = e.dxf.major_axis        # Vec3
            r  = e.dxf.ratio             # minor/major
            a1 = e.dxf.start_param
            a2 = e.dxf.end_param
            if a2 <= a1:
                a2 += 2 * math.pi
            steps = max(32, int(abs(a2 - a1) / math.pi * 32))
            major_len = math.hypot(ma.x, ma.y)
            angle_offset = math.atan2(ma.y, ma.x)
            pts = []
            for i in range(steps + 1):
                t_ = a1 + (a2 - a1) * i / steps
                x = c.x + major_len * math.cos(t_) * math.cos(angle_offset) \
                    - major_len * r * math.sin(t_) * math.sin(angle_offset)
                y = c.y + major_len * math.cos(t_) * math.sin(angle_offset) \
                    + major_len * r * math.sin(t_) * math.cos(angle_offset)
                pts.append((x, y))
            for i in range(len(pts) - 1):
                cache.normal_segs.append([pts[i], pts[i + 1]])
        except Exception:
            pass

    elif t == 'SPLINE':
        try:
            pts = list(e.flattening(0.01))   # ezdxf linearises the spline
            for i in range(len(pts) - 1):
                cache.normal_segs.append(
                    [(pts[i][0], pts[i][1]), (pts[i+1][0], pts[i+1][1])]
                )
        except Exception:
            pass

    elif t == 'TEXT':
        try:
            pt = e.dxf.insert
            cache.texts.append((
                float(pt.x), float(pt.y),
                e.dxf.get('text', ''),
                float(e.dxf.get('height', 1.0)),
            ))
        except Exception:
            pass

    elif t == 'MTEXT':
        try:
            pt = e.dxf.insert
            cache.texts.append((
                float(pt.x), float(pt.y),
                _strip_mtext(e.text or '')[:120],
                float(e.dxf.get('char_height', 1.0)),
            ))
        except Exception:
            pass


def _build_cache(msp) -> _GeomCache:
    cache = _GeomCache()
    count = 0
    print("[mpl] Collecting entities (expanding INSERT blocks)…")
    for e in _iter_entities(msp):
        _add_entity(e, cache)
        count += 1
    print(f"[mpl] Cache ready: {len(cache.normal_segs)} segs  "
          f"{len(cache.rev_segs)} rev-segs  "
          f"{len(cache.circles)} circles  "
          f"{len(cache.texts)} texts  "
          f"(from {count} raw entities)")
    return cache


# ── Renderer ──────────────────────────────────────────────────────────────────

class MatplotlibRenderer(BaseRenderer):

    def __init__(self, filepath: str, doc):
        super().__init__(filepath, doc)
        self._msp   = doc.modelspace()
        self._cache: _GeomCache | None = None

    def _get_cache(self) -> _GeomCache:
        if self._cache is None:
            self._cache = _build_cache(self._msp)
        return self._cache

    def render_crop(
        self,
        bbox: Tuple[float, float, float, float],
        output_path: str,
        padding_factor: float = 1.20,
        temp_dir: str = 'temp_imgs',
    ) -> str:
        cache = self._get_cache()
        x_min, y_min, x_max, y_max = bbox

        w = x_max - x_min
        h = y_max - y_min
        if w < 1e-6 or h < 1e-6:
            raise ValueError(f"Degenerate bbox: {bbox}")

        fig_h_in = 8.0
        fig_w_in = max(2.0, fig_h_in * (w / h))

        fig, ax = plt.subplots(figsize=(fig_w_in, fig_h_in), facecolor='white')
        ax.set_facecolor('white')
        ax.set_aspect('equal', adjustable='box')
        ax.set_axis_off()
        ax.set_xlim(x_min, x_max)
        ax.set_ylim(y_min, y_max)

        if cache.normal_segs:
            ax.add_collection(LineCollection(
                cache.normal_segs, linewidths=0.4, colors='#1a1a1a', alpha=0.9
            ))
        if cache.rev_segs:
            ax.add_collection(LineCollection(
                cache.rev_segs, linewidths=0.9, colors='#cc0000'
            ))
        for cx, cy, r in cache.circles:
            ax.add_patch(mpatches.Circle(
                (cx, cy), r, fill=False, edgecolor='#1a1a1a', linewidth=0.4
            ))

        units_per_in = h / fig_h_in
        for tx, ty, txt, th in cache.texts:
            fontsize = max(4.0, min(14.0, th / units_per_in * 72.0))
            ax.text(tx, ty, txt, fontsize=fontsize, color='#222222',
                    clip_on=True, va='bottom')

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        fig.savefig(output_path, dpi=config.DPI, facecolor='white', bbox_inches='tight')
        plt.close(fig)
        return output_path

    def close(self):
        self._cache = None
