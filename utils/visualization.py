"""
utils/visualization.py
----------------------
Overlay detected geometry on the original image for debugging and QA.

Provides:
  * :func:`draw_detections`  — annotate a BGR image with all detected shapes
  * :func:`show_preview`     — display the annotated image in an OpenCV window
  * :func:`save_debug_image` — write the annotated image to disk
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from modules.detection import DetectedArc, DetectedCircle, DetectedLine, DetectionResult

logger = logging.getLogger(__name__)

# Default colour palette (BGR)
COLOR_LINE   = (0, 255,   0)   # green
COLOR_CIRCLE = (255,  0,   0)  # blue
COLOR_ARC    = (0, 165, 255)   # orange
COLOR_POINT  = (0,   0, 255)   # red  (endpoint dots)


def draw_detections(
    bgr_image: np.ndarray,
    result: DetectionResult,
    *,
    line_color: Tuple[int, int, int] = COLOR_LINE,
    circle_color: Tuple[int, int, int] = COLOR_CIRCLE,
    arc_color: Tuple[int, int, int] = COLOR_ARC,
    thickness: int = 2,
    draw_endpoints: bool = True,
    draw_labels: bool = False,
) -> np.ndarray:
    """
    Return a *copy* of *bgr_image* annotated with detected geometry.

    Parameters
    ----------
    bgr_image : np.ndarray
        Original BGR image (not mutated).
    result : DetectionResult
        Output from the detection (or cleanup) stage.
    draw_endpoints : bool
        Draw small circles at line segment endpoints.
    draw_labels : bool
        Draw small index labels next to each entity.
    """
    canvas = bgr_image.copy()
    h = canvas.shape[0]

    # ---- Lines -----------------------------------------------------------
    for i, ln in enumerate(result.lines):
        pt1 = (int(round(ln.x1)), int(round(ln.y1)))
        pt2 = (int(round(ln.x2)), int(round(ln.y2)))
        cv2.line(canvas, pt1, pt2, line_color, thickness)

        if draw_endpoints:
            cv2.circle(canvas, pt1, 3, COLOR_POINT, -1)
            cv2.circle(canvas, pt2, 3, COLOR_POINT, -1)

        if draw_labels:
            mx = (pt1[0] + pt2[0]) // 2
            my = (pt1[1] + pt2[1]) // 2
            cv2.putText(
                canvas, f"L{i}", (mx, my),
                cv2.FONT_HERSHEY_SIMPLEX, 0.35, line_color, 1, cv2.LINE_AA,
            )

    # ---- Circles ---------------------------------------------------------
    for i, c in enumerate(result.circles):
        centre = (int(round(c.cx)), int(round(c.cy)))
        radius = max(1, int(round(c.radius)))
        cv2.circle(canvas, centre, radius, circle_color, thickness)
        # Small cross at centre
        cv2.drawMarker(canvas, centre, circle_color, cv2.MARKER_CROSS, 10, 1)

        if draw_labels:
            cv2.putText(
                canvas, f"C{i}", (centre[0] + radius + 2, centre[1]),
                cv2.FONT_HERSHEY_SIMPLEX, 0.35, circle_color, 1, cv2.LINE_AA,
            )

    # ---- Arcs ------------------------------------------------------------
    for i, arc in enumerate(result.arcs):
        centre = (int(round(arc.cx)), int(round(arc.cy)))
        axes = (max(1, int(round(arc.radius))), max(1, int(round(arc.radius))))
        # cv2.ellipse expects angles in degrees, clockwise from 3-o'clock
        cv2.ellipse(
            canvas, centre, axes,
            angle=0,
            startAngle=arc.start_angle_deg,
            endAngle=arc.end_angle_deg,
            color=arc_color,
            thickness=thickness,
        )

        if draw_labels:
            lx = int(arc.cx + arc.radius * 1.1)
            ly = int(arc.cy)
            cv2.putText(
                canvas, f"A{i}", (lx, ly),
                cv2.FONT_HERSHEY_SIMPLEX, 0.35, arc_color, 1, cv2.LINE_AA,
            )

    # ---- Legend ----------------------------------------------------------
    _draw_legend(canvas, len(result.lines), len(result.circles), len(result.arcs))

    return canvas


def show_preview(canvas: np.ndarray, window_title: str = "Detection Preview") -> None:
    """
    Display the annotated image in a resizable OpenCV window.
    Press any key to close.
    """
    cv2.namedWindow(window_title, cv2.WINDOW_NORMAL)
    cv2.imshow(window_title, canvas)
    logger.info("Preview window open — press any key to continue.")
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def save_debug_image(canvas: np.ndarray, output_dxf_path: str | Path) -> Path:
    """
    Save the annotated image next to the DXF output.

    The filename mirrors the DXF but with ``_debug.png`` suffix.
    Returns the path of the saved image.
    """
    dxf_path = Path(output_dxf_path)
    debug_path = dxf_path.with_name(dxf_path.stem + "_debug.png")
    debug_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(debug_path), canvas)
    logger.info("Debug image saved → %s", debug_path)
    return debug_path


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _draw_legend(
    canvas: np.ndarray,
    n_lines: int,
    n_circles: int,
    n_arcs: int,
) -> None:
    """Draw a small stats legend in the top-left corner."""
    items = [
        (f"Lines:   {n_lines}",   COLOR_LINE),
        (f"Circles: {n_circles}", COLOR_CIRCLE),
        (f"Arcs:    {n_arcs}",    COLOR_ARC),
    ]
    x, y0 = 10, 20
    for text, color in items:
        cv2.putText(
            canvas, text, (x, y0),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA,
        )
        y0 += 18
