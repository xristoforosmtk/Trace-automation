# ─────────────────────────────────────────────
#  RevCloud Extractor — AutoCAD COM Renderer
#  Production: uses win32com to drive AutoCAD directly.
#  Works with both .dwg and .dxf.
# ─────────────────────────────────────────────

import os
import time
from typing import Tuple

import win32com.client
import pythoncom

from renderer import BaseRenderer
import config


class AutoCADRenderer(BaseRenderer):
    """
    Opens the drawing in AutoCAD (if not already open), then for each
    revision cloud: zooms to the padded window and exports a PNG via
    the -SAVEIMG command.

    Notes
    -----
    * AutoCAD must be installed and licensed on the machine.
    * The first render call is slow (AutoCAD startup + file load).
      Subsequent calls are fast.
    * Headless mode (Visible=False) is attempted; some AutoCAD versions
      require Visible=True for SAVEIMG to work — adjust as needed.
    """

    def __init__(self, filepath: str, doc):
        super().__init__(filepath, doc)
        self._acad     = None
        self._acad_doc = None
        self._filepath = os.path.abspath(filepath)
        # Don't connect yet — lazy init on first render_crop call
        self._connected = False

    # ── AutoCAD connection ────────────────────

    def _connect(self):
        if self._connected:
            return

        # Mark attempted immediately so failures don't cause per-cloud retries
        self._connected = True

        pythoncom.CoInitialize()

        # Attach to running AutoCAD or launch a new instance
        try:
            self._acad = win32com.client.GetActiveObject("AutoCAD.Application")
        except Exception:
            self._acad = win32com.client.Dispatch("AutoCAD.Application")

        try:
            self._acad.Visible = True
        except Exception:
            pass  # some AutoCAD builds disallow setting Visible via COM

        # Check if the file is already open
        abs_fp = self._filepath
        for i in range(self._acad.Documents.Count):
            d = self._acad.Documents.Item(i)
            if os.path.normcase(d.FullName) == os.path.normcase(abs_fp):
                self._acad_doc = d
                break

        if self._acad_doc is None:
            self._acad_doc = self._acad.Documents.Open(abs_fp)

        try:
            self._acad_doc.Activate()
        except Exception:
            pass  # doc may already be active

        if self._acad_doc is None:
            raise RuntimeError(
                f"AutoCAD could not open the file: {abs_fp}"
            )

    def _send(self, cmd: str):
        """Send a command string to AutoCAD's active document."""
        self._acad_doc.SendCommand(cmd)

    # ── DWG → DXF helper (for parser pre-step) ───

    @staticmethod
    def export_dwg_to_dxf(dwg_path: str) -> str:
        """
        Open a DWG in AutoCAD and save it as DXF.
        Returns the path of the exported DXF file.
        Used by main.py before handing off to the parser.
        """
        pythoncom.CoInitialize()
        try:
            acad = win32com.client.GetActiveObject("AutoCAD.Application")
        except Exception:
            acad = win32com.client.Dispatch("AutoCAD.Application")

        acad.Visible = True
        abs_dwg = os.path.abspath(dwg_path)
        acad_doc = acad.Documents.Open(abs_dwg)

        dxf_path = abs_dwg.rsplit('.', 1)[0] + '_acad_export.dxf'
        # SaveAs format 61 = R2010 DXF (compatible with ezdxf)
        acad_doc.SaveAs(dxf_path, 61)

        return dxf_path

    # ── Render ────────────────────────────────

    def render_crop(
        self,
        bbox: Tuple[float, float, float, float],
        output_path: str,
        padding_factor: float = 1.20,
        temp_dir: str = 'temp_imgs',
    ) -> str:
        self._connect()
        if self._acad_doc is None:
            raise RuntimeError("AutoCAD document not available — check connection errors above")

        x_min, y_min, x_max, y_max = bbox
        cx = (x_min + x_max) / 2
        cy = (y_min + y_max) / 2
        hw = (x_max - x_min) / 2 * padding_factor
        hh = (y_max - y_min) / 2 * padding_factor

        zx0 = cx - hw
        zy0 = cy - hh
        zx1 = cx + hw
        zy1 = cy + hh

        os.makedirs(temp_dir, exist_ok=True)
        abs_out = os.path.abspath(output_path)

        # 1. Zoom to window
        self._send(f"_ZOOM W {zx0},{zy0} {zx1},{zy1}\n")
        time.sleep(0.3)   # let AutoCAD settle

        # 2. Export current viewport as PNG
        #    -SAVEIMG <format> <filename>
        #    The path must not have an extension — AutoCAD appends it.
        base_no_ext = abs_out.rsplit('.', 1)[0]
        self._send(f'-SAVEIMG\nPNG\n"{base_no_ext}"\n')
        time.sleep(0.5)

        # AutoCAD appends .png (lowercase) — normalise
        candidate = base_no_ext + '.png'
        if os.path.exists(candidate) and not os.path.exists(abs_out):
            os.rename(candidate, abs_out)

        if not os.path.exists(abs_out):
            raise RuntimeError(
                f"AutoCAD did not produce image at: {abs_out}\n"
                "Try increasing sleep times or check AutoCAD -SAVEIMG behaviour."
            )

        return output_path

    def close(self):
        # Do NOT quit AutoCAD — user might still have it open.
        # Just release our reference.
        self._acad_doc = None
        self._acad     = None
        self._connected = False
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
