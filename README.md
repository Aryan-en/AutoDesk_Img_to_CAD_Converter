# AutoDesk Image-to-CAD Converter

Convert a screenshot or photo of a 2D technical drawing into a **DXF file** that can be imported directly into **Autodesk Fusion 360** as an editable sketch.

---

## Table of Contents

- [Features](#features)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [CLI Reference](#cli-reference)
- [Pipeline Architecture](#pipeline-architecture)
- [Tuning Guide](#tuning-guide)
- [Importing into Fusion 360](#importing-into-fusion-360)
- [Future Improvements](#future-improvements)

---

## Features

| Capability | Detail |
|---|---|
| Line detection | Probabilistic Hough Transform — handles noisy/scanned drawings |
| Circle detection | Hough Circle Transform with configurable radius bounds |
| Arc detection | Optional contour-based arc extraction |
| Geometry cleanup | Endpoint snapping, short-segment pruning, collinear merge |
| Scale calibration | Pixel-to-mm factor via `--scale` |
| DXF export | Layered DXF (R2010) via **ezdxf** — Fusion 360 ready |
| SVG export | Optional SVG via **svgwrite** |
| Debug visualisation | Annotated PNG showing every detected entity |
| Full CLI | All parameters exposed via `argparse` |

---

## Project Structure

```
AutoDesk_Img_to_CAD_Converter/
│
├── main.py               # CLI entry point & pipeline orchestrator
├── config.py             # All tunable parameters (dataclasses)
├── requirements.txt
│
├── modules/
│   ├── preprocessing.py  # Stage 1 — load → grayscale → blur → Canny → dilate
│   ├── detection.py      # Stage 2 — Hough line + circle + arc detection
│   ├── cleanup.py        # Stage 3 — snap, merge, scale, denoise
│   └── vectorization.py  # Stage 4 — DXF / SVG output via ezdxf / svgwrite
│
├── utils/
│   └── visualization.py  # Annotated overlay + preview + debug image
│
├── examples/
│   └── generate_sample.py  # Generates a synthetic test drawing
│
└── outputs/              # Default output directory (DXF, SVG, debug PNG)
```

---

## Prerequisites

- Python **3.9+**
- pip

Tested on Windows 10/11, macOS 13+, Ubuntu 22.04.

---

## Installation

```bash
# 1. Clone / download the project
cd AutoDesk_Img_to_CAD_Converter

# 2. Create a virtual environment (recommended)
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Quick Start

### Step 1 — Generate a sample drawing (optional)

```bash
python examples/generate_sample.py
# → examples/sample_drawing.png
```

### Step 2 — Run the conversion

```bash
python main.py --input examples/sample_drawing.png --output outputs/result.dxf
```

You will see output like:

```
10:42:01 [INFO    ] pipeline — === Stage 1: Preprocessing ===
10:42:01 [INFO    ] pipeline — === Stage 2: Detection ===
10:42:01 [INFO    ] modules.detection — Detected — lines: 24, circles: 3, arcs: 0
10:42:01 [INFO    ] pipeline — === Stage 3: Cleanup ===
10:42:01 [INFO    ] modules.cleanup — Cleanup: lines 24 → 14 (removed 4, merged 6)
10:42:01 [INFO    ] pipeline — === Stage 4: Vectorisation ===
10:42:01 [INFO    ] modules.vectorization — DXF saved → outputs/result.dxf  (17 entities)
10:42:01 [INFO    ] utils.visualization — Debug image saved → outputs/result_debug.png
10:42:01 [INFO    ] pipeline — Done in 0.18s  |  Detected — lines: 14, circles: 3, arcs: 0
```

### Step 3 — Open `outputs/result_debug.png`

Inspect the annotated image to verify detections before opening the DXF.

### Step 4 — Import into Fusion 360

See [Importing into Fusion 360](#importing-into-fusion-360).

---

## CLI Reference

```
usage: img2cad [-h] --input PATH [--output PATH] [--svg] [--preview]
               [--no-debug-image] [--scale PX_PER_MM]
               [--blur-kernel K] [--canny-low N] [--canny-high N]
               [--hough-threshold N] [--min-line-length PX]
               [--max-line-gap PX] [--circle-dp DP]
               [--circle-min-dist PX] [--circle-param2 N]
               [--arcs] [--snap-threshold PX] [--merge-angle-tol DEG]
               [--merge-dist-tol PX] [--min-segment PX] [--verbose]
```

### Common examples

```bash
# Basic
python main.py -i drawing.png -o outputs/result.dxf

# Also export SVG + open preview window
python main.py -i drawing.png -o outputs/result.dxf --svg --preview

# Scale: image was scanned at 96 DPI, drawing unit = 1 inch
# → 96 px = 25.4 mm → scale = 96/25.4 ≈ 3.78
python main.py -i drawing.png -o outputs/result.dxf --scale 3.78

# Enable arc detection, lower thresholds for faint lines
python main.py -i drawing.png -o outputs/result.dxf \
    --arcs --canny-low 30 --canny-high 100 --hough-threshold 50

# Verbose debug logging
python main.py -i drawing.png -o outputs/result.dxf --verbose
```

### Parameter reference

| Flag | Default | Description |
|---|---|---|
| `--input` / `-i` | required | Input image path |
| `--output` / `-o` | `outputs/output.dxf` | Output DXF path |
| `--svg` | off | Also write SVG |
| `--preview` | off | Show OpenCV preview window |
| `--no-debug-image` | off | Skip saving debug PNG |
| `--scale` | `1.0` | Pixels per mm calibration factor |
| `--blur-kernel` | `5` | Gaussian kernel size (must be odd) |
| `--canny-low` | `50` | Canny lower threshold |
| `--canny-high` | `150` | Canny upper threshold |
| `--hough-threshold` | `80` | Hough line vote threshold |
| `--min-line-length` | `30` | Minimum line length (px) |
| `--max-line-gap` | `10` | Max gap to bridge (px) |
| `--circle-dp` | `1.2` | Circle accumulator resolution |
| `--circle-min-dist` | `30` | Min distance between circle centres (px) |
| `--circle-param2` | `30` | Circle accumulator threshold |
| `--arcs` | off | Enable arc detection |
| `--snap-threshold` | `8.0` | Endpoint snap radius (px) |
| `--merge-angle-tol` | `5.0` | Angle tolerance for line merging (°) |
| `--merge-dist-tol` | `6.0` | Distance tolerance for line merging (px) |
| `--min-segment` | `10.0` | Remove segments shorter than this (px) |
| `--verbose` / `-v` | off | Debug logging |

---

## Pipeline Architecture

```
Input Image
    │
    ▼
┌─────────────────────────────┐
│  Stage 1: Preprocessing     │  preprocessing.py
│  grayscale → blur → Canny   │
│  → dilate                   │
└────────────┬────────────────┘
             │  edge map + gray image
             ▼
┌─────────────────────────────┐
│  Stage 2: Detection         │  detection.py
│  HoughLinesP + HoughCircles │
│  + optional arc detection   │
└────────────┬────────────────┘
             │  DetectionResult (raw)
             ▼
┌─────────────────────────────┐
│  Stage 3: Cleanup           │  cleanup.py
│  prune → snap → merge       │
│  → scale                    │
└────────────┬────────────────┘
             │  DetectionResult (clean)
             ▼
┌─────────────────────────────┐
│  Stage 4: Vectorisation     │  vectorization.py
│  DXF (ezdxf) + SVG          │
│  (svgwrite)                 │
└────────────┬────────────────┘
             │
    ┌────────┴────────┐
    ▼                 ▼
output.dxf        output_debug.png
```

Every stage is configured through `config.py` dataclasses, and every parameter is exposed on the CLI in `main.py`.

---

## Tuning Guide

### No lines detected

- Lower `--canny-low` and `--canny-high` (try 30 / 100)
- Lower `--hough-threshold` (try 40–60)
- Increase `--max-line-gap` if drawing has dashed lines

### Too many false lines

- Raise `--hough-threshold`
- Raise `--min-line-length`
- Raise `--canny-low`

### Circles not detected / wrong radii

- Adjust `--circle-param2` (lower → more circles, but more false positives)
- Set `--circle-min-dist` to at least the diameter of the smallest expected circle
- Check that `--circle-dp` is between 1.0 and 2.0

### Lines are fragmented

- Lower `--max-line-gap`
- Raise `--merge-dist-tol` and lower `--merge-angle-tol`

### Scale / units are wrong in Fusion 360

- Measure a known dimension in the image (e.g. 200 px = 50 mm)
- Pass `--scale 4.0` (200 px / 50 mm = 4.0)
- Alternatively set units at import time in Fusion 360

---

## Importing into Fusion 360

1. Open Fusion 360.
2. Go to **File → Open** (or drag-and-drop the DXF).
3. Select `outputs/result.dxf`.
4. In the import dialog, set **Unit Type** to **mm** (or whatever matches your `--scale` setting).
5. The geometry appears as a **flat sketch** in the Browser under **Imported**.
6. Right-click the sketch → **Edit Sketch** to constrain and dimension it.

> **Tip:** Keep the layer structure — Fusion 360 will import each DXF layer (`LINES`, `CIRCLES`, `ARCS`) separately, making it easy to select and delete unwanted entities.

---

## Future Improvements

### Near-term (algorithmic)

- **Contour-based polygon detection** — detect rectangles and polygons directly from contours instead of relying on individual line segments merging correctly.
- **Dashed / centre-line filtering** — classify lines by their dash pattern and put them on a separate DXF layer.
- **Better arc reconstruction** — use RANSAC to robustly fit arcs to noisy edge fragments.
- **Dimension line removal** — detect and exclude arrows + text from the geometry output.
- **Perspective correction** — apply homography if the drawing was photographed at an angle.

### Medium-term (ML-assisted)

- **Deep edge detection** — replace Canny with a learned edge detector (e.g. DexiNed, HED) for dramatically better performance on low-contrast or hand-drawn inputs.
- **Semantic segmentation** — classify pixels as *line*, *circle*, *arc*, *text*, *dimension* before running geometry extraction, reducing false positives.
- **Symbol recognition** — detect standard engineering symbols (centre marks, datum triangles, surface finish callouts) and map them to DXF block insertions.

### Long-term (production)

- **REST API** — wrap the pipeline in a FastAPI service for integration with web / desktop tools.
- **Batch processing** — process entire directories of drawings in parallel.
- **Interactive correction UI** — let users add/remove/edit detected entities in a browser before exporting.
- **Parametric constraint inference** — detect symmetry, parallelism, and equal-length constraints and encode them in the DXF as sketch constraints (Fusion 360 supports this via the API).
