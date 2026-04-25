"""
config.py
---------
Central configuration for the Image-to-CAD pipeline.
All tunable parameters live here — never hardcode values in modules.
"""

from dataclasses import dataclass, field
from typing import Tuple


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------

@dataclass
class PreprocessingConfig:
    """Controls how the raw image is prepared for detection."""

    grayscale: bool = True
    """Convert to single-channel before processing."""

    blur_kernel: Tuple[int, int] = (5, 5)
    """Gaussian blur kernel size (must be odd × odd)."""

    blur_sigma: float = 0
    """Gaussian sigma (0 = auto-derived from kernel)."""

    canny_low: int = 50
    """Lower hysteresis threshold for Canny edge detector."""

    canny_high: int = 150
    """Upper hysteresis threshold for Canny edge detector."""

    dilate_iterations: int = 1
    """How many dilation passes to close small edge gaps."""

    dilate_kernel: Tuple[int, int] = (3, 3)
    """Structuring element for dilation."""


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

@dataclass
class LineDetectionConfig:
    """Probabilistic Hough Transform parameters for line detection."""

    rho: float = 1.0
    """Distance resolution of the accumulator in pixels."""

    theta_deg: float = 1.0
    """Angle resolution of the accumulator in degrees."""

    threshold: int = 80
    """Minimum number of votes (intersections) to detect a line."""

    min_line_length: int = 30
    """Minimum number of pixels making up a line segment."""

    max_line_gap: int = 10
    """Maximum gap between segments that can be joined."""


@dataclass
class CircleDetectionConfig:
    """Hough Circle Transform parameters."""

    method: int = 21          # cv2.HOUGH_GRADIENT  (avoid importing cv2 here)
    dp: float = 1.2
    """Inverse ratio of the accumulator resolution to the image resolution."""

    min_dist: int = 30
    """Minimum distance between detected circle centres."""

    param1: int = 60
    """Higher threshold passed to the Canny edge detector internally."""

    param2: int = 30
    """Accumulator threshold — smaller → more false circles."""

    min_radius: int = 5
    """Ignore circles smaller than this (pixels)."""

    max_radius: int = 500
    """Ignore circles larger than this (pixels)."""


@dataclass
class DetectionConfig:
    lines: LineDetectionConfig = field(default_factory=LineDetectionConfig)
    circles: CircleDetectionConfig = field(default_factory=CircleDetectionConfig)


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

@dataclass
class CleanupConfig:
    """Geometry cleanup / normalisation parameters."""

    snap_threshold: float = 8.0
    """Endpoints within this many pixels are snapped together."""

    merge_angle_tolerance_deg: float = 5.0
    """Lines whose angle differs by less than this are candidates for merging."""

    merge_distance_tolerance: float = 6.0
    """Max perpendicular distance for two collinear segments to be merged."""

    min_line_length: float = 10.0
    """Segments shorter than this (pixels) are discarded as noise."""

    scale_factor: float = 1.0
    """
    Pixels-per-mm calibration factor (set via --scale or reference length).
    Output coordinates = pixel_coords / scale_factor.
    """


# ---------------------------------------------------------------------------
# Vectorisation / Output
# ---------------------------------------------------------------------------

@dataclass
class VectorizationConfig:
    """Controls DXF / SVG export."""

    dxf_version: str = "R2010"
    """ezdxf AutoCAD version string."""

    layer_lines: str = "LINES"
    """DXF layer name for straight-line entities."""

    layer_circles: str = "CIRCLES"
    """DXF layer name for circle entities."""

    layer_arcs: str = "ARCS"
    """DXF layer name for arc entities."""

    svg_stroke_color: str = "#000000"
    svg_stroke_width: float = 0.5
    svg_background: str = "white"


# ---------------------------------------------------------------------------
# Top-level pipeline config
# ---------------------------------------------------------------------------

@dataclass
class PipelineConfig:
    preprocessing: PreprocessingConfig = field(default_factory=PreprocessingConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    cleanup: CleanupConfig = field(default_factory=CleanupConfig)
    vectorization: VectorizationConfig = field(default_factory=VectorizationConfig)

    detect_arcs: bool = False
    """Enable experimental arc detection (slower)."""

    export_svg: bool = False
    """Also export an SVG alongside the DXF."""

    show_preview: bool = False
    """Pop up an OpenCV window with annotated detections."""

    save_debug_image: bool = True
    """Save annotated detection image next to the output file."""


# Singleton default — importable directly
DEFAULT_CONFIG = PipelineConfig()
