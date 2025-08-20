import os
import tempfile
from urllib.parse import urlparse
from typing import Dict, Tuple

import boto3
import botocore
import requests

from .config import settings


def _get_s3_client():
    session = boto3.session.Session(
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", settings.AWS_ACCESS_KEY_ID),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", settings.AWS_SECRET_ACCESS_KEY),
        region_name=os.getenv("AWS_DEFAULT_REGION", settings.AWS_DEFAULT_REGION),
    )
    return session.client("s3")


def parse_s3_url(s3_url: str) -> Tuple[str, str]:
    if s3_url.startswith("s3://"):
        parsed = urlparse(s3_url)
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        return bucket, key
    if ".amazonaws.com" in s3_url:
        parsed = urlparse(s3_url)
        host = parsed.netloc
        parts = host.split(".")
        if len(parts) >= 4 and parts[1] == "s3":
            # path-style https://bucket.s3.region.amazonaws.com/key
            bucket = parts[0]
            key = parsed.path.lstrip("/")
            return bucket, key
    raise ValueError(f"Unsupported S3 URL format: {s3_url}")


def s3_url_for_key(bucket: str, key: str) -> str:
    if settings.S3_PUBLIC_BASE_URL:
        base = settings.S3_PUBLIC_BASE_URL.rstrip("/")
        return f"{base}/{key}"
    region = os.getenv("AWS_DEFAULT_REGION", settings.AWS_DEFAULT_REGION)
    return f"https://{bucket}.s3.{region}.amazonaws.com/{key}"


def generate_presigned_post(key: str, content_type: str, expires_in: int = 3600) -> Dict:
    s3 = _get_s3_client()
    response = s3.generate_presigned_post(
        Bucket=settings.S3_BUCKET_UPLOAD,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[["starts-with", "$Content-Type", ""]],
        ExpiresIn=expires_in,
    )
    return response


def upload_file_to_s3(local_path: str, bucket: str, key: str) -> str:
    s3 = _get_s3_client()
    extra_args = {"ContentType": _guess_mime_type_from_ext(key)}
    if settings.S3_OUTPUT_PUBLIC_READ and bucket == settings.S3_BUCKET_OUTPUT:
        extra_args["ACL"] = "public-read"
    s3.upload_file(local_path, bucket, key, ExtraArgs=extra_args)
    return s3_url_for_key(bucket, key)


def _guess_mime_type_from_ext(key: str) -> str:
    if key.lower().endswith(".mp4"):
        return "video/mp4"
    if key.lower().endswith(".mov"):
        return "video/quicktime"
    if key.lower().endswith(".webm"):
        return "video/webm"
    return "application/octet-stream"


def download_remote_to_temp(url: str) -> str:
    if url.startswith("s3://") or ".amazonaws.com" in url:
        bucket, key = parse_s3_url(url)
        s3 = _get_s3_client()
        fd, tmp_path = tempfile.mkstemp(suffix=os.path.splitext(key)[1] or ".mp4")
        os.close(fd)
        s3.download_file(bucket, key, tmp_path)
        return tmp_path
    else:
        # http/https
        resp = requests.get(url, stream=True, timeout=60)
        resp.raise_for_status()
        ext = os.path.splitext(urlparse(url).path)[1] or ".mp4"
        fd, tmp_path = tempfile.mkstemp(suffix=ext)
        os.close(fd)
        with open(tmp_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        return tmp_path

