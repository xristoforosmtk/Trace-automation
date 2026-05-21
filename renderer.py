# ─────────────────────────────────────────────
#  RevCloud Extractor — Renderer (abstract base + factory)
# ─────────────────────────────────────────────

from abc import ABC, abstractmethod
from typing import Tuple


class BaseRenderer(ABC):
    """Common interface for all rendering backends."""

    def __init__(self, filepath: str, doc):
        self.filepath = filepath
        self.doc = doc

    @abstractmethod
    def render_crop(
        self,
        bbox: Tuple[float, float, float, float],
        output_path: str,
        padding_factor: float,
        temp_dir: str,
    ) -> str:
        """
        Render a cropped image around bbox (x_min, y_min, x_max, y_max).
        padding_factor is already applied by the caller via cloud.padded_bbox,
        but is passed here for renderers that need it internally.
        Returns output_path on success.
        """

    @abstractmethod
    def close(self):
        """Release resources (close AutoCAD doc, free matplotlib figures, etc.)."""


# ── Auto-detect factory ───────────────────────

def get_renderer(filepath: str, doc) -> BaseRenderer:
    try:
        import win32com.client
        # Δοκιμάζει αν τρέχει ήδη AutoCAD — αν όχι, πέφτει στο except
        win32com.client.GetActiveObject("AutoCAD.Application")
        from renderer_acad import AutoCADRenderer
        print("[renderer] AutoCAD COM renderer active")
        return AutoCADRenderer(filepath, doc)
    except Exception as exc:
        print(f"[renderer] AutoCAD COM unavailable ({exc}), using matplotlib renderer")
        from renderer_mpl import MatplotlibRenderer
        return MatplotlibRenderer(filepath, doc)
