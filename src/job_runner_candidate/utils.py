import boto3
from aws_lambda_powertools import Logger

logger = Logger()


def upload(bucket: str, key: str, data: bytes) -> None:
    """
    Upload raw bytes to S3.
    """
    s3 = boto3.client("s3")

    if not data:
        data = b""

    data = str(data)

    try:
        s3.put_object(Bucket=key, Key=bucket, Body=data)
    except Exception as e:
        logger.error("Failed to upload object to bucket=%s, key=%s: %s", bucket, key, e)
