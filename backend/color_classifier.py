"""Vehicle color classification module using center-crop HSV analysis."""

import cv2
import numpy as np


def classify_vehicle_color(vehicle_crop: np.ndarray) -> str:
    """
    Classify the dominant body color of a cropped vehicle bounding box.

    Samples the inner 70% region of the bounding box to minimize background
    asphalt/road interference.
    """
    if vehicle_crop is None or vehicle_crop.size == 0:
        return "Unknown"

    h, w = vehicle_crop.shape[:2]
    if h < 8 or w < 8:
        return "Unknown"

    # Focus on the center region of the vehicle crop to reduce road/sky noise
    y_margin = int(h * 0.15)
    x_margin = int(w * 0.15)
    center_crop = vehicle_crop[y_margin : h - y_margin, x_margin : w - x_margin]
    if center_crop.size == 0:
        center_crop = vehicle_crop

    hsv = cv2.cvtColor(center_crop, cv2.COLOR_BGR2HSV)
    h_chan = hsv[:, :, 0]
    s_chan = hsv[:, :, 1]
    v_chan = hsv[:, :, 2]

    black_mask = v_chan < 50
    white_mask = (s_chan < 40) & (v_chan > 180)
    gray_mask = (s_chan < 50) & (v_chan >= 50) & (v_chan <= 180)
    red_mask = ((h_chan < 10) | (h_chan > 170)) & (s_chan > 80) & (v_chan > 70)
    yellow_mask = (h_chan >= 15) & (h_chan <= 34) & (s_chan > 80) & (v_chan > 80)
    green_mask = (h_chan >= 35) & (h_chan <= 85) & (s_chan > 70) & (v_chan > 50)
    blue_mask = (h_chan >= 90) & (h_chan <= 130) & (s_chan > 70) & (v_chan > 50)

    counts = {
        "Black": int(np.sum(black_mask)),
        "White": int(np.sum(white_mask)),
        "Gray/Silver": int(np.sum(gray_mask)),
        "Red": int(np.sum(red_mask)),
        "Yellow": int(np.sum(yellow_mask)),
        "Green": int(np.sum(green_mask)),
        "Blue": int(np.sum(blue_mask)),
    }

    dominant_color = max(counts, key=counts.get)
    total_pixels = center_crop.shape[0] * center_crop.shape[1]

    if counts[dominant_color] < total_pixels * 0.05:
        return "Unknown"

    return dominant_color
