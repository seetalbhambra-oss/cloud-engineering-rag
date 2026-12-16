from src.llm import BedrockLLM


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
    print(llm.generate(question))


if __name__ == "__main__":
    main()
