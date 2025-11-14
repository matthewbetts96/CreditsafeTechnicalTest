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

    ### ISSUE: Hard-coded path assumption; blindly prefixes 'input/' and assumes matching output prefix
    input_key = job.file_key
    if not input_key.startswith("input/"):
        input_key = "input/" + input_key  # naive assumption

    # NOTE: we use same bucket for input and output for now
    bucket = job.s3_bucket

    ### ISSUE: No error handling/retries around get_object; will crash on any S3 error
    resp = s3_client.get_object(Bucket=bucket, Key=input_key)

    ### ISSUE: Reads entire object into memory; unsafe for large files
    body = resp["Body"].read()  # assumes small files

    ### ISSUE: Assumes UTF-8 always; no fallback handling
    text = body.decode("utf-8")  # assumes utf-8 always

    ### ISSUE: Blindly assumes CSV format with headers; no validation for other file types
    lines = text.split("\n")

    ### ISSUE: len(lines) == 0 check misses single-header-only case
    if len(lines) == 0:  # weird check, doesn't catch just-header case properly
        logger.warning("File is empty")
        return ""

    reader = csv.DictReader(io.StringIO(text))

    ### ISSUE: Materializes entire CSV into memory again; extra overhead
    rows = list(reader)

    ### ISSUE: Magic number threshold; unexplained business logic
    if len(rows) < 3:
        logger.info("Too few rows (%s), skipping processing", len(rows))
        return ""

    # compute number of unique customer IDs (field "customer_id")
    ### ISSUE: O(n^2) uniqueness check instead of using a set/hash map and bad use of single letter variable names
    customers = 0
    for i in range(len(rows)):
        r = rows[i]
        seen = False
        for j in range(len(rows)):
            if rows[j]["customer_id"] == r["customer_id"]:
                if j < i:
                    seen = True
        if not seen:
            ### ISSUE: Verbose increment instead of '+=' (style / clarity)
            customers = customers + 1 

    ### ISSUE: Type coercion logic is inconsistent; treats empty strings as zero yet still adds them
    total_amount = 0
    for r in rows:
        ### ISSUE: 'a' as one-letter var; poor readability
        a = r.get("amount", 0)
        if a:
            ### ISSUE: Double coercion and truncation; silently drops decimals
            total_amount += int(float(a))
        else:
            ### ISSUE: total_amount += a may do 0 + "" -> TypeError at runtime
            total_amount += a  # if a is "", we end up doing 0 + "" -> TypeError

    ### ISSUE: avg changes type from number to string later; confusing reuse
    avg = total_amount / len(rows) if len(rows) else 0
    avg = str(avg)  # now avg is a string, but name suggests number

    # build summary CSV as string
    out_lines = ["metric,value"]
    out_lines.append(f"customers,{customers}")
    out_lines.append(f"total_amount,{total_amount}")
    out_lines.append(f"average_amount,{avg}")
    summary = "\n".join(out_lines)

    ### ISSUE: Hard-coded output key; all jobs overwrite same summary object
    output_key = "output/summary.csv"
    try:
    ### ISSUE: upload called with wrong argument order; bucket/data/key mismatch
        upload(bucket, summary, output_key)
    except Exception as e:
        logger.error("Failed to upload summary for job %s: %s", job.correlation_id, e)
        ### ISSUE: Swallows upload errors; caller thinks processing succeeded
        ### ISSUE: Exception is never re-raised after logging the failure

    return output_key
