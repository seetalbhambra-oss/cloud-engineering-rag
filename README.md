# Cloud Engineering RAG

A Python command-line project for answering cloud engineering questions with Amazon Bedrock. The goal is to use retrieval-augmented generation (RAG) to ground answers in relevant passages from cloud documentation and cite the sources.

## Progress as of 16 December 2026

The application accepts a question in the terminal and sends it directly to Amazon Nova Lite through the Bedrock Converse API. Document retrieval and citations are still planned.

| Component | Progress |
| --- | --- |
| Project setup | Python 3.12, dependencies managed with uv, and environment-based configuration |
| Bedrock client | Supports configurable temperature and output length |
| Terminal input | Accepts one question per run and skips blank input |
| Temperature experiment | Runs three independent requests at each of three temperatures |
| Offline checks | Verified prompt handling and the nine-call sequence with a mocked client |
| Live inference | Blocked by the daily token quota. All nine experiment requests were throttled |

### Bedrock quota

AWS returned `ThrottlingException: Too many tokens per day` during the latest live test. The request for 500,000 cross-region tokens per minute in Stockholm (`eu-north-1`) has status `CASE_OPENED`. An hourly AWS workflow monitors the request and sends an email when AWS reaches a decision.

The request covers a different limit from the daily quota in the error. The example below also uses the direct model ID. Before repeating the experiment, verify the daily and request limits, check whether the EU inference profile is needed, and confirm that one question returns an answer.

## Run locally

Install Python 3.12 and uv, then run the following from the repository root.

```bash
uv sync --locked
```

Create a local `.env` file. Replace `ai-lab` with an authenticated AWS profile that can invoke the model. Git ignores this file.

```dotenv
AWS_PROFILE=ai-lab
AWS_REGION=eu-north-1
BEDROCK_MODEL_ID=amazon.nova-lite-v1:0
```

### Ask one question

```bash
uv run python -m src.main
```

At the prompt, enter a question such as “What is an AWS NAT Gateway?” The application uses temperature `0.2` and allows up to 500 output tokens.

### Compare temperatures

```bash
uv run python -m src.temperature_experiment
```

Enter the question once. To repeat the original experiment, use the same prompt.

> Recommend an AWS architecture for hosting a highly available Python REST API with a PostgreSQL database.

The script makes three independent calls at each temperature (`0.0`, `0.5`, and `1.0`), keeping the model, question and 500-token output limit fixed. It prints each answer or service error and reports how many calls succeeded. Compare the services recommended, architectural reasoning and factual consistency across runs.

## Next milestones

1. Verify live inference and record the temperature comparison.
2. Load cloud documentation and split it into passages with source metadata.
3. Generate embeddings, index the passages and test retrieval against sample questions.
4. Pass retrieved passages to Bedrock and evaluate whether citations support each answer.
