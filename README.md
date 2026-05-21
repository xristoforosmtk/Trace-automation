# RevCloud Extractor

Αυτοματοποιημένη εξαγωγή Revision Clouds από AutoCAD σχέδια (.dxf / .dwg) σε Word document.

---

## Εγκατάσταση (dev machine — χωρίς AutoCAD)

```bash
pip install -r requirements.txt
```

> **Σημείωση:** Αν εμφανιστεί σφάλμα για `ezdxf[draw]`, τρέξε:
> ```bash
> pip install "ezdxf[draw]" python-docx Pillow matplotlib
> ```

---

## Εγκατάσταση (production machine — με AutoCAD)

```bash
pip install -r requirements.txt
pip install pywin32
```

---

## Εκκίνηση

```bash
python main.py
```

---

## Τι κάνει η εφαρμογή

1. **Browse** — επιλέγεις `.dxf` (dev) ή `.dwg` (production με AutoCAD)
2. **Auto-detect layers** — βρίσκει όλα τα layers με `RevcloudProps` xdata
3. **Select layers** — επιλέγεις ποια revision layers θες στο output
4. **RUN** — για κάθε revision cloud:
   - Βρίσκει το πλησιέστερο `Fr.XX` label από τα TEXT/MTEXT entities
   - Κάνει crop +20% γύρω από το bounding box του cloud
   - Αποθηκεύει PNG στον `temp_imgs/` φάκελο
5. **Word document** — `{drawing_name}_revisions.docx` στον output folder
   - Μία σελίδα ανά cloud
   - Frame number + screenshot

---

## Renderer modes

| Mode | Πότε ενεργοποιείται | Ποιότητα |
|---|---|---|
| **matplotlib** | Χωρίς AutoCAD / χωρίς pywin32 | Καλή (dev & testing) |
| **AutoCAD COM** | Με AutoCAD + pywin32 εγκατεστημένο | Pixel-perfect |

---

## Δομή αρχείων

```
revcloud_extractor/
├── main.py           ← GUI entry point
├── parser.py         ← DXF parsing + Fr.XX detection
├── renderer.py       ← abstract base + auto-detect factory
├── renderer_mpl.py   ← matplotlib renderer (dev)
├── renderer_acad.py  ← AutoCAD COM renderer (production)
├── word_gen.py       ← Word document generation
├── config.py         ← ρυθμίσεις (padding, DPI, κλπ)
└── requirements.txt
```

---

## Ρυθμίσεις (config.py)

| Παράμετρος | Default | Περιγραφή |
|---|---|---|
| `PADDING_FACTOR` | `1.20` | 20% padding γύρω από κάθε cloud |
| `DPI` | `150` | Ανάλυση render (matplotlib) |
| `WORD_IMAGE_WIDTH_CM` | `23` | Πλάτος εικόνας στο Word (A4 landscape) |
| `FRAME_SEARCH_RADIUS` | `None` | Ακτίνα αναζήτησης Fr.XX (None = χωρίς όριο) |

---

## Γνωστοί περιορισμοί

- **DWG χωρίς AutoCAD:** Δεν υποστηρίζεται. Μετατρέψτε σε DXF πρώτα.
- **AutoCAD COM `-SAVEIMG`:** Μπορεί να χρειαστεί fine-tuning των `time.sleep()` delays για πολύ αργά μηχανήματα.
- **XRefs:** Revision clouds μέσα σε XRef blocks δεν εντοπίζονται (nested blocks). Αν χρειαστεί, προσθέτουμε XRef flatten step.
