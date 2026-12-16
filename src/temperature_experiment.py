"""Compare nine independent answers to one question using the configured model."""

from botocore.exceptions import ClientError

from src.llm import BedrockLLM


def run_experiment(llm, question: str) -> int:
    successes = 0
    for temperature in (0.0, 0.5, 1.0):
        for run in range(1, 4):
            print(f"\nTemperature {temperature} | Run {run}/3", flush=True)
            try:
                answer = llm.generate(question, temperature=temperature, max_tokens=500)
            except ClientError as exc:
                error = exc.response["Error"]
                print(f"{error['Code']}: {error['Message']}")
            else:
                print(answer)
                successes += 1
    print(f"\nReceived {successes}/9 answers.")
    return successes


if __name__ == "__main__":
    question = input("Ask a question: ").strip()
    if not question:
        raise SystemExit("Please enter a question.")
    raise SystemExit(0 if run_experiment(BedrockLLM(), question) == 9 else 1)
