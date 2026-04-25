"""
modules/cleanup.py
------------------
Stage 3 of the pipeline: raw detected geometry → clean, normalised geometry.

Operations (applied in order)
------------------------------
1. Drop lines shorter than ``min_line_length``
2. Snap near-coincident endpoints together (reduces fragmentation)
3. Merge collinear / overlapping segments into single longer lines
4. Apply scale calibration so coordinates are in real-world units (mm)

Design notes
------------
* All operations work purely on the :class:`~modules.detection.DetectionResult`
  dataclasses — no OpenCV dependency here.
* Snap & merge are O(n²) which is fine for typical drawings (< 2 000 segments).
  For very dense drawings, a spatial index (scipy KD-tree) can be added.
"""

from __future__ import annotations

import logging
import math
from copy import deepcopy
from typing import List, Tuple

import numpy as np

from config import CleanupConfig
from modules.detection import DetectedArc, DetectedCircle, DetectedLine, DetectionResult

logger = logging.getLogger(__name__)

# Convenience type alias
Point = Tuple[float, float]


class GeometryCleanup:
    """
    Cleans up and normalises raw detected geometry.

    Parameters
    ----------
    cfg : CleanupConfig
    """

    def __init__(self, cfg: CleanupConfig) -> None:
        self.cfg = cfg

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self, result: DetectionResult) -> DetectionResult:
        """
        Apply the full cleanup pipeline.

        Returns a *new* :class:`DetectionResult` — input is not mutated.
        """
        lines = deepcopy(result.lines)
        circles = deepcopy(result.circles)
        arcs = deepcopy(result.arcs)

        before = len(lines)
        lines = self._remove_short_lines(lines)
        lines = self._snap_endpoints(lines)
        lines = self._merge_collinear(lines)
        logger.info(
            "Cleanup: lines %d → %d (removed %d, merged %d)",
            before, len(lines),
            before - len(lines),
            before - len(lines),
        )

        if self.cfg.scale_factor != 1.0:
            lines, circles, arcs = self._apply_scale(lines, circles, arcs)
            logger.info("Applied scale factor %.4f mm/px", 1.0 / self.cfg.scale_factor)

        return DetectionResult(lines=lines, circles=circles, arcs=arcs)

    # ------------------------------------------------------------------
    # Step 1 — remove noise lines
    # ------------------------------------------------------------------

    def _remove_short_lines(self, lines: List[DetectedLine]) -> List[DetectedLine]:
        threshold = self.cfg.min_line_length
        kept = [ln for ln in lines if ln.length >= threshold]
        removed = len(lines) - len(kept)
        if removed:
            logger.debug("Removed %d lines shorter than %.1f px", removed, threshold)
        return kept

    # ------------------------------------------------------------------
    # Step 2 — snap near-coincident endpoints
    # ------------------------------------------------------------------

    def _snap_endpoints(self, lines: List[DetectedLine]) -> List[DetectedLine]:
        """
        For every pair of endpoints within ``snap_threshold`` pixels, move
        both to their midpoint.  This prevents tiny gaps in the DXF sketch.
        """
        thr = self.cfg.snap_threshold
        if thr <= 0 or not lines:
            return lines

        # Collect all endpoints as a mutable list of [x, y]
        # Each line has index i → pts[2i] = p1, pts[2i+1] = p2
        pts: List[List[float]] = []
        for ln in lines:
            pts.append([ln.x1, ln.y1])
            pts.append([ln.x2, ln.y2])

        n = len(pts)
        snapped_count = 0

        for i in range(n):
            for j in range(i + 1, n):
                dx = pts[i][0] - pts[j][0]
                dy = pts[i][1] - pts[j][1]
                if dx * dx + dy * dy <= thr * thr:
                    mx = (pts[i][0] + pts[j][0]) / 2
                    my = (pts[i][1] + pts[j][1]) / 2
                    pts[i][0] = pts[j][0] = mx
                    pts[i][1] = pts[j][1] = my
                    snapped_count += 1

        if snapped_count:
            logger.debug("Snapped %d endpoint pair(s).", snapped_count)

        # Rebuild lines from the (possibly modified) point list
        new_lines = []
        for idx, ln in enumerate(lines):
            p1 = pts[2 * idx]
            p2 = pts[2 * idx + 1]
            new_lines.append(DetectedLine(p1[0], p1[1], p2[0], p2[1]))

        return new_lines

    # ------------------------------------------------------------------
    # Step 3 — merge collinear overlapping segments
    # ------------------------------------------------------------------

    def _merge_collinear(self, lines: List[DetectedLine]) -> List[DetectedLine]:
        """
        Group segments that are nearly collinear and spatially close, then
        replace each group with a single spanning segment.

        Two segments are merge candidates when:
        - Their angles agree within ``merge_angle_tolerance_deg``
        - The perpendicular distance between their support lines is below
          ``merge_distance_tolerance``
        """
        if len(lines) <= 1:
            return lines

        angle_tol = self.cfg.merge_angle_tolerance_deg
        dist_tol = self.cfg.merge_distance_tolerance

        used = [False] * len(lines)
        merged: List[DetectedLine] = []

        for i, base in enumerate(lines):
            if used[i]:
                continue

            group = [base]
            used[i] = True

            for j, cand in enumerate(lines):
                if used[j]:
                    continue
                if _angles_compatible(base.angle_deg, cand.angle_deg, angle_tol):
                    if _perpendicular_distance(base, cand) < dist_tol:
                        group.append(cand)
                        used[j] = True

            if len(group) == 1:
                merged.append(base)
            else:
                merged.append(_spanning_segment(group))

        return merged

    # ------------------------------------------------------------------
    # Step 4 — scale coordinates
    # ------------------------------------------------------------------

    def _apply_scale(
        self,
        lines: List[DetectedLine],
        circles: List[DetectedCircle],
        arcs: List[DetectedArc],
    ) -> Tuple[List[DetectedLine], List[DetectedCircle], List[DetectedArc]]:
        s = self.cfg.scale_factor

        scaled_lines = [
            DetectedLine(ln.x1 / s, ln.y1 / s, ln.x2 / s, ln.y2 / s)
            for ln in lines
        ]
        scaled_circles = [
            DetectedCircle(c.cx / s, c.cy / s, c.radius / s)
            for c in circles
        ]
        scaled_arcs = [
            DetectedArc(a.cx / s, a.cy / s, a.radius / s, a.start_angle_deg, a.end_angle_deg)
            for a in arcs
        ]
        return scaled_lines, scaled_circles, scaled_arcs


# ---------------------------------------------------------------------------
# Module-level geometry helpers
# ---------------------------------------------------------------------------

def _angles_compatible(a: float, b: float, tol: float) -> bool:
    """Return True if two angles (in degrees, [0,180)) differ by < tol."""
    diff = abs(a - b) % 180
    return diff < tol or diff > (180 - tol)


def _perpendicular_distance(base: DetectedLine, cand: DetectedLine) -> float:
    """
    Approximate perpendicular distance between two line segments.

    Uses the distance from the midpoint of *cand* to the infinite line
    defined by *base*.
    """
    dx = base.x2 - base.x1
    dy = base.y2 - base.y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return math.hypot(cand.x1 - base.x1, cand.y1 - base.y1)

    # Midpoint of candidate segment
    mx = (cand.x1 + cand.x2) / 2
    my = (cand.y1 + cand.y2) / 2

    # Point-to-line distance formula
    dist = abs(dy * mx - dx * my + base.x2 * base.y1 - base.y2 * base.x1) / length
    return dist


def _spanning_segment(group: List[DetectedLine]) -> DetectedLine:
    """
    Given a list of collinear segments, return the single segment that spans
    from the extreme point at one end to the extreme point at the other.
    """
    # Project all endpoints onto the direction of the first segment
    base = group[0]
    dx = base.x2 - base.x1
    dy = base.y2 - base.y1
    length = math.hypot(dx, dy)

    if length < 1e-6:
        return base

    ux, uy = dx / length, dy / length  # unit vector

    # Collect all endpoints and their scalar projections
    points = []
    for ln in group:
        for px, py in [(ln.x1, ln.y1), (ln.x2, ln.y2)]:
            proj = (px - base.x1) * ux + (py - base.y1) * uy
            points.append((proj, px, py))

    points.sort(key=lambda t: t[0])
    _, sx, sy = points[0]
    _, ex, ey = points[-1]

    return DetectedLine(sx, sy, ex, ey)
