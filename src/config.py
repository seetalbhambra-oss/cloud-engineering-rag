import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    aws_profile: str | None = os.getenv("AWS_PROFILE")
    aws_region: str = os.getenv("AWS_REGION", "eu-north-1")
    model_id: str = os.environ["BEDROCK_MODEL_ID"]


settings = Settings()
