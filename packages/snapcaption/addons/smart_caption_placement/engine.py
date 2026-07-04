#!/usr/bin/env python3
"""Dynamic caption placement add-on.

Independent optional module:
- If this folder is removed, main app falls back to fixed bottom-center placement.
"""

from __future__ import annotations

import numpy as np

_face_cascade = None
_face_rects = None
_face_frame_t = None


def _load_face_detector():
    global _face_cascade
    if _face_cascade is not None:
        return _face_cascade
    try:
        import cv2

        cascade_paths = [
            cv2.data.haarcascades + "/haarcascade_frontalface_default.xml",
            cv2.data.haarcascades + "/haarcascade_frontalface_alt2.xml",
            "/usr/local/share/opencv4/haarcascades/haarcascade_frontalface_default.xml",
        ]
        for path in cascade_paths:
            try:
                _face_cascade = cv2.CascadeClassifier(path)
                if not _face_cascade.empty():
                    return _face_cascade
            except Exception:
                pass
    except Exception:
        pass
    return None


def _get_face_rects(frame: np.ndarray, t: float) -> list:
    global _face_rects, _face_frame_t
    if (
        _face_frame_t is not None
        and abs(_face_frame_t - t) < 0.5
        and _face_rects is not None
    ):
        return _face_rects
    _face_frame_t = t
    cascade = _load_face_detector()
    if cascade is None or frame.ndim != 3:
        _face_rects = []
        return _face_rects

    try:
        import cv2

        gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        faces = cascade.detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=4, minSize=(40, 40)
        )
        _face_rects = [tuple(r) for r in faces]
    except Exception:
        _face_rects = []
    return _face_rects


def _edge_strength(gray: np.ndarray) -> np.ndarray:
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    return gx + gy


def choose_caption_y(
    frame: np.ndarray,
    caption_w: int,
    caption_h: int,
    default_y: int,
    margin: int = 36,
) -> int:
    """Pick a y-position avoiding faces and busy visuals while staying near default_y."""
    if frame.ndim != 3 or frame.shape[2] < 3:
        return int(default_y)

    h, w = frame.shape[:2]
    cap_w = max(40, min(caption_w, w - 2 * margin))
    cap_h = max(24, min(caption_h, h - 2 * margin))

    x0 = max(margin, (w - cap_w) // 2)
    x1 = min(w - margin, x0 + cap_w)
    if x1 - x0 < 10:
        return int(default_y)

    gray = (
        0.299 * frame[:, :, 0].astype(np.float32)
        + 0.587 * frame[:, :, 1].astype(np.float32)
        + 0.114 * frame[:, :, 2].astype(np.float32)
    )
    edges = _edge_strength(gray)

    face_rects = _get_face_rects(frame, 0.0)
    face_mask = np.zeros(h, dtype=np.float32)
    for fx, fy, fw, fh in face_rects:
        pad = max(fh // 3, 20)
        y_start = max(0, fy - pad)
        y_end = min(h, fy + fh + pad)
        face_mask[y_start:y_end] += 1.0

    y_min = margin
    y_max = max(y_min + 1, h - cap_h - margin)

    centers = np.linspace(y_min, y_max, 15, dtype=np.int32)

    best_y = int(np.clip(default_y, y_min, y_max))
    best_score = None
    ref = float(max(1, h))

    for cy in centers:
        y = int(np.clip(cy, y_min, y_max))
        patch = edges[y : y + cap_h, x0:x1]
        if patch.size == 0:
            continue
        activity = float(np.mean(patch))
        face_pen = face_mask[y : y + cap_h].mean() * 60.0
        dist_penalty = abs(y - default_y) / ref * 20.0
        score = activity + face_pen + dist_penalty

        if best_score is None or score < best_score:
            best_score = score
            best_y = y

    return int(best_y)
