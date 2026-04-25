#!/usr/bin/env python3
"""
main.py
-------
CLI entry point for the Image-to-CAD conversion pipeline.

Usage examples
--------------
# Basic conversion
python main.py --input examples/drawing.png --output outputs/result.dxf

# Also export SVG + pop up a preview window
python main.py --input examples/drawing.png --output outputs/result.dxf \\
    --svg --preview

# Apply scale calibration (1 pixel = 0.5 mm → scale=2.0 px/mm)
python main.py --input examples/drawing.png --output outputs/result.dxf \\
    --scale 2.0

# Enable arc detection and increase detection sensitivity
python main.py --input examples/drawing.png --output outputs/result.dxf \\
    --arcs --canny-low 40 --canny-high 120 --hough-threshold 60
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from config import (
    CleanupConfig,
    DEFAULT_CONFIG,
    DetectionConfig,
    LineDetectionConfig,
    CircleDetectionConfig,
    PipelineConfig,
    PreprocessingConfig,
    VectorizationConfig,
)
from modules.cleanup import GeometryCleanup
from modules.detection import GeometryDetector
from modules.preprocessing import ImagePreprocessor
from modules.vectorization import Vectorizer
from utils.visualization import draw_detections, save_debug_image, show_preview


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)-8s] %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------

def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="img2cad",
        description=(
            "Convert a 2D technical drawing screenshot into a DXF/SVG file "
            "suitable for import into Autodesk Fusion 360."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    # I/O
    io = parser.add_argument_group("Input / Output")
    io.add_argument(
        "--input", "-i", required=True, metavar="PATH",
        help="Path to the input image (PNG, JPG, BMP, TIFF).",
    )
    io.add_argument(
        "--output", "-o", default="outputs/output.dxf", metavar="PATH",
        help="Path for the generated DXF file.",
    )

    # Export options
    export = parser.add_argument_group("Export options")
    export.add_argument(
        "--svg", action="store_true",
        help="Also export an SVG alongside the DXF.",
    )
    export.add_argument(
        "--preview", action="store_true",
        help="Show an OpenCV window with annotated detections.",
    )
    export.add_argument(
        "--no-debug-image", action="store_true",
        help="Do NOT save the annotated debug PNG.",
    )

    # Scale
    scale_grp = parser.add_argument_group("Scale calibration")
    scale_grp.add_argument(
        "--scale", type=float, default=1.0, metavar="PX_PER_MM",
        help=(
            "Pixels-per-mm calibration factor.  Set this if you know a "
            "reference length in the drawing (e.g. 200 px = 100 mm → "
            "scale=2.0).  Output DXF coordinates will be in mm."
        ),
    )

    # Preprocessing
    pre = parser.add_argument_group("Preprocessing")
    pre.add_argument("--blur-kernel", type=int, default=5, metavar="K",
                     help="Gaussian blur kernel size (odd integer).")
    pre.add_argument("--canny-low",  type=int, default=50,  metavar="N",
                     help="Canny lower threshold.")
    pre.add_argument("--canny-high", type=int, default=150, metavar="N",
                     help="Canny upper threshold.")

    # Detection
    det = parser.add_argument_group("Detection")
    det.add_argument("--hough-threshold", type=int, default=80, metavar="N",
                     help="Probabilistic Hough vote threshold for lines.")
    det.add_argument("--min-line-length", type=int, default=30, metavar="PX",
                     help="Minimum length (px) for a line segment.")
    det.add_argument("--max-line-gap",   type=int, default=10, metavar="PX",
                     help="Maximum gap (px) between segments to join.")
    det.add_argument("--circle-dp",      type=float, default=1.2,
                     help="Hough circle accumulator resolution ratio.")
    det.add_argument("--circle-min-dist", type=int, default=30, metavar="PX",
                     help="Minimum distance between circle centres.")
    det.add_argument("--circle-param2",  type=int, default=30,
                     help="Hough circle accumulator threshold.")
    det.add_argument("--arcs", action="store_true",
                     help="Enable arc detection (experimental, slower).")

    # Cleanup
    clean = parser.add_argument_group("Cleanup")
    clean.add_argument("--snap-threshold",   type=float, default=8.0, metavar="PX",
                       help="Endpoint snap radius (pixels).")
    clean.add_argument("--merge-angle-tol",  type=float, default=5.0, metavar="DEG",
                       help="Max angle difference for segment merging.")
    clean.add_argument("--merge-dist-tol",   type=float, default=6.0, metavar="PX",
                       help="Max perpendicular distance for segment merging.")
    clean.add_argument("--min-segment",      type=float, default=10.0, metavar="PX",
                       help="Discard segments shorter than this (pixels).")

    # Misc
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Enable debug logging.")

    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Config builder
# ---------------------------------------------------------------------------

def _build_config(args: argparse.Namespace) -> PipelineConfig:
    kernel = args.blur_kernel
    if kernel % 2 == 0:
        kernel += 1  # kernel must be odd

    return PipelineConfig(
        preprocessing=PreprocessingConfig(
            blur_kernel=(kernel, kernel),
            canny_low=args.canny_low,
            canny_high=args.canny_high,
        ),
        detection=DetectionConfig(
            lines=LineDetectionConfig(
                threshold=args.hough_threshold,
                min_line_length=args.min_line_length,
                max_line_gap=args.max_line_gap,
            ),
            circles=CircleDetectionConfig(
                dp=args.circle_dp,
                min_dist=args.circle_min_dist,
                param2=args.circle_param2,
            ),
        ),
        cleanup=CleanupConfig(
            snap_threshold=args.snap_threshold,
            merge_angle_tolerance_deg=args.merge_angle_tol,
            merge_distance_tolerance=args.merge_dist_tol,
            min_line_length=args.min_segment,
            scale_factor=args.scale,
        ),
        detect_arcs=args.arcs,
        export_svg=args.svg,
        show_preview=args.preview,
        save_debug_image=not args.no_debug_image,
    )


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------

def run_pipeline(cfg: PipelineConfig, input_path: str, output_path: str) -> None:
    t0 = time.perf_counter()
    logger = logging.getLogger("pipeline")

    # ── Stage 1: Preprocessing ────────────────────────────────────────────
    logger.info("=== Stage 1: Preprocessing ===")
    preprocessor = ImagePreprocessor(cfg.preprocessing)
    bgr_image = preprocessor.load(input_path)
    gray, edges = preprocessor.run(bgr_image)
    h, w = bgr_image.shape[:2]

    # ── Stage 2: Detection ────────────────────────────────────────────────
    logger.info("=== Stage 2: Detection ===")
    detector = GeometryDetector(cfg.detection, detect_arcs=cfg.detect_arcs)
    raw_result = detector.run(edges, gray)

    if len(raw_result.lines) + len(raw_result.circles) + len(raw_result.arcs) == 0:
        logger.error(
            "No geometry detected at all.  Suggestions:\n"
            "  • Lower --canny-low / --canny-high thresholds\n"
            "  • Lower --hough-threshold\n"
            "  • Increase image contrast before processing\n"
            "  • Check that the input image is a valid technical drawing"
        )
        sys.exit(1)

    # ── Stage 3: Cleanup ──────────────────────────────────────────────────
    logger.info("=== Stage 3: Cleanup ===")
    cleaner = GeometryCleanup(cfg.cleanup)
    clean_result = cleaner.run(raw_result)

    if len(clean_result.lines) + len(clean_result.circles) + len(clean_result.arcs) == 0:
        logger.error(
            "All geometry was removed during cleanup.\n"
            "  • Lower --min-segment to keep shorter lines\n"
            "  • Lower --merge-dist-tol / --merge-angle-tol\n"
            "  • Lower --snap-threshold"
        )
        sys.exit(1)

    # ── Stage 4: Vectorisation ────────────────────────────────────────────
    logger.info("=== Stage 4: Vectorisation ===")
    vec = Vectorizer(cfg.vectorization)
    dxf_path = vec.export_dxf(clean_result, output_path)

    if cfg.export_svg:
        svg_path = Path(output_path).with_suffix(".svg")
        vec.export_svg(clean_result, svg_path, image_width=w, image_height=h)

    # ── Visualization ─────────────────────────────────────────────────────
    if cfg.show_preview or cfg.save_debug_image:
        annotated = draw_detections(bgr_image, clean_result, draw_labels=True)
        if cfg.save_debug_image:
            save_debug_image(annotated, dxf_path)
        if cfg.show_preview:
            show_preview(annotated)

    elapsed = time.perf_counter() - t0
    logger.info(
        "Done in %.2fs  |  %s",
        elapsed, clean_result.summary(),
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    _setup_logging(args.verbose)
    cfg  = _build_config(args)
    run_pipeline(cfg, args.input, args.output)


if __name__ == "__main__":
    main()
