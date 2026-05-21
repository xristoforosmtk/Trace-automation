# ─────────────────────────────────────────────
#  RevCloud Extractor — Configuration
# ─────────────────────────────────────────────

# Crop padding: 1.20 = 20% larger than revision cloud bbox on each side
PADDING_FACTOR = 1.20

# Render resolution for matplotlib (dev mode)
DPI = 150

# Word document image width in cm (A4 landscape usable width ≈ 25cm)
WORD_IMAGE_WIDTH_CM = 23

# Temp folder name (created under output folder at runtime)
TEMP_DIR = "temp_imgs"

# Frame label search: None = no distance limit (always find nearest Fr.XX)
# Set a number (in drawing units) to restrict search radius
FRAME_SEARCH_RADIUS = None

# Full render figure size in inches (matplotlib dev renderer)
# Larger = more detail but slower + more RAM
FULL_RENDER_WIDTH_IN  = 50
FULL_RENDER_HEIGHT_IN = 35
