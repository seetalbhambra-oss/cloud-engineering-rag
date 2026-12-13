from src.llm import BedrockLLM


def main():
    llm = BedrockLLM()

    prompt = (
        "Explain the difference between an AWS "
        "Application Load Balancer and a Network "
        "Load Balancer in under 150 words."
    )

    answer = llm.generate(prompt)

    print(answer)


if __name__ == "__main__":
    main()
