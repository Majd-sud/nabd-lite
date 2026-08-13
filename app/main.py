from __future__ import annotations

import csv
import io
import os
import statistics
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

APP_NAME = "Nabd Lite"
LOCAL_MODE = os.getenv("LOCAL_MODE", "true").lower() == "true"
S3_BUCKET = os.getenv("S3_BUCKET", "")
AWS_REGION = os.getenv("AWS_REGION", "me-south-1")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

app = FastAPI(
    title=APP_NAME,
    description="Cloud-ready government-style data quality and anomaly analytics demo.",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

DATASETS: dict[str, dict[str, Any]] = {}

s3 = None
if not LOCAL_MODE:
    s3 = boto3.client("s3", region_name=AWS_REGION)


class DatasetResponse(BaseModel):
    id: str
    filename: str
    rows: int
    columns: list[str]
    quality_score: float
    missing_cells: int
    duplicate_rows: int
    uploaded_at: str
    storage: str


def parse_csv(content: bytes) -> tuple[list[dict[str, str]], list[str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV has no header row.")

    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=400, detail="CSV contains no data rows.")

    return rows, list(reader.fieldnames)


def quality_metrics(rows: list[dict[str, str]], columns: list[str]) -> dict[str, Any]:
    total_cells = len(rows) * len(columns)
    missing = 0

    for row in rows:
        for column in columns:
            value = row.get(column)
            if value is None or str(value).strip() == "":
                missing += 1

    canonical = [tuple((row.get(c) or "").strip() for c in columns) for row in rows]
    duplicates = len(canonical) - len(set(canonical))

    completeness = 100.0 if total_cells == 0 else ((total_cells - missing) / total_cells) * 100
    uniqueness = 100.0 if len(rows) == 0 else ((len(rows) - duplicates) / len(rows)) * 100
    score = round((completeness * 0.7) + (uniqueness * 0.3), 2)

    return {
        "quality_score": score,
        "missing_cells": missing,
        "duplicate_rows": duplicates,
        "completeness": round(completeness, 2),
        "uniqueness": round(uniqueness, 2),
    }


def detect_numeric_anomalies(rows: list[dict[str, str]], columns: list[str]) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []

    for column in columns:
        numeric: list[tuple[int, float]] = []

        for index, row in enumerate(rows):
            raw = (row.get(column) or "").strip().replace(",", "")
            try:
                numeric.append((index, float(raw)))
            except ValueError:
                continue

        if len(numeric) < 5:
            continue

        values = [value for _, value in numeric]
        mean = statistics.mean(values)
        stdev = statistics.pstdev(values)

        if stdev == 0:
            continue

        for index, value in numeric:
            z = abs((value - mean) / stdev)
            if z >= 2.5:
                anomalies.append(
                    {
                        "row": index + 2,
                        "column": column,
                        "value": value,
                        "z_score": round(z, 2),
                        "message": f"Unusual value detected in {column}",
                    }
                )

    return anomalies[:50]


def store_file(dataset_id: str, filename: str, content: bytes) -> str:
    safe_name = Path(filename).name
    object_name = f"{dataset_id}-{safe_name}"

    if LOCAL_MODE:
        path = DATA_DIR / object_name
        path.write_bytes(content)
        return f"local://{object_name}"

    if not S3_BUCKET:
        raise HTTPException(status_code=500, detail="S3_BUCKET is not configured.")

    try:
        s3.put_object(
            Bucket=S3_BUCKET,
            Key=f"datasets/{object_name}",
            Body=content,
            ContentType="text/csv",
            ServerSideEncryption="AES256",
        )
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(status_code=500, detail=f"S3 upload failed: {exc}")

    return f"s3://{S3_BUCKET}/datasets/{object_name}"


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": APP_NAME,
        "mode": "local" if LOCAL_MODE else "aws",
    }


@app.post("/api/datasets", response_model=DatasetResponse)
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a CSV file.")

    content = await file.read()

    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Demo limit is 5 MB.")

    rows, columns = parse_csv(content)
    metrics = quality_metrics(rows, columns)
    anomalies = detect_numeric_anomalies(rows, columns)

    dataset_id = str(uuid.uuid4())[:8]
    location = store_file(dataset_id, file.filename, content)

    dataset = {
        "id": dataset_id,
        "filename": Path(file.filename).name,
        "rows": len(rows),
        "columns": columns,
        **metrics,
        "anomalies": anomalies,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "storage": location,
    }

    DATASETS[dataset_id] = dataset
    return dataset


@app.get("/api/datasets")
def list_datasets():
    return list(DATASETS.values())


@app.get("/api/datasets/{dataset_id}")
def get_dataset(dataset_id: str):
    dataset = DATASETS.get(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


@app.get("/api/datasets/{dataset_id}/anomalies")
def get_anomalies(dataset_id: str):
    dataset = DATASETS.get(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    return {
        "dataset_id": dataset_id,
        "count": len(dataset["anomalies"]),
        "anomalies": dataset["anomalies"],
    }
