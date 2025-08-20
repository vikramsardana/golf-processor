from typing import Tuple
import numpy as np
import cv2


def _rgb_hex_to_bgr_tuple(hex_color: str) -> Tuple[int, int, int]:
    hex_clean = hex_color.lstrip("#")
    r = int(hex_clean[0:2], 16)
    g = int(hex_clean[2:4], 16)
    b = int(hex_clean[4:6], 16)
    return (b, g, r)


def _lighten_bgr_color(bgr: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
    # factor: 0..1 fraction to lighten in HSV value channel
    b, g, r = bgr
    hsv = cv2.cvtColor(np.uint8([[[(b), (g), (r)]]]), cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = hsv[0, 0]
    v = min(255.0, v * (1.0 + factor))
    s = min(255.0, s * (1.0 + 0.15 * factor))
    out = cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0]
    return int(out[0]), int(out[1]), int(out[2])


def _compute_text_position_and_scale(mask: np.ndarray, text: str, font_face: int = cv2.FONT_HERSHEY_SIMPLEX) -> Tuple[Tuple[int, int], float, int]:
    # Use distance transform to find a large inscribed area
    mask_bin = (mask > 0).astype(np.uint8)
    dist = cv2.distanceTransform(mask_bin, cv2.DIST_L2, 5)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(dist)
    center = max_loc  # (x, y)
    # Estimate max text height as fraction of max distance
    max_radius = max_val
    target_height = max(12, int(max_radius * 1.2))
    # Scale so that text height roughly equals target height
    test_scale = 1.0
    (w, h), baseline = cv2.getTextSize(text, font_face, test_scale, thickness=2)
    scale = max(0.3, target_height / (h + baseline + 1))
    thickness = max(2, int(scale * 2))

    # Recompute size with scale
    (w, h), baseline = cv2.getTextSize(text, font_face, scale, thickness)
    x = int(center[0] - w / 2)
    y = int(center[1] + h / 2)
    return (x, y), scale, thickness


def apply_mowed_text(frame_bgr: np.ndarray, ad_space_mask: np.ndarray, text: str, ad_space_hex: str) -> np.ndarray:
    out = frame_bgr.copy()

    base_bgr = _rgb_hex_to_bgr_tuple(ad_space_hex)
    lighter1 = _lighten_bgr_color(base_bgr, 0.10)
    lighter2 = _lighten_bgr_color(base_bgr, 0.20)  # "two shades lighter"

    # Create text mask
    (x, y), scale, thickness = _compute_text_position_and_scale(ad_space_mask, text)
    text_mask = np.zeros(out.shape[:2], dtype=np.uint8)
    cv2.putText(text_mask, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, 255, thickness=thickness, lineType=cv2.LINE_AA)

    # Constrain text to ad space only
    text_mask = cv2.bitwise_and(text_mask, ad_space_mask)

    # Create stripe pattern to simulate mowing
    stripes = np.zeros_like(text_mask)
    stripe_height = max(3, int(thickness / 2))
    for row in range(0, stripes.shape[0], stripe_height * 2):
        stripes[row : row + stripe_height, :] = 255

    text_mask_lighter1 = cv2.bitwise_and(text_mask, cv2.bitwise_not(stripes))
    text_mask_lighter2 = cv2.bitwise_and(text_mask, stripes)

    # Slight blur for softer grass edges
    text_mask_lighter1 = cv2.GaussianBlur(text_mask_lighter1, (0, 0), sigmaX=1.0)
    text_mask_lighter2 = cv2.GaussianBlur(text_mask_lighter2, (0, 0), sigmaX=1.0)

    # Blend
    for mask_part, color in ((text_mask_lighter1, lighter1), (text_mask_lighter2, lighter2)):
        colored = np.full_like(out, color, dtype=np.uint8)
        alpha = (mask_part.astype(np.float32) / 255.0) * 0.75  # soften
        for c in range(3):
            out[:, :, c] = (alpha * colored[:, :, c] + (1 - alpha) * out[:, :, c]).astype(np.uint8)

    # Add subtle directional shading to enhance mowed effect
    grad = cv2.Laplacian(text_mask, cv2.CV_32F, ksize=3)
    grad = cv2.GaussianBlur(grad, (0, 0), sigmaX=1.0)
    shading = (np.clip(grad, -50, 50) + 50) / 100.0  # 0..1
    shading = cv2.merge([shading, shading, shading])
    out = (out.astype(np.float32) * shading).astype(np.uint8)

    return out



