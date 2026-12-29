from src.prompts import ARCHITECTURE_REVIEW_SYSTEM, build_review_prompt


def test_review_prompt_keeps_policy_and_terraform_in_separate_sections():
    code = 'resource "aws_s3_bucket" "docs" {\n  bucket = "${var.name}"\n}'
    policy = "Enable versioning.\nBlock public access."
    prompt = build_review_prompt(terraform_code=code, policy=policy)

    assert f"<engineering_policy>\n{policy}\n</engineering_policy>" in prompt
    assert f"<terraform_configuration>\n{code}\n</terraform_configuration>" in prompt
    assert ARCHITECTURE_REVIEW_SYSTEM.strip() not in prompt
    assert prompt.strip().endswith("Provide evidence for every finding.")
