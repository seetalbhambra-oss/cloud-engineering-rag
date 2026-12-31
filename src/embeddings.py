"""Generate normalized Amazon Titan Text Embeddings V2 vectors."""

import json
from typing import TYPE_CHECKING

import numpy as np
from botocore.exceptions import ClientError
from numpy.typing import NDArray

from src.llm import BedrockError, create_runtime_client

if TYPE_CHECKING:
    from src.config import Settings


class BedrockEmbeddings:
    def __init__(self, *, settings: "Settings | None" = None):
        if settings is None:
            from src.config import settings as default_settings

            settings = default_settings
        self.client = create_runtime_client(settings)
        self.model_id = settings.embedding_model_id

    def embed(self, text: str) -> NDArray[np.float32]:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        if not text.strip():
            raise ValueError("text must contain non-whitespace text")
        try:
            response = self.client.invoke_model(
                modelId=self.model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(
                    {"inputText": text, "dimensions": 1024, "normalize": True}
                ),
            )
        except ClientError as exc:
            raise BedrockError(exc) from exc

        payload = json.loads(response["body"].read())
        vector = np.asarray(payload["embedding"], dtype=np.float32)
        if vector.shape != (1024,) or not np.isfinite(vector).all():
            raise ValueError("Invalid Titan embedding")
        return vector


def main():
    text = input("Text to embed: ")
    try:
        vector = BedrockEmbeddings().embed(text)
    except (BedrockError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    print(f"Dimensions: {vector.size} | Norm: {np.linalg.norm(vector):.4f}")
    print("First five values:", vector[:5])


if __name__ == "__main__":
    main()
