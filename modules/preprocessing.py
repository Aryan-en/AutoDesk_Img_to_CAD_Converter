"""
modules/preprocessing.py
------------------------
Stage 1 of the pipeline: raw image → edge map ready for geometry detection.

Steps
-----
1. Load image from disk (BGR → optional grayscale)
2. Gaussian blur to suppress high-frequency noise
3. Canny edge detection
4. Optional dilation to close small gaps in edges
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np

from config import PreprocessingConfig

logger = logging.getLogger(__name__)


class ImagePreprocessor:
    """
    Transforms a raw input image into a binary edge map.

    Parameters
    ----------
    cfg : PreprocessingConfig
        All tunable preprocessing parameters.
    """

    def __init__(self, cfg: PreprocessingConfig) -> None:
        self.cfg = cfg

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load(self, image_path: str | Path) -> np.ndarray:
        """
        Read an image from *image_path* and return it as a BGR NumPy array.

        Raises
        ------
        FileNotFoundError
            If the path does not exist.
        ValueError
            If OpenCV cannot decode the file.
        """
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Input image not found: {path}")

        img = cv2.imread(str(path))
        if img is None:
            raise ValueError(
                f"OpenCV could not decode image: {path}. "
                "Check that it is a supported format (PNG, JPG, BMP, TIFF)."
            )

        logger.info("Loaded image %s  shape=%s  dtype=%s", path.name, img.shape, img.dtype)
        return img

    def run(self, bgr_image: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        Execute the full preprocessing pipeline.

        Parameters
        ----------
        bgr_image : np.ndarray
            Original image as loaded by :meth:`load`.

        Returns
        -------
        gray : np.ndarray
            Single-channel grayscale image (used later by circle detection).
        edges : np.ndarray
            Binary edge map (uint8, values 0 or 255).
        """
        gray = self._to_grayscale(bgr_image)
        blurred = self._blur(gray)
        edges = self._canny(blurred)
        edges = self._dilate(edges)
        return gray, edges

    # ------------------------------------------------------------------
    # Internal steps
    # ------------------------------------------------------------------

    def _to_grayscale(self, img: np.ndarray) -> np.ndarray:
        if self.cfg.grayscale and len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            logger.debug("Converted to grayscale.")
            return gray
        return img

    def _blur(self, gray: np.ndarray) -> np.ndarray:
        blurred = cv2.GaussianBlur(gray, self.cfg.blur_kernel, self.cfg.blur_sigma)
        logger.debug("Applied Gaussian blur kernel=%s sigma=%s", self.cfg.blur_kernel, self.cfg.blur_sigma)
        return blurred

    def _canny(self, blurred: np.ndarray) -> np.ndarray:
        edges = cv2.Canny(blurred, self.cfg.canny_low, self.cfg.canny_high)
        edge_pixels = int(np.count_nonzero(edges))
        logger.debug(
            "Canny edge detection: low=%d high=%d → %d edge pixels",
            self.cfg.canny_low, self.cfg.canny_high, edge_pixels,
        )
        return edges

    def _dilate(self, edges: np.ndarray) -> np.ndarray:
        if self.cfg.dilate_iterations <= 0:
            return edges
        kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT, self.cfg.dilate_kernel
        )
        dilated = cv2.dilate(edges, kernel, iterations=self.cfg.dilate_iterations)
        logger.debug("Dilated edges: iterations=%d", self.cfg.dilate_iterations)
        return dilated
