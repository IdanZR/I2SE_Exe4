import cv2
import numpy as np

from .vision import LaneResult

YELLOW = (0, 255, 255)


def draw_overlay(frame, lane: LaneResult, wheel, speed):
    """The picture for the overlay video: yellow center line, Wheel and Speed."""
    return draw_numbers(draw_line(frame, lane), lane, wheel, speed)


def draw_line(frame, lane: LaneResult):
    img = frame.copy()
    h0 = frame.shape[0]
    if lane.found:
        c = lane.center
        if c[0, 1] < h0 - 2:                      # bottom rows are often cut off by the image edge: drop straight down
            c = np.vstack([[c[0, 0], h0 - 1], c])
        pts = np.round(c).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(img, [pts], False, YELLOW, max(4, round(h0 / 120)), cv2.LINE_AA)
    return img


def draw_numbers(img, lane: LaneResult, wheel, speed):
    h, w = img.shape[:2]
    cv2.rectangle(img, (0, 0), (w, 44), (0, 0, 0), -1)
    cv2.putText(img, f"Wheel: {wheel:.0f}%", (12, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(img, f"Speed: {speed:.0f}%", (w // 2 + 10, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    if not lane.found:
        text, color = ("AUTO TUNE", YELLOW) if lane.source == "tune" else ("LANE LOST", (0, 0, 255))
        cv2.putText(img, text, (12, 76), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2, cv2.LINE_AA)
    x = int(w / 2 + (wheel - 50) / 50 * (w / 2 - 20))                   # steering bar at the bottom
    cv2.line(img, (w // 2, h - 14), (w // 2, h - 4), (255, 255, 255), 2)
    cv2.circle(img, (x, h - 9), 7, YELLOW, -1)
    return img
