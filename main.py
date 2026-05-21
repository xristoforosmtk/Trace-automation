# ─────────────────────────────────────────────
#  RevCloud Extractor — Main GUI
#  Run:  python main.py
# ─────────────────────────────────────────────

import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Dict, List, Optional

import config
from parser import parse_file, RevisionCloud
from word_gen import create_word_report, _img_filename


class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("RevCloud Extractor  v1.0")
        self.geometry("640x560")
        self.resizable(False, False)

        # ── State ──────────────────────────────
        self.filepath_var   = tk.StringVar()
        self.output_var     = tk.StringVar()
        self.layer_vars:     Dict[str, tk.BooleanVar] = {}
        self.clouds_by_layer: Dict[str, List[RevisionCloud]] = {}
        self.doc            = None
        self._renderer      = None      # kept alive across render calls

        self._build_ui()

    # ── UI Construction ───────────────────────

    def _build_ui(self):
        S = {'padx': 12, 'pady': 5}

        # File row
        file_frame = ttk.LabelFrame(self, text="Drawing (.dxf or .dwg)")
        file_frame.pack(fill='x', **S)
        ttk.Entry(file_frame, textvariable=self.filepath_var, width=60,
                  state='readonly').pack(side='left', padx=6, pady=6)
        ttk.Button(file_frame, text="Browse…",
                   command=self._browse_file).pack(side='left')

        # Output row
        out_frame = ttk.LabelFrame(self, text="Output Folder")
        out_frame.pack(fill='x', **S)
        ttk.Entry(out_frame, textvariable=self.output_var,
                  width=60).pack(side='left', padx=6, pady=6)
        ttk.Button(out_frame, text="Browse…",
                   command=self._browse_output).pack(side='left')

        # Layer checkboxes (dynamic)
        self.layer_outer = ttk.LabelFrame(
            self, text="Detected Revision Layers  (select to include)")
        self.layer_outer.pack(fill='x', **S)
        self._layer_inner = ttk.Frame(self.layer_outer)
        self._layer_inner.pack(fill='x', padx=8, pady=6)
        ttk.Label(self._layer_inner,
                  text="Load a file to detect layers…",
                  foreground='grey').pack(anchor='w')

        # Progress
        prog_frame = ttk.LabelFrame(self, text="Progress")
        prog_frame.pack(fill='x', **S)
        self.progress = ttk.Progressbar(
            prog_frame, mode='determinate', length=580)
        self.progress.pack(padx=8, pady=(6, 2))
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(prog_frame, textvariable=self.status_var,
                  foreground='#444').pack(pady=(0, 6))

        # Run button
        self.run_btn = ttk.Button(
            self, text="  ▶  RUN  ", command=self._run, state='disabled')
        self.run_btn.pack(pady=14)

        # Renderer info label
        self.renderer_var = tk.StringVar(value=self._detect_renderer_label())
        ttk.Label(self, textvariable=self.renderer_var,
                  foreground='grey', font=('TkDefaultFont', 8)).pack()

    # ── Renderer detection label ──────────────

    @staticmethod
    def _detect_renderer_label() -> str:
        try:
            import win32com.client  # noqa: F401
            return "Renderer: AutoCAD COM  (production mode)"
        except ImportError:
            return "Renderer: matplotlib  (dev mode — DXF only)"

    # ── File browsing ─────────────────────────

    def _browse_file(self):
        path = filedialog.askopenfilename(
            title="Select drawing",
            filetypes=[
                ("CAD files", "*.dxf *.dwg"),
                ("DXF", "*.dxf"),
                ("DWG", "*.dwg"),
            ],
        )
        if not path:
            return

        ext = os.path.splitext(path)[1].lower()

        if ext == '.dwg':
            self._load_dwg(path)
        else:
            self.filepath_var.set(path)
            if not self.output_var.get():
                self.output_var.set(os.path.dirname(path))
            self._load_dxf(path)

    def _load_dwg(self, dwg_path: str):
        """Convert DWG → DXF via AutoCAD COM, then load."""
        try:
            from renderer_acad import AutoCADRenderer
        except ImportError:
            messagebox.showerror(
                "AutoCAD required",
                "DWG files need AutoCAD COM (pywin32).\n"
                "Either install pywin32 on a machine with AutoCAD,\n"
                "or convert the file to DXF manually first.",
            )
            return

        self._set_status("Converting DWG via AutoCAD…")
        self.update()
        try:
            dxf_path = AutoCADRenderer.export_dwg_to_dxf(dwg_path)
            self.filepath_var.set(dxf_path)
            if not self.output_var.get():
                self.output_var.set(os.path.dirname(dwg_path))
            self._load_dxf(dxf_path)
        except Exception as exc:
            messagebox.showerror("DWG conversion failed", str(exc))
            self._set_status("Error")

    def _load_dxf(self, path: str):
        self._set_status("Parsing file…")
        self.update()
        try:
            self.doc, clouds, self.clouds_by_layer = parse_file(path)
        except Exception as exc:
            messagebox.showerror("Parse error", str(exc))
            self._set_status("Error loading file")
            return

        self._populate_layers(self.clouds_by_layer)
        n_layers = len(self.clouds_by_layer)
        n_clouds = len(clouds)
        self._set_status(
            f"Loaded: {n_clouds} revision clouds across {n_layers} layer(s)"
        )
        self.run_btn.config(state='normal')

    # ── Layer checkboxes ──────────────────────

    def _populate_layers(self, clouds_by_layer: dict):
        for w in self._layer_inner.winfo_children():
            w.destroy()
        self.layer_vars = {}

        if not clouds_by_layer:
            ttk.Label(self._layer_inner,
                      text="No revision clouds found.",
                      foreground='red').pack(anchor='w')
            return

        for layer in sorted(clouds_by_layer):
            n   = len(clouds_by_layer[layer])
            var = tk.BooleanVar(value=True)
            self.layer_vars[layer] = var
            ttk.Checkbutton(
                self._layer_inner,
                text=f"{layer}   ({n} cloud{'s' if n != 1 else ''})",
                variable=var,
            ).pack(anchor='w', pady=1)

    def _browse_output(self):
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            self.output_var.set(path)

    # ── Run ───────────────────────────────────

    def _run(self):
        selected = [l for l, v in self.layer_vars.items() if v.get()]
        if not selected:
            messagebox.showwarning("No layers selected",
                                   "Tick at least one layer to process.")
            return
        if not self.output_var.get():
            messagebox.showwarning("No output folder",
                                   "Please choose an output folder.")
            return

        self.run_btn.config(state='disabled')
        self.progress['value'] = 0
        t = threading.Thread(target=self._process,
                             args=(selected,), daemon=True)
        t.start()

    def _process(self, selected_layers: List[str]):
        from renderer import get_renderer

        filepath   = self.filepath_var.get()
        output_dir = self.output_var.get()
        temp_dir   = os.path.join(output_dir, config.TEMP_DIR)
        os.makedirs(temp_dir, exist_ok=True)

        total = sum(
            len(self.clouds_by_layer.get(l, [])) for l in selected_layers
        )
        done  = 0

        renderer = get_renderer(filepath, self.doc)
        self._renderer = renderer   # keep reference

        try:
            for layer in selected_layers:
                clouds = self.clouds_by_layer.get(layer, [])
                for cloud in clouds:
                    self._set_status(
                        f"Rendering  {layer}  cloud {cloud.index + 1}/{len(clouds)}"
                        f"  (Fr. {cloud.frame_number or '?'})"
                    )

                    img_name = _img_filename(layer, cloud.index)
                    img_path = os.path.join(temp_dir, img_name)

                    try:
                        renderer.render_crop(
                            bbox           = cloud.padded_bbox,
                            output_path    = img_path,
                            padding_factor = config.PADDING_FACTOR,
                            temp_dir       = temp_dir,
                        )
                    except Exception as exc:
                        print(f"[warn] render failed for {img_name}: {exc}")

                    done += 1
                    self._set_progress(done / total * 100)

            # ── Word document ─────────────────
            self._set_status("Generating Word document…")
            drawing_name = os.path.splitext(
                os.path.basename(filepath)
            )[0]
            docx_path = os.path.join(
                output_dir, f"{drawing_name}_revisions.docx"
            )
            create_word_report(
                clouds_by_layer  = self.clouds_by_layer,
                selected_layers  = selected_layers,
                image_dir        = temp_dir,
                output_path      = docx_path,
                drawing_name     = drawing_name,
            )

            self._set_status(f"✓ Done → {docx_path}")
            self._set_progress(100)
            self.after(0, lambda: messagebox.showinfo(
                "Done",
                f"Word document saved:\n{docx_path}"
            ))

        except Exception as exc:
            import traceback
            traceback.print_exc()
            self._set_status(f"Error: {exc}")
            self.after(0, lambda: messagebox.showerror("Error", str(exc)))

        finally:
            renderer.close()
            self._renderer = None
            self.after(0, lambda: self.run_btn.config(state='normal'))

    # ── Thread-safe UI updates ────────────────

    def _set_status(self, msg: str):
        self.after(0, lambda: self.status_var.set(msg))

    def _set_progress(self, val: float):
        self.after(0, lambda: self.progress.configure(value=val))


# ── Entry point ───────────────────────────────

if __name__ == '__main__':
    app = App()
    app.mainloop()
