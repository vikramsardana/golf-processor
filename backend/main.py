import os
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import settings
from .s3_utils import generate_presigned_post, download_remote_to_temp
from .processing.pipeline import VideoProcessor


app = FastAPI(title="Golf Ad Space Processor", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class PresignRequest(BaseModel):
    filename: str
    contentType: str


class PresignResponse(BaseModel):
    url: str
    fields: dict
    bucket: str
    key: str
    publicUrl: str


class ProcessRequest(BaseModel):
    input_video_url: str


class ProcessResponse(BaseModel):
    output_s3_key: str
    output_s3_url: str
    ad_space_hex: str


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/presign-upload", response_model=PresignResponse)
def presign_upload(req: PresignRequest):
    key = f"uploads/{req.filename}"
    presign = generate_presigned_post(key=key, content_type=req.contentType)
    public_url = presign["url"].rstrip("/") + "/" + presign["fields"].get("key", key)
    return PresignResponse(url=presign["url"], fields=presign["fields"], bucket=settings.S3_BUCKET_UPLOAD, key=key, publicUrl=public_url)


_processor: Optional[VideoProcessor] = None


def _get_processor() -> VideoProcessor:
    global _processor
    if _processor is None:
        _processor = VideoProcessor()
    return _processor


@app.post("/process", response_model=ProcessResponse)
def process_video(req: ProcessRequest):
    try:
        local_path = download_remote_to_temp(req.input_video_url)
        processor = _get_processor()
        out_key, out_url, ad_hex = processor.process_video(local_path, req.input_video_url)
        return ProcessResponse(output_s3_key=out_key, output_s3_url=out_url, ad_space_hex=ad_hex)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        try:
            if 'local_path' in locals() and os.path.exists(local_path):
                os.remove(local_path)
        except Exception:
            pass


