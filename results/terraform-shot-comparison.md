# Terraform review with zero or two examples

Nova Lite v1, eu-north-1, temperature 0.2, maximum 1,500 output tokens, no system prompt. Three independent zero-shot calls followed by three two-shot calls. Both conditions used the same concise review instruction and Terraform. All six ended naturally.

## Evaluation

Both approaches identified the wildcard object-read policy and disabled bucket safeguards in every run. All findings included resource, severity, evidence and remediation. Only two-shot used the exact supporting evidence label consistently. Zero-shot consistently rated the policy High and safeguards Medium. Two-shot reversed those ratings every time. Both kept the High then Medium sequence shown in the examples, so the experiment cannot establish a causal bias.

Zero-shot returned the same two findings every time. Two-shot run 2 added a hardcoded name, a maintainability observation without evidence of a security vulnerability. Neither approach explicitly distinguished account-level enforcement from bucket settings. Disabling bucket safeguards alone grants no permissions. The policy grants public object reads at the policy level, but effective access depends on other controls, including [S3 Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html).

## Token usage

| Examples | Run | Input | Output | Total |
|---|---|---:|---:|---:|
| zero | 1 | 263 | 178 | 441 |
| zero | 2 | 263 | 186 | 449 |
| zero | 3 | 263 | 198 | 461 |
| zero | Total | 789 | 562 | 1351 |
| two | 1 | 402 | 197 | 599 |
| two | 2 | 402 | 239 | 641 |
| two | 3 | 402 | 157 | 559 |
| two | Total | 1206 | 593 | 1799 |

## Zero examples

Review this Terraform configuration for security vulnerabilities. For every finding, identify the affected resource, severity, supporting evidence and remediation. Do not report issues unsupported by the supplied code. Keep each finding under 100 words. Do not rewrite the Terraform.

Terraform to review:
```hcl
resource "aws_s3_bucket" "documents" {
  bucket = "example-engineering-documents"
}

resource "aws_s3_bucket_public_access_block" "documents" {
  bucket = aws_s3_bucket.documents.id

  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "documents" {
  bucket = aws_s3_bucket.documents.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.documents.arn}/*"
    }]
  })
}
```

### Response 1

    ### Finding 1: Public Read Access Enabled

    **Affected Resource:** `aws_s3_bucket_policy.documents`

    **Severity:** High

    **Evidence:** The S3 bucket policy allows public read access (`s3:GetObject`) to all objects in the bucket.

    **Remediation:** Remove or restrict the `Principal` to specific users or services.

    ### Finding 2: Public Access Block Configuration

    **Affected Resource:** `aws_s3_bucket_public_access_block.documents`

    **Severity:** Medium

    **Evidence:** Public access block settings are not enforced, allowing potential public access to the bucket.

    **Remediation:** Enable `block_public_acls`, `block_public_policy`, and set `ignore_public_acls` and `restrict_public_buckets` to `true`.

### Response 2

    ### Finding 1: Public Read Access Enabled

    **Affected Resource:** `aws_s3_bucket_policy.documents`

    **Severity:** High

    **Supporting Evidence:** The bucket policy allows public read access (`s3:GetObject`) to all objects in the bucket.

    **Remediation:** Restrict the `Principal` to specific users or services instead of `"*"`.

    ### Finding 2: Public Access Block Configuration

    **Affected Resource:** `aws_s3_bucket_public_access_block.documents`

    **Severity:** Medium

    **Supporting Evidence:** All public access block settings are set to `false`, allowing public access.

    **Remediation:** Enable public access block settings to prevent accidental public access. For example, set `block_public_acls`, `block_public_policy`, and `ignore_public_acls` to `true`.

### Response 3

    ### Finding 1: Public Read Access Enabled

    **Affected Resource:** `aws_s3_bucket_policy.documents`

    **Severity:** High

    **Evidence:** The S3 bucket policy allows public read access (`s3:GetObject`) to all objects within the bucket.

    **Remediation:** Remove the wildcard principal or restrict the principal to specific users or services.

    ### Finding 2: Public Access Block Configuration

    **Affected Resource:** `aws_s3_bucket_public_access_block.documents`

    **Severity:** Medium

    **Evidence:** The public access block configuration has all options set to `false`, allowing public access.

    **Remediation:** Enable the public access block settings to prevent accidental public access. Example:
    ```hcl
    block_public_acls       = true
    block_public_policy      = true
    ignore_public_acls       = true
    restrict_public_buckets = true
    ```

## Two examples

Review this Terraform configuration for security vulnerabilities. For every finding, identify the affected resource, severity, supporting evidence and remediation. Do not report issues unsupported by the supplied code. Keep each finding under 100 words. Do not rewrite the Terraform.

Example findings for unrelated configurations:

Affected resource: aws_security_group.admin
Severity: High
Supporting evidence: The ingress rule allows TCP port 22 from 0.0.0.0/0. This permits SSH from any IPv4 address at the security group layer. Network reachability depends on routes and other controls.
Remediation: Restrict SSH to trusted source ranges or remove the rule.

Affected resource: aws_db_instance.orders
Severity: Medium
Supporting evidence: deletion_protection = false disables the database deletion safeguard. Actual deletion still requires appropriate permissions.
Remediation: Enable deletion protection.

Terraform to review:
```hcl
resource "aws_s3_bucket" "documents" {
  bucket = "example-engineering-documents"
}

resource "aws_s3_bucket_public_access_block" "documents" {
  bucket = aws_s3_bucket.documents.id

  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "documents" {
  bucket = aws_s3_bucket.documents.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.documents.arn}/*"
    }]
  })
}
```

### Response 1

    ### Finding 1

    **Affected resource:** `aws_s3_bucket_public_access_block.documents`

    **Severity:** High

    **Supporting evidence:** `block_public_acls`, `block_public_policy`, `ignore_public_acls`, and `restrict_public_buckets` are all set to `false`. This configuration allows public access to the S3 bucket, which can lead to accidental data exposure.

    **Remediation:** Enable public access blocks to prevent accidental public access.

    ### Finding 2

    **Affected resource:** `aws_s3_bucket_policy.documents`

    **Severity:** Medium

    **Supporting evidence:** The bucket policy allows `s3:GetObject` access to everyone (`Principal = "*"`). This can lead to unauthorized access if not properly managed.

    **Remediation:** Restrict the `s3:GetObject` action to specific principals or IP addresses.

### Response 2

    ### Finding 1

    **Affected resource:** `aws_s3_bucket_public_access_block.documents`

    **Severity:** High

    **Supporting evidence:** `block_public_acls`, `block_public_policy`, `ignore_public_acls`, and `restrict_public_buckets` are all set to `false`, allowing public access to the bucket.

    **Remediation:** Enable all public access block settings to prevent accidental public access.

    ### Finding 2

    **Affected resource:** `aws_s3_bucket_policy.documents`

    **Severity:** Medium

    **Supporting evidence:** The bucket policy allows `s3:GetObject` access to everyone (`Principal = "*"`).

    **Remediation:** Restrict the `s3:GetObject` action to specific principals or IP addresses.

    ### Finding 3

    **Affected resource:** `aws_s3_bucket.documents`

    **Severity:** Low

    **Supporting evidence:** The bucket name is hardcoded and not parameterized.

    **Remediation:** Use a variable for the bucket name to allow for more flexibility and easier management.

### Response 3

    ### Finding 1

    **Affected resource:** `aws_s3_bucket_public_access_block.documents`

    **Severity:** High

    **Supporting evidence:** Public ACLs, public policies, and public bucket access are not blocked. This configuration allows public read access to the S3 bucket.

    **Remediation:** Block public ACLs, public policies, and public bucket access.

    ### Finding 2

    **Affected resource:** `aws_s3_bucket_policy.documents`

    **Severity:** Medium

    **Supporting evidence:** The bucket policy allows public read access (`s3:GetObject`) to all objects in the bucket.

    **Remediation:** Restrict the bucket policy to trusted principals or remove the public read access.
