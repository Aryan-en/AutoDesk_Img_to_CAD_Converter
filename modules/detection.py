"""
modules/detection.py
--------------------
Stage 2 of the pipeline: edge map → structured geometry objects.

Detects:
  * Straight line segments  (Probabilistic Hough Transform)
  * Circles                 (Hough Circle Transform)
  * Arcs                    (optional — contour + ellipse fitting)

All detected shapes are returned as lightweight dataclasses so the rest
of the pipeline stays decoupled from OpenCV internals.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np

from config import DetectionConfig

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Geometry primitives
# ---------------------------------------------------------------------------

@dataclass
class DetectedLine:
    """A line segment defined by its two endpoints in *pixel* coordinates."""
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def length(self) -> float:
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)

    @property
    def angle_deg(self) -> float:
        """Angle of the segment in [0, 180) degrees."""
        return math.degrees(math.atan2(self.y2 - self.y1, self.x2 - self.x1)) % 180


@dataclass
class DetectedCircle:
    """A circle defined by centre + radius in *pixel* coordinates."""
    cx: float
    cy: float
    radius: float


@dataclass
class DetectedArc:
    """An arc defined by centre, radius and angular span."""
    cx: float
    cy: float
    radius: float
    start_angle_deg: float
    end_angle_deg: float


@dataclass
class DetectionResult:
    """Container returned by :class:`GeometryDetector`."""
    lines: List[DetectedLine]
    circles: List[DetectedCircle]
    arcs: List[DetectedArc]

    def summary(self) -> str:
        return (
            f"Detected — lines: {len(self.lines)}, "
            f"circles: {len(self.circles)}, "
            f"arcs: {len(self.arcs)}"
        )


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------

class GeometryDetector:
    """
    Runs Hough-based geometry detection on a preprocessed edge map.

    Parameters
    ----------
    cfg : DetectionConfig
        Hough transform parameters for lines and circles.
    detect_arcs : bool
        Whether to run the (slower) arc-detection pass.
    """

    def __init__(self, cfg: DetectionConfig, detect_arcs: bool = False) -> None:
        self.cfg = cfg
        self.detect_arcs = detect_arcs

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        edges: np.ndarray,
        gray: np.ndarray,
    ) -> DetectionResult:
        """
        Detect all geometry in the provided edge/grayscale images.

        Parameters
        ----------
        edges : np.ndarray
            Binary edge map from the preprocessing stage.
        gray : np.ndarray
            Single-channel grayscale image (used by circle detector).

        Returns
        -------
        DetectionResult
        """
        lines = self._detect_lines(edges)
        circles = self._detect_circles(gray)
        arcs = self._detect_arcs(edges, circles) if self.detect_arcs else []

        result = DetectionResult(lines=lines, circles=circles, arcs=arcs)
        logger.info(result.summary())
        return result

    # ------------------------------------------------------------------
    # Line detection
    # ------------------------------------------------------------------

    def _detect_lines(self, edges: np.ndarray) -> List[DetectedLine]:
        cfg = self.cfg.lines
        theta = math.radians(cfg.theta_deg)

        raw = cv2.HoughLinesP(
            edges,
            rho=cfg.rho,
            theta=theta,
            threshold=cfg.threshold,
            minLineLength=cfg.min_line_length,
            maxLineGap=cfg.max_line_gap,
        )

        if raw is None:
            logger.warning("No lines detected — try lowering detection.lines.threshold.")
            return []

        lines = [
            DetectedLine(float(x1), float(y1), float(x2), float(y2))
            for x1, y1, x2, y2 in raw[:, 0]
        ]
        logger.debug("Raw line segments detected: %d", len(lines))
        return lines

    # ------------------------------------------------------------------
    # Circle detection
    # ------------------------------------------------------------------

    def _detect_circles(self, gray: np.ndarray) -> List[DetectedCircle]:
        cfg = self.cfg.circles

        # Blur helps the circle detector suppress noise
        blurred = cv2.GaussianBlur(gray, (9, 9), 2)

        raw = cv2.HoughCircles(
            blurred,
            method=cv2.HOUGH_GRADIENT,
            dp=cfg.dp,
            minDist=cfg.min_dist,
            param1=cfg.param1,
            param2=cfg.param2,
            minRadius=cfg.min_radius,
            maxRadius=cfg.max_radius,
        )

        if raw is None:
            logger.debug("No circles detected.")
            return []

        circles = [
            DetectedCircle(float(cx), float(cy), float(r))
            for cx, cy, r in raw[0]
        ]
        logger.debug("Raw circles detected: %d", len(circles))
        return circles

    # ------------------------------------------------------------------
    # Arc detection (optional)
    # ------------------------------------------------------------------

    def _detect_arcs(
        self,
        edges: np.ndarray,
        known_circles: List[DetectedCircle],
    ) -> List[DetectedArc]:
        """
        Heuristic arc detection via contour analysis.

        Strategy
        --------
        1. Find external contours in the edge map.
        2. For each contour that looks arc-like (not a closed loop,
           has curvature), fit a circle to its points.
        3. Reject fits that overlap with already-detected full circles.
        4. Compute angular span from the fitted centre to the contour endpoints.

        This is intentionally conservative — false positives here
        create noise in the DXF.
        """
        arcs: List[DetectedArc] = []

        contours, _ = cv2.findContours(
            edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )

        circle_centres = [(c.cx, c.cy, c.radius) for c in known_circles]

        for contour in contours:
            if len(contour) < 10:
                # Too few points to fit a circle reliably
                continue

            pts = contour[:, 0, :].astype(np.float32)

            # Fit minimum enclosing circle
            (cx, cy), radius = cv2.minEnclosingCircle(contour)

            # Skip if radius is suspiciously small or large
            if radius < 5 or radius > 800:
                continue

            # Skip if this circle is already captured as a full circle
            # (check centre proximity)
            is_duplicate = any(
                math.hypot(cx - kx, cy - ky) < radius * 0.3
                for kx, ky, kr in circle_centres
                if abs(kr - radius) < radius * 0.3
            )
            if is_duplicate:
                continue

            # Compute angular span: if < 300° treat as arc
            angles = [
                math.degrees(math.atan2(p[1] - cy, p[0] - cx)) % 360
                for p in pts
            ]
            start_a = min(angles)
            end_a = max(angles)
            span = end_a - start_a

            if span < 30 or span > 330:
                # Too small or nearly full circle — skip
                continue

            arcs.append(DetectedArc(
                cx=float(cx),
                cy=float(cy),
                radius=float(radius),
                start_angle_deg=start_a,
                end_angle_deg=end_a,
            ))

        logger.debug("Arc candidates detected: %d", len(arcs))
        return arcs
