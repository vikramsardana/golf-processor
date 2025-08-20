from pydantic import BaseModel
from pydantic_settings import BaseSettings
from typing import Optional
import os


class Settings(BaseSettings):
    # HIGHLIGHT: PLACEHOLDER AWS CREDENTIALS VIA ENV VARS
    # Set these in environment or in .env file on the EC2 instance.
    AWS_ACCESS_KEY_ID: str = "PLACEHOLDER_AWS_ACCESS_KEY_ID"
    AWS_SECRET_ACCESS_KEY: str = "PLACEHOLDER_AWS_SECRET_ACCESS_KEY"
    AWS_DEFAULT_REGION: str = "us-east-1"

    S3_BUCKET_UPLOAD: str = "PLACEHOLDER_UPLOAD_BUCKET"
    S3_BUCKET_OUTPUT: str = "PLACEHOLDER_OUTPUT_BUCKET"
    S3_PUBLIC_BASE_URL: Optional[str] = None  # If None, code will construct standard S3 URL
    S3_UPLOAD_PUBLIC_READ: bool = False
    S3_OUTPUT_PUBLIC_READ: bool = True

    # Model config
    USE_SAM2: bool = True
    ALLOW_FALLBACK_SEGMENTATION: bool = False
    SAM2_CHECKPOINT_PATH: Optional[str] = None  # e.g. /models/sam2_hiera_large.pt
    SAM2_MODEL_NAME: str = "sam2_hiera_l"  # see README for available variants

    # Processing config
    TEXT_TO_WRITE: str = "Advertising"
    MAX_PROCESSED_FRAMES: Optional[int] = None  # None to process all
    FRAME_STRIDE: int = 1  # Process every frame by default

    class Config:
        env_file = os.getenv("ENV_FILE", ".env")
        extra = "ignore"


settings = Settings()

