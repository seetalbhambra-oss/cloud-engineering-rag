# Cloud Engineering RAG

A Python command-line project for answering cloud engineering questions with Amazon Bedrock. The goal is to use retrieval-augmented generation (RAG) to ground answers in relevant passages from cloud documentation and cite the sources.

## Progress as of 29 December 2026

The application accepts a question in the terminal and sends it directly to Amazon Nova Lite through the Bedrock Converse API. Document retrieval and citations are still planned.

| Component | Progress |
| --- | --- |
| Project setup | Python 3.12, dependencies managed with uv, and environment-based configuration |
| Bedrock client | Supports configurable temperature and output length |
| Terminal input | Accepts repeated questions until you type `exit` |
| Temperature experiment | Runs three independent requests at each of three temperatures |
| Offline checks | 73 tests passed using mocks and stubbed Bedrock responses. Ruff passed |
| Live inference | All nine Nova Lite calls succeeded on 18 December after AWS updated the quotas |

### Inference observability

`BedrockLLM.generate()` returns an immutable `InferenceResult`. Use `result.text` for the answer and `result.summary()` for a human-readable summary. Both terminal commands print these separately.

| Fields | Meaning |
| --- | --- |
| `model_id`, `temperature`, `max_tokens` | Model and settings sent to Bedrock |
| `input_tokens`, `output_tokens`, `total_tokens` | Token counts reported by Bedrock |
| `latency_ms` | Bedrock-reported latency in milliseconds, excluding client-side overhead |
| `stop_reason` | Why generation ended. A value of `max_tokens` means the answer reached the output limit |
| `request_id` | AWS request identifier when available |

The original nine runs predate this instrumentation. Several answers appeared incomplete. Repeat the experiment to capture stop reasons and distinguish an output limit from a natural ending.

A later live test asked “What is an AWS NAT Gateway?” Nova Lite reported 7 input tokens, 478 output tokens, 485 total tokens and 2,273 ms of latency. The stop reason was `end_turn`, so the model finished naturally within the 500-token output limit.

To supply instructions separately from the user question, pass the optional keyword argument `system_prompt`. For example, `llm.generate("What is a NAT gateway?", system_prompt="Answer in two sentences.")`. Omitting it or passing `None` or an empty string leaves the `system` field out of the request.

### Input validation

Before calling Bedrock, `generate()` checks that `prompt` contains non-whitespace text, `temperature` is a number from 0 to 1 inclusive, and `max_tokens` is a positive integer. Booleans are rejected for both numeric settings. Invalid types raise `TypeError` and invalid values raise `ValueError` locally. Model-specific token limits still apply.

### AWS API failures

If Converse raises a botocore `ClientError`, `generate()` raises `BedrockError` with the AWS error code, message and request ID when available. The original exception is available through `__cause__`. Successful calls still return `InferenceResult`.

The interactive assistant displays the error and prompts for another question. The experiment prints each failure to stderr, continues with the remaining trials and exits with a nonzero status if any trial failed. The Bedrock client sets a 5-second connection timeout and a 60-second read timeout per attempt. It uses standard SDK retries with up to three total attempts per call (the initial request plus up to two retries). Retryable failures use exponential backoff.

## Run locally

Install Python 3.12 and uv, then run the following from the repository root.

```bash
uv sync --locked
```

### Run offline checks

Run these commands from the repository root. The tests require no AWS credentials or `.env` file and make no live Bedrock calls.

```bash
uv run python -m pytest -v
uv run ruff check .
```

| Test file | Tests | Coverage |
| --- | ---: | --- |
| `tests/test_inference.py` | 26 | Uses `unittest.mock` to check input validation, response parsing, terminal output, error handling and the nine-call experiment |
| `tests/test_llm.py` | 10 | Uses `botocore.stub.Stubber` to check Converse request parameters, natural and filtered responses, and guidance for five AWS errors |
| `tests/test_prompts.py` | 1 | Checks separation of the engineering policy, Terraform and system instructions |
| `tests/test_review.py` | 14 | Checks JSON validation, policy coverage, incomplete responses and CLI output |
| `tests/test_embeddings.py` | 5 | Checks Titan requests, vectors, input validation and service errors |
| `tests/test_reviewer.py` | 17 | Checks bounded corrections, validation feedback and stop reasons |

To run only the Bedrock client tests, use `uv run python -m pytest tests/test_llm.py -v`.

If `uv run pytest -v` fails during collection with `ModuleNotFoundError: No module named 'src'`, use the `python -m pytest` command above. It includes the current directory on Python’s import path.

### Configure live inference

Create a local `.env` file in the repository root. Replace `ai-lab` with an authenticated AWS profile that can invoke the model. Git ignores this file.

```dotenv
AWS_PROFILE=ai-lab
AWS_REGION=eu-north-1
BEDROCK_MODEL_ID=amazon.nova-lite-v1:0
BEDROCK_EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0
```

### Generate an embedding

Run `uv run python -m src.embeddings` and enter one question or passage. Titan V2 is the default embedding model, so the embedding environment variable is optional. Nova Lite continues to generate answers.

```python
from src.embeddings import BedrockEmbeddings

vector = BedrockEmbeddings().embed("What is an AWS NAT Gateway?")
```

The result is a normalized 1,024-element NumPy float32 vector. The command previews the vector without storing it.

### Ask questions

```bash
uv run python -m src.main
```

At the prompt, enter a question such as “What is an AWS NAT Gateway?” Each question is independent. Type `exit` or press Ctrl+C to quit. The application uses temperature `0.2` and allows up to 500 output tokens.

### Compare temperatures

```bash
uv run python -m src.temperature_experiment
```

Enter the question once. To repeat the original experiment, use the same prompt.

> Recommend an AWS architecture for hosting a highly available Python REST API with a PostgreSQL database.

The script makes three independent calls at each temperature (`0.0`, `0.5`, and `1.0`), keeping the model, question and 500-token output limit fixed. It prints each answer or service error and reports how many calls succeeded. Compare the services recommended, architectural reasoning and factual consistency across runs.

### Review Terraform with Pydantic

After configuring live inference, run the following from the repository root. This sends both files to Bedrock for one review and does not apply Terraform.

```bash
uv run python -m src.review data/insecure_s3.tf data/example_s3_policy.txt --mode compliance
```

Write one requirement per line with a unique ID such as `R1. Enable versioning.` The model receives the JSON schema generated by Pydantic. The CLI prints validated JSON to stdout and inference metrics to stderr. Each finding includes a requirement ID, status (`compliant`, `non_compliant` or `insufficient_evidence`), evidence and a remediation string or null.

Malformed responses, incomplete generation and missing, duplicate or unexpected IDs result in a nonzero exit. Validation checks structure and coverage. Review the evidence separately to confirm the conclusions.

### Generate an architecture review with corrections

The default command uses `ArchitectureReviewer` for a summary, findings and limitations. Use `--mode compliance` for the earlier requirement-by-requirement format.

```bash
uv run python -m src.review data/insecure_s3.tf data/example_s3_policy.txt
```

Validated JSON goes to stdout. Stderr includes per-attempt metrics, correction and validation failure counts, reported token totals and cumulative Bedrock latency. Failed API calls count as attempts but have no reported usage. A single Markdown code fence around JSON is accepted. Extra commentary is rejected. Pydantic validates structure, not the accuracy of findings or policy coverage. Check deployed-state claims against independent evidence.

```python
from pathlib import Path

from src.llm import BedrockLLM
from src.reviewer import ArchitectureReviewer

reviewer = ArchitectureReviewer(BedrockLLM())
review = reviewer.review(
    Path("data/insecure_s3.tf").read_text(),
    Path("data/example_s3_policy.txt").read_text(),
)
print(review.model_dump_json(indent=2))
print(reviewer.telemetry.summary())
```

The reviewer prompts for JSON and validates it locally with Pydantic. Each review can make up to three generation calls at temperature 0.0 and 2,000 output tokens per call. Corrections retain the original task and schema and add up to three validation messages or a request for shorter output after `max_tokens`. Only an `end_turn` response can be accepted. Other stop reasons, including filtering, fail immediately. Exhausting the correction budget raises `ReviewValidationError`. SDK retries for service errors are separate.

## Next milestones

1. Compare token counts, latency and stop reasons across temperature settings.
2. Load cloud documentation and split it into passages with source metadata.
3. Generate embeddings, index the passages and test retrieval against sample questions.
4. Pass retrieved passages to Bedrock and evaluate whether citations support each answer.
