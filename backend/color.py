import cv2
import numpy as np


def detect_color(crop):
    """Estimate dominant vehicle color from the center of a bounding box crop."""
    if crop is None or crop.size == 0:
        return "Unknown"

    h, w = crop.shape[:2]
    if h < 10 or w < 10:
        return "Unknown"

    # Trim outer 15% so road/background pixels don't skew the result
    ym, xm = int(h * 0.15), int(w * 0.15)
    center = crop[ym : h - ym, xm : w - xm]
    if center.size == 0:
        center = crop

    hsv = cv2.cvtColor(center, cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    masks = {
        "Black": val < 50,
        "White": (sat < 40) & (val > 180),
        "Gray": (sat < 50) & (val >= 50) & (val <= 180),
        "Red": ((hue < 10) | (hue > 170)) & (sat > 80) & (val > 70),
        "Yellow": (hue >= 15) & (hue <= 34) & (sat > 80) & (val > 80),
        "Green": (hue >= 35) & (hue <= 85) & (sat > 70) & (val > 50),
        "Blue": (hue >= 90) & (hue <= 130) & (sat > 70) & (val > 50),
    }

    counts = {name: int(np.sum(mask)) for name, mask in masks.items()}
    best_color = max(counts, key=counts.get)

    if counts[best_color] < center.shape[0] * center.shape[1] * 0.05:
        return "Unknown"
    return best_color
