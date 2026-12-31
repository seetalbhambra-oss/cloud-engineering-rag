import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    aws_profile: str | None = os.getenv("AWS_PROFILE")
    aws_region: str = os.getenv("AWS_REGION", "eu-north-1")
    embedding_model_id: str = os.getenv(
        "BEDROCK_EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0"
    )
    model_id: str = os.environ["BEDROCK_MODEL_ID"]


settings = Settings()
