from typing import Optional, Tuple
import numpy as np
import cv2

from ..config import settings


class Sam2NotAvailableError(RuntimeError):
    pass


class Segmenter:
    def __init__(self):
        self.sam2_available = False
        self.sam2_generator = None
        self._try_init_sam2()

    def _try_init_sam2(self):
        if not settings.USE_SAM2:
            return
        try:
            # SAM 2 expected API (subject to change based on upstream)
            # Attempt to import an automatic mask generator from SAM2
            from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator  # type: ignore
            from sam2.build_sam2 import build_sam2  # type: ignore

            if settings.SAM2_CHECKPOINT_PATH is None:
                raise Sam2NotAvailableError(
                    "SAM2_CHECKPOINT_PATH is not set. Provide path to the SAM2 checkpoint (.pt)."
                )

            device = "cuda" if cv2.cuda.getCudaEnabledDeviceCount() > 0 else "cpu"
            model = build_sam2(settings.SAM2_MODEL_NAME, checkpoint=settings.SAM2_CHECKPOINT_PATH, device=device)
            self.sam2_generator = SAM2AutomaticMaskGenerator(model)
            self.sam2_available = True
        except Exception as e:
            if settings.ALLOW_FALLBACK_SEGMENTATION:
                self.sam2_available = False
                self.sam2_generator = None
            else:
                raise Sam2NotAvailableError(
                    f"Failed to initialize SAM2. Error: {e}. Set ALLOW_FALLBACK_SEGMENTATION=true to use color-based fallback."
                )

    def _color_based_green_mask(self, image_bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        # Broad green range; tweak as needed
        lower_green = np.array([35, 25, 40], dtype=np.uint8)
        upper_green = np.array([85, 255, 255], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower_green, upper_green)
        mask = cv2.medianBlur(mask, 5)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        return mask

    def _largest_connected_component(self, binary_mask: np.ndarray) -> np.ndarray:
        num, labels, stats, _ = cv2.connectedComponentsWithStats((binary_mask > 0).astype(np.uint8), connectivity=8)
        if num <= 1:
            return np.zeros_like(binary_mask)
        largest_label = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        return (labels == largest_label).astype(np.uint8) * 255

    def _dominant_hex_color(self, image_bgr: np.ndarray, mask: np.ndarray) -> str:
        masked = image_bgr[mask > 0]
        if masked.size == 0:
            return "#228B22"  # fallback forest green
        # Use median to reduce outliers
        median_bgr = np.median(masked.reshape(-1, 3), axis=0)
        r, g, b = [int(x) for x in median_bgr[::-1]]
        return f"#{r:02X}{g:02X}{b:02X}"

    def _greenish_mask_from_sam2(self, image_bgr: np.ndarray) -> Optional[np.ndarray]:
        if not self.sam2_available or self.sam2_generator is None:
            return None
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        masks = self.sam2_generator.generate(image_rgb)
        if not masks:
            return None
        # Filter masks whose mean hue is in green range
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        best_area = 0
        best_mask = None
        for m in masks:
            seg = m.get("segmentation")
            if seg is None:
                continue
            seg_u8 = (seg.astype(np.uint8)) * 255
            if seg_u8.sum() == 0:
                continue
            mean_hue = int(np.mean(hsv[:, :, 0][seg]))
            if 35 <= mean_hue <= 85:  # green-ish
                area = int(np.sum(seg))
                if area > best_area:
                    best_area = area
                    best_mask = seg_u8
        return best_mask

    def find_ad_space_mask_and_color(self, image_bgr: np.ndarray) -> Tuple[np.ndarray, str]:
        # Try SAM2 first
        mask = self._greenish_mask_from_sam2(image_bgr)
        if mask is None:
            # Fallback to color-based segmentation
            mask = self._color_based_green_mask(image_bgr)
        mask = self._largest_connected_component(mask)
        hex_color = self._dominant_hex_color(image_bgr, mask)
        return mask, hex_color



