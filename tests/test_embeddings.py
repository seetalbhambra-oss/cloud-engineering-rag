import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from botocore.exceptions import ClientError

from src.embeddings import BedrockEmbeddings
from src.llm import BedrockError


@pytest.fixture
def embeddings():
    with patch("src.embeddings.create_runtime_client"):
        return BedrockEmbeddings(
            settings=SimpleNamespace(embedding_model_id="test-titan")
        )


def test_embed(embeddings):
    invoke = embeddings.client.invoke_model
    invoke.return_value = {
        "body": BytesIO(json.dumps({"embedding": [1] + [0] * 1023}).encode())
    }
    vector = embeddings.embed("AWS")
    assert vector.shape == (1024,)
    assert vector.dtype == np.float32
    assert vector[0] == 1
    assert invoke.call_args.kwargs["modelId"] == "test-titan"
    assert json.loads(invoke.call_args.kwargs["body"]) == {
        "inputText": "AWS",
        "dimensions": 1024,
        "normalize": True,
    }


@pytest.mark.parametrize("text, error", [("   ", ValueError), (None, TypeError)])
def test_invalid_input(embeddings, text, error):
    with pytest.raises(error):
        embeddings.embed(text)
    embeddings.client.invoke_model.assert_not_called()


def test_invalid_vector(embeddings):
    embeddings.client.invoke_model.return_value = {
        "body": BytesIO(b'{"embedding":[1]}')
    }
    with pytest.raises(ValueError, match="Invalid Titan"):
        embeddings.embed("AWS")


def test_service_error(embeddings):
    embeddings.client.invoke_model.side_effect = ClientError(
        {"Error": {"Code": "ThrottlingException"}}, "InvokeModel"
    )
    with pytest.raises(BedrockError, match="ThrottlingException"):
        embeddings.embed("AWS")
