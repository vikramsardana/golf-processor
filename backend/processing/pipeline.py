import os
import uuid
import tempfile
from typing import Optional, Tuple

import cv2
import numpy as np

from .segmenter import Segmenter
from .ad_writer import apply_mowed_text
from ..s3_utils import upload_file_to_s3
from ..config import settings


class VideoProcessor:
    def __init__(self):
        self.segmenter = Segmenter()

    def _infer_output_key(self, input_key_or_url: str) -> str:
        base_name = os.path.basename(input_key_or_url)
        name_no_ext, _ext = os.path.splitext(base_name)
        unique = uuid.uuid4().hex[:10]
        return f"processed/{name_no_ext}_{unique}.mp4"

    def process_video(self, local_input_path: str, input_key_or_url: str) -> Tuple[str, str, str]:
        cap = cv2.VideoCapture(local_input_path)
        if not cap.isOpened():
            raise RuntimeError("Failed to open input video")

        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 0 or np.isnan(fps):
            fps = 30.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        # Output writer
        fd, tmp_out_path = tempfile.mkstemp(suffix=".mp4")
        os.close(fd)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(tmp_out_path, fourcc, fps, (width, height))
        if not writer.isOpened():
            raise RuntimeError("Failed to open output writer. Ensure FFMPEG codecs are available.")

        frame_index = 0
        last_mask: Optional[np.ndarray] = None
        ad_hex_color: Optional[str] = None

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                if settings.MAX_PROCESSED_FRAMES is not None and frame_index >= settings.MAX_PROCESSED_FRAMES:
                    break

                if frame_index % settings.FRAME_STRIDE == 0 or last_mask is None:
                    mask, ad_hex_color = self.segmenter.find_ad_space_mask_and_color(frame)
                    if mask is None or mask.sum() == 0:
                        # fall back to last mask
                        mask = last_mask if last_mask is not None else np.zeros(frame.shape[:2], dtype=np.uint8)
                    last_mask = mask

                assert ad_hex_color is not None
                out_frame = apply_mowed_text(frame, last_mask, settings.TEXT_TO_WRITE, ad_hex_color)
                writer.write(out_frame)
                frame_index += 1
        finally:
            cap.release()
            writer.release()

        # Upload result to S3
        output_key = self._infer_output_key(input_key_or_url)
        output_url = upload_file_to_s3(tmp_out_path, settings.S3_BUCKET_OUTPUT, output_key)
        try:
            os.remove(tmp_out_path)
        except Exception:
            pass
        # If ad_hex_color was never set (empty video), fallback
        if ad_hex_color is None:
            ad_hex_color = "#228B22"
        return output_key, output_url, ad_hex_color

