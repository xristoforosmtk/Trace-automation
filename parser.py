# ─────────────────────────────────────────────
#  RevCloud Extractor — Parser
#  Reads DXF, finds revision clouds, assigns Fr.XX frame numbers
# ─────────────────────────────────────────────

import re
import math
import ezdxf
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple

import config

# Matches: Fr.55  Fr 55  FR.55  fr55  Frame55  Frame 55
_FRAME_RE = re.compile(r'\bF[Rr][Aa]?[Mm]?[Ee]?[\.\s]*(\d+)\b', re.IGNORECASE)


# ── Data model ────────────────────────────────

@dataclass
class RevisionCloud:
    layer: str
    bbox_min: Tuple[float, float]   # (x_min, y_min)
    bbox_max: Tuple[float, float]   # (x_max, y_max)
    center:   Tuple[float, float]   # computed centroid
    frame_number: Optional[str] = None   # nearest Fr.XX label
    index: int = 0                  # sequential index within layer

    @property
    def padded_bbox(self) -> Tuple[float, float, float, float]:
        """Returns (x_min, y_min, x_max, y_max) with PADDING_FACTOR applied."""
        cx, cy = self.center
        hw = (self.bbox_max[0] - self.bbox_min[0]) / 2 * config.PADDING_FACTOR
        hh = (self.bbox_max[1] - self.bbox_min[1]) / 2 * config.PADDING_FACTOR
        return (cx - hw, cy - hh, cx + hw, cy + hh)


# ── Helpers ───────────────────────────────────

def _strip_mtext(raw: str) -> str:
    """Remove AutoCAD MTEXT formatting codes, return plain text."""
    # Remove {...} groups (font/color overrides)
    raw = re.sub(r'\{[^}]*\}', ' ', raw)
    # Remove \X; codes (alignment, height, etc.)
    raw = re.sub(r'\\[A-Za-z][^;]*;', '', raw)
    # Replace paragraph / newline codes with space
    raw = re.sub(r'\\[PpNn]', ' ', raw)
    return raw.strip()


def _is_revision_cloud(entity) -> bool:
    """Return True if LWPOLYLINE entity has RevcloudProps xdata."""
    try:
        tags = entity.get_xdata('RevcloudProps')
        if tags is not None:
            return True
    except Exception:
        pass
    try:
        return 'RevcloudProps' in entity.xdata
    except Exception:
        return False


def _bbox_and_center(entity) -> Tuple[Tuple, Tuple, Tuple]:
    """Compute bbox_min, bbox_max, center from LWPOLYLINE vertices."""
    verts = list(entity.vertices())
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    bmin = (min(xs), min(ys))
    bmax = (max(xs), max(ys))
    center = ((bmin[0] + bmax[0]) / 2, (bmin[1] + bmax[1]) / 2)
    return bmin, bmax, center


# ── Core functions ────────────────────────────

def find_revision_clouds(doc: ezdxf.document.Drawing) -> List[RevisionCloud]:
    """Scan modelspace for all LWPOLYLINE entities with RevcloudProps xdata."""
    clouds: List[RevisionCloud] = []
    msp = doc.modelspace()

    for entity in msp.query('LWPOLYLINE'):
        if not _is_revision_cloud(entity):
            continue
        verts = list(entity.vertices())
        if len(verts) < 3:
            continue
        bmin, bmax, center = _bbox_and_center(entity)
        clouds.append(RevisionCloud(
            layer=entity.dxf.layer,
            bbox_min=bmin,
            bbox_max=bmax,
            center=center,
        ))

    return clouds


def collect_frame_labels(
    doc: ezdxf.document.Drawing,
) -> List[Tuple[str, Tuple[float, float]]]:
    """
    Return list of (frame_number_str, (x, y)) for every TEXT / MTEXT
    that matches the Fr.XX pattern.
    """
    labels: List[Tuple[str, Tuple[float, float]]] = []
    msp = doc.modelspace()

    # Plain TEXT
    for ent in msp.query('TEXT'):
        raw = ent.dxf.get('text', '') or ''
        for m in _FRAME_RE.finditer(raw):
            pt = ent.dxf.insert
            labels.append((m.group(1), (float(pt.x), float(pt.y))))

    # MTEXT (strip formatting first)
    for ent in msp.query('MTEXT'):
        raw = _strip_mtext(ent.text or '')
        for m in _FRAME_RE.finditer(raw):
            pt = ent.dxf.insert
            labels.append((m.group(1), (float(pt.x), float(pt.y))))

    return labels


def assign_frame_numbers(
    clouds: List[RevisionCloud],
    labels: List[Tuple[str, Tuple[float, float]]],
) -> None:
    """
    For each cloud, find the nearest Fr.XX label (within FRAME_SEARCH_RADIUS
    if set) and store its number.  Falls back to sequential numbering if
    no labels are found at all.
    """
    if not labels:
        for i, cloud in enumerate(clouds, start=1):
            cloud.frame_number = str(i)
        return

    radius = config.FRAME_SEARCH_RADIUS  # None = unlimited

    for cloud in clouds:
        cx, cy = cloud.center
        best_dist  = float('inf')
        best_label = None

        for label_num, (lx, ly) in labels:
            d = math.hypot(cx - lx, cy - ly)
            if d < best_dist:
                if radius is None or d <= radius:
                    best_dist  = d
                    best_label = label_num

        cloud.frame_number = best_label if best_label is not None else '?'


def get_layers_with_clouds(
    clouds: List[RevisionCloud],
) -> Dict[str, List[RevisionCloud]]:
    """Group cloud list into {layer_name: [RevisionCloud, ...]}."""
    result: Dict[str, List[RevisionCloud]] = {}
    for cloud in clouds:
        result.setdefault(cloud.layer, []).append(cloud)
    # Assign per-layer sequential index
    for layer_clouds in result.values():
        for i, c in enumerate(layer_clouds):
            c.index = i
    return result


# ── Public entry point ────────────────────────

def parse_file(
    filepath: str,
) -> Tuple[ezdxf.document.Drawing,
           List[RevisionCloud],
           Dict[str, List[RevisionCloud]]]:
    """
    Open a DXF file, detect all revision clouds, assign Fr.XX frame numbers.
    Returns (doc, all_clouds, clouds_by_layer).
    Raises ValueError on unreadable file.
    """
    try:
        doc = ezdxf.readfile(filepath)
    except ezdxf.DXFStructureError as exc:
        raise ValueError(f"Cannot parse DXF: {exc}") from exc

    clouds = find_revision_clouds(doc)
    labels = collect_frame_labels(doc)

    print(f"[parser] Found {len(clouds)} revision clouds")
    print(f"[parser] Found {len(labels)} frame labels: {sorted(set(n for n,_ in labels))}")

    assign_frame_numbers(clouds, labels)
    layers = get_layers_with_clouds(clouds)

    return doc, clouds, layers
