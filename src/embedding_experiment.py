import json

import boto3

from src.config import settings

session = boto3.Session(
    profile_name=settings.aws_profile,
    region_name=settings.aws_region,
)

client = session.client("bedrock-runtime")

response = client.invoke_model(
    modelId="amazon.titan-embed-text-v2:0",
    contentType="application/json",
    accept="application/json",
    body=json.dumps(
        {
            "inputText": (
                "A NAT gateway enables internet access from private subnets."
            ),
            "dimensions": 1024,
            "normalize": True,
        }
    ),
)

payload = json.loads(response["body"].read())

embedding = payload["embedding"]

print("Dimensions:", len(embedding))
print("First 10 values:", embedding[:10])
print("Input tokens:", payload["inputTextTokenCount"])
