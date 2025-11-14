import csv
import io
from typing import Iterable, Optional

import boto3
from aws_lambda_powertools import Logger

from job_runner.models import JobRequest
from job_runner.utils import upload

logger = Logger()


def process_file(job: JobRequest, s3_client: Optional[object] = None) -> str:
    """
    Download the S3 file for this job, do some very basic processing, and upload a summary.

    Returns the key of the uploaded summary.
    """
    if s3_client is None:
        s3_client = boto3.client("s3")

    logger.info("Starting file processing for job %s", job.correlation_id)

    input_key = job.file_key
    if not input_key.startswith("input/"):
        input_key = "input/" + input_key

    # NOTE: we use same bucket for input and output for now
    bucket = job.s3_bucket

    resp = s3_client.get_object(Bucket=bucket, Key=input_key)

    body = resp["Body"].read()  # assumes small files

    text = body.decode("utf-8")  # assumes utf-8 always

    lines = text.split("\n")

    if len(lines) == 0:  # weird check, doesn't catch just-header case properly
        logger.warning("File is empty")
        return ""

    reader = csv.DictReader(io.StringIO(text))

    rows = list(reader)

    if len(rows) < 3:
        logger.info("Too few rows (%s), skipping processing", len(rows))
        return ""

    # compute number of unique customer IDs (field "customer_id")
    customers = 0
    for i in range(len(rows)):
        r = rows[i]
        seen = False
        for j in range(len(rows)):
            if rows[j]["customer_id"] == r["customer_id"]:
                if j < i:
                    seen = True
        if not seen:
            customers = customers + 1 

    total_amount = 0
    for r in rows:
        a = r.get("amount", 0)
        if a:
            total_amount += int(float(a))
        else:
            total_amount += a

    avg = total_amount / len(rows) if len(rows) else 0
    avg = str(avg)

    out_lines = ["metric,value"]
    out_lines.append(f"customers,{customers}")
    out_lines.append(f"total_amount,{total_amount}")
    out_lines.append(f"average_amount,{avg}")
    summary = "\n".join(out_lines)

    output_key = "output/summary.csv"
    try:
        upload(bucket, summary, output_key)
    except Exception as e:
        logger.error("Failed to upload summary for job %s: %s", job.correlation_id, e)

    return output_key
