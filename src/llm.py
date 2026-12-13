import boto3

from src.config import settings


class BedrockLLM:
    def __init__(self):
        session = boto3.Session(
            profile_name=settings.aws_profile,
            region_name=settings.aws_region,
        )

        self.client = session.client("bedrock-runtime")
        self.model_id = settings.model_id

    def generate(
        self,
        prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 500,
    ) -> str:

        response = self.client.converse(
            modelId=self.model_id,
            messages=[
                {
                    "role": "user",
                    "content": [{"text": prompt}],
                }
            ],
            inferenceConfig={
                "temperature": temperature,
                "maxTokens": max_tokens,
            },
        )

        return response["output"]["message"]["content"][0]["text"]
