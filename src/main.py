from src.llm import BedrockError, BedrockLLM


def main():
    llm = BedrockLLM()

    print("Cloud Engineering AI Assistant")
    print("Type 'exit' to quit.\n")

    while True:
        try:
            question = input("Ask a question: ").strip()

            if question.lower() == "exit":
                print("Goodbye.")
                break

            if not question:
                print("Please enter a question.")
                continue

            result = llm.generate(question)

            print(f"\nAssistant:\n{result.text}")
            print(f"\n{result.summary()}\n")

        except BedrockError as exc:
            print(f"Inference error: {exc}")

        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break


if __name__ == "__main__":
    main()
