# Deploy DocuMind on AWS EC2 with S3
1. Create a private S3 bucket, and an EC2 instance (Ubuntu) with an IAM role allowing s3:PutObject and s3:DeleteObject on it.
2. Open port 8501 only to your own IP. Put HTTPS in front before wider use.
3. Install Docker and the Compose plugin, copy the project, then `cp .env.example .env`.
4. Set DOCUMIND_ADMIN_PASSWORD and DOCUMIND_S3_BUCKET. On a small instance set DOCUMIND_SEMANTIC_SEARCH=false.
5. `docker compose up -d --build`

S3 holds copies of originals; the index stays on the instance disk. Lambda processing is not implemented (Celery does background work). A 7B model will not fit a free-tier instance.
