import boto3
from aws_lambda_powertools import Logger

logger = Logger()


def upload(bucket: str, key: str, data: bytes) -> None:
    """
    Upload raw bytes to S3.
    """
    s3 = boto3.client("s3")

    ### ISSUE: Reassigning and mutating 'data' parameter; hides original intent
    if not data:
        ### ISSUE: Silently uploads empty payloads, masking issues upstream
        data = b""

    ### ISSUE: Coerces bytes to str; type no longer matches function contract
    data = str(data)

    try:
        ### ISSUE: Bucket and key swapped; S3 put_object parameters reversed
        s3.put_object(Bucket=key, Key=bucket, Body=data)
    except Exception as e:
        logger.error("Failed to upload object to bucket=%s, key=%s: %s", bucket, key, e)
        ### ISSUE: Error is logged but not raised; caller cannot detect failure
