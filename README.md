## Job Runner Overview

This Lambda-based service coordinates an end-to-end data processing workflow. At a high level it consumes SQS messages, spins up ECS tasks to process S3 objects, and persists a summary back to S3.

### 1. Event Intake (`job_runner.handler`)
- SQS triggers the `lambda_handler`, delivering one or more job descriptions.
- Each record body is parsed into a `JobRequest`, capturing bucket/key details plus optional metadata such as correlation IDs, timestamps, and priority.
- The handler instantiates an `EcsJobRunner` with the shared `AppConfig` so every job runs with the same networking, task definition, and region settings.
- After dispatching jobs, the handler responds with HTTP 200 along with the list of ECS task ARNs for observability.

### 2. Configuration (`job_runner.config.AppConfig`)
- `AppConfig.from_env()` reads cluster, task definition, networking IDs, launch type, platform version, and target region from environment variables.
- The dataclass provides a single source of truth for anything the Lambda or ECS client needs, ensuring consistent behavior between submission and polling.

### 3. ECS Orchestration (`job_runner.ecs_runner.EcsJobRunner`)
- `run_jobs` loops through each `JobRequest`, deriving container environment overrides from the job metadata.
- `_run_single_job` invokes `run_task` with the configured cluster, networking, and overrides, returning the task ARN used for tracking.
- `_wait_for_task` polls ECS until the task transitions to `STOPPED`, guaranteeing sequential, fully-completed processing before the next job starts.

### 4. Job Payload (`job_runner.models.JobRequest`)
- `JobRequest.from_dict` normalizes raw JSON into typed fields (bucket, key, correlation ID, timestamps, attributes, etc.).
- `to_env_overrides` exposes the job metadata as environment variables so the downstream ECS container can locate the S3 object and retain traceability.

### 5. Data Processing (`job_runner.file_processor.process_file`)
- The ECS task downloads the source CSV from S3 using the job’s bucket/key.
- It parses the CSV, performs simple aggregations (unique customers, total amount, average amount), and generates a summary report.
- The summary CSV is uploaded back to S3 under the `output/` prefix so downstream consumers can pick it up.

### 6. Utility Layer (`job_runner.utils.upload`)
- Provides a small helper that wraps `boto3` S3 uploads, ensuring consistent logging and client creation when writing artifacts.

### End-to-End Flow Recap
1. An upstream producer drops a record onto the SQS queue describing an S3 object to process.
2. Lambda ingests the batch, converts each message into a `JobRequest`, and submits ECS tasks via `EcsJobRunner`.
3. Each ECS task starts the container, downloads the file, runs `process_file`, and pushes a summary back to S3.
4. Lambda waits for completion, reports the set of task ARNs, and the workflow is done.
