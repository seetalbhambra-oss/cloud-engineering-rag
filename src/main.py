from src.llm import BedrockError, BedrockLLM


def main():
    try:
        question = input("Ask a question: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return

    if not question:
        print("Please enter a question.")
        return

    llm = BedrockLLM()
    try:
        result = llm.generate(question)
    except BedrockError as exc:
        raise SystemExit(str(exc)) from None
    print(result.text)
    print(result.summary())


if __name__ == "__main__":
    main()
