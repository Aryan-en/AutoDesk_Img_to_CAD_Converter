"""
modules/vectorization.py
------------------------
Stage 4 of the pipeline: clean geometry → DXF / SVG output files.

DXF export
----------
Uses the ``ezdxf`` library.  Each geometry type goes onto its own named layer
so the user can control visibility in Fusion 360.

  Lines   → LINES   layer, DXF LINE entities
  Circles → CIRCLES layer, DXF CIRCLE entities
  Arcs    → ARCS    layer, DXF ARC entities

SVG export
----------
Uses ``svgwrite``.  Coordinates are flipped vertically because SVG uses a
top-left origin (y increases downward) whereas DXF uses bottom-left (y
increases upward).  The flip is applied relative to the bounding-box height
so both outputs represent the same geometry.

Fusion 360 import tip
---------------------
  File → Open → select .dxf → set units to match your scale (mm / inches).
  The sketch will appear in the *Imported* group in the browser.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Optional

import ezdxf
from ezdxf.document import Drawing

from config import VectorizationConfig
from modules.detection import DetectedArc, DetectedCircle, DetectedLine, DetectionResult

logger = logging.getLogger(__name__)


class Vectorizer:
    """
    Converts a :class:`~modules.detection.DetectionResult` into DXF and/or
    SVG files.

    Parameters
    ----------
    cfg : VectorizationConfig
    """

    def __init__(self, cfg: VectorizationConfig) -> None:
        self.cfg = cfg

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def export_dxf(self, result: DetectionResult, output_path: str | Path) -> Path:
        """
        Write a DXF file and return its resolved :class:`~pathlib.Path`.

        Raises
        ------
        ValueError
            If no geometry was found to export.
        """
        total = len(result.lines) + len(result.circles) + len(result.arcs)
        if total == 0:
            raise ValueError(
                "No geometry to export.  The detection stage found nothing — "
                "try adjusting preprocessing or detection thresholds."
            )

        doc = self._build_dxf(result)
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.saveas(str(out))
        logger.info("DXF saved → %s  (%d entities)", out, total)
        return out

    def export_svg(
        self,
        result: DetectionResult,
        output_path: str | Path,
        image_width: int,
        image_height: int,
    ) -> Path:
        """
        Write an SVG file and return its resolved :class:`~pathlib.Path`.

        Parameters
        ----------
        image_width, image_height : int
            Original image dimensions (pixels) used to set the SVG viewBox.
        """
        try:
            import svgwrite  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "svgwrite is required for SVG export.  "
                "Install it with: pip install svgwrite"
            ) from exc

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        dwg = svgwrite.Drawing(
            str(out),
            size=(f"{image_width}px", f"{image_height}px"),
            viewBox=f"0 0 {image_width} {image_height}",
        )

        cfg = self.cfg
        stroke_attrs = {
            "stroke": cfg.svg_stroke_color,
            "stroke_width": cfg.svg_stroke_width,
            "fill": "none",
        }

        # Background rectangle
        dwg.add(dwg.rect(
            insert=(0, 0),
            size=(image_width, image_height),
            fill=cfg.svg_background,
        ))

        h = float(image_height)  # used for y-flip

        # Lines
        for ln in result.lines:
            dwg.add(dwg.line(
                start=(ln.x1, h - ln.y1),
                end=(ln.x2, h - ln.y2),
                **stroke_attrs,
            ))

        # Circles
        for c in result.circles:
            dwg.add(dwg.circle(
                center=(c.cx, h - c.cy),
                r=c.radius,
                **stroke_attrs,
            ))

        # Arcs — SVG arcs use path commands
        for arc in result.arcs:
            path_d = _svg_arc_path(arc, h)
            dwg.add(dwg.path(d=path_d, **stroke_attrs))

        dwg.save()
        logger.info("SVG saved → %s", out)
        return out

    # ------------------------------------------------------------------
    # DXF internals
    # ------------------------------------------------------------------

    def _build_dxf(self, result: DetectionResult) -> Drawing:
        cfg = self.cfg
        doc = ezdxf.new(dxfversion=cfg.dxf_version)
        msp = doc.modelspace()

        # Create layers (colour codes follow AutoCAD ACI standard)
        doc.layers.add(cfg.layer_lines,   color=7)   # white / black
        doc.layers.add(cfg.layer_circles, color=1)   # red
        doc.layers.add(cfg.layer_arcs,    color=3)   # green

        # Lines
        for ln in result.lines:
            msp.add_line(
                start=(ln.x1, -ln.y1),   # negate Y: image y-down → DXF y-up
                end=(ln.x2, -ln.y2),
                dxfattribs={"layer": cfg.layer_lines},
            )

        # Circles
        for c in result.circles:
            msp.add_circle(
                center=(c.cx, -c.cy, 0),
                radius=c.radius,
                dxfattribs={"layer": cfg.layer_circles},
            )

        # Arcs
        for arc in result.arcs:
            # DXF ARC angles are measured counter-clockwise from the positive
            # X axis.  After y-flip the angular direction reverses.
            start_a = (360 - arc.end_angle_deg) % 360
            end_a   = (360 - arc.start_angle_deg) % 360
            msp.add_arc(
                center=(arc.cx, -arc.cy, 0),
                radius=arc.radius,
                start_angle=start_a,
                end_angle=end_a,
                dxfattribs={"layer": cfg.layer_arcs},
            )

        return doc


# ---------------------------------------------------------------------------
# SVG helper
# ---------------------------------------------------------------------------

def _svg_arc_path(arc: DetectedArc, image_height: float) -> str:
    """
    Build an SVG path ``d`` attribute for an arc.

    SVG arcs are expressed as an elliptical arc command (A).
    """
    cx, cy = arc.cx, image_height - arc.cy
    r = arc.radius
    # Convert start / end angles (image coords) to SVG coords (y-flipped)
    start_rad = math.radians(arc.start_angle_deg)
    end_rad   = math.radians(arc.end_angle_deg)

    x1 = cx + r * math.cos(start_rad)
    y1 = cy - r * math.sin(start_rad)   # SVG y is flipped
    x2 = cx + r * math.cos(end_rad)
    y2 = cy - r * math.sin(end_rad)

    span = arc.end_angle_deg - arc.start_angle_deg
    large_arc = 1 if span > 180 else 0

    return f"M {x1:.3f},{y1:.3f} A {r:.3f},{r:.3f} 0 {large_arc},0 {x2:.3f},{y2:.3f}"
