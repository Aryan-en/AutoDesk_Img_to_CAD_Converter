"""
examples/generate_sample.py
---------------------------
Generates a synthetic technical-drawing PNG for testing the pipeline.

Run:
    python examples/generate_sample.py

Outputs:
    examples/sample_drawing.png
"""

from pathlib import Path
import cv2
import numpy as np


def generate_sample(out_path: str = "examples/sample_drawing.png") -> None:
    W, H = 800, 600
    img = np.ones((H, W, 3), dtype=np.uint8) * 255  # white background

    COLOR = (30, 30, 30)  # near-black lines
    T = 2                 # line thickness

    # Outer rectangle (part boundary)
    cv2.rectangle(img, (100, 80), (700, 520), COLOR, T)

    # Inner rectangle (pocket feature)
    cv2.rectangle(img, (220, 160), (580, 440), COLOR, T)

    # Diagonal construction lines
    cv2.line(img, (100, 80),  (220, 160), COLOR, T)
    cv2.line(img, (700, 80),  (580, 160), COLOR, T)
    cv2.line(img, (100, 520), (220, 440), COLOR, T)
    cv2.line(img, (700, 520), (580, 440), COLOR, T)

    # Centre cross
    cv2.line(img, (400,  80), (400, 520), COLOR, 1)
    cv2.line(img, (100, 300), (700, 300), COLOR, 1)

    # Full circle (boss/hole feature)
    cv2.circle(img, (400, 300), 60, COLOR, T)

    # Smaller circle
    cv2.circle(img, (400, 300), 20, COLOR, T)

    # Corner radii suggestion (circles at corners of inner rect)
    for cx, cy in [(220, 160), (580, 160), (580, 440), (220, 440)]:
        cv2.circle(img, (cx, cy), 18, COLOR, T)

    # Horizontal dimension line
    cv2.line(img, (100, 555), (700, 555), COLOR, 1)
    cv2.line(img, (100, 548), (100, 562), COLOR, 1)
    cv2.line(img, (700, 548), (700, 562), COLOR, 1)

    # Vertical dimension line
    cv2.line(img, (740, 80),  (740, 520), COLOR, 1)
    cv2.line(img, (733, 80),  (747, 80),  COLOR, 1)
    cv2.line(img, (733, 520), (747, 520), COLOR, 1)

    # Add very slight noise to make it look like a scanned drawing
    noise = np.random.randint(0, 12, img.shape, dtype=np.uint8)
    img = cv2.subtract(img, noise)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img)
    print(f"Sample drawing saved → {out.resolve()}")


if __name__ == "__main__":
    generate_sample()
