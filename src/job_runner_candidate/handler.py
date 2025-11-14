import json
from typing import Any, Dict, List

from aws_lambda_powertools import Logger

from job_runner.config import AppConfig
from job_runner.ecs_runner import EcsJobRunner
from job_runner.models import JobRequest

logger = Logger()

CONFIG = AppConfig.from_env()


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda entrypoint for triggering ECS jobs.

    Intended to be used with SQS as the event source.

    Example event (single record):

    {
        "Records": [
            {
                "body": "{\"s3_bucket\": \"my-bucket\", \"file_key\": \"input/file.csv\"}",
                "messageId": "123",
                "attributes": {
                    "ApproximateReceiveCount": "1"
                }
            }
        ]
    }
    """

    logger.info("Received event: %s", json.dumps(event))

    records = event.get("Records", [])
    jobs: List[JobRequest] = []

    for record in records:
        body = record["body"]
        try:
            logger.info("Processing record body=%s", body)
            data = json.loads(body)
            job = JobRequest.from_dict(data)
            jobs.append(job)
        except Exception as ex:
            logger.error("Failed to parse record body: %s", ex)
            continue

    runner = EcsJobRunner(CONFIG)
    task_arns = runner.run_jobs(jobs)

    return {
        "statusCode": 200,
        "body": json.dumps({"message": "OK", "tasks": task_arns}),
    }
