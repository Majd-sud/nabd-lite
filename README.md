# Nabd Lite

A one-day cloud portfolio project built for a data/AI/cloud-oriented software engineering portfolio.

## What it does

- Upload CSV datasets
- Calculate data-quality score
- Detect missing values
- Detect duplicate rows
- Detect numeric anomalies using Z-scores
- Store files locally during development
- Store files in AWS S3 in cloud mode
- Expose REST APIs with FastAPI
- Provide a dashboard UI
- Run in Docker
- Run on AWS Lambda using Mangum
- CI workflow with GitHub Actions

## Architecture

```text
Browser
   |
   v
FastAPI
   |
   +--> CSV Validation
   |
   +--> Data Quality Engine
   |
   +--> Anomaly Detection
   |
   +--> Local Storage / AWS S3
```

Cloud deployment:

```text
User
 |
 v
API Gateway
 |
 v
AWS Lambda
 |
 +--> FastAPI
 |
 +--> Amazon S3
```
