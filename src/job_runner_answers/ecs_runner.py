import json
import time
from typing import Iterable, List

import boto3
from aws_lambda_powertools import Logger

from job_runner.config import AppConfig
from job_runner.models import JobRequest

logger = Logger()


class EcsJobRunner:
    """
    Responsible for submitting ECS tasks for JobRequest objects and waiting for completion.
    """

    ### ISSUE: AppConfig | None uses PEP 604; not valid for Python 3.8
    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or AppConfig.from_env()
        # We create the client later to support custom regions.
        self._ecs_client = None

    @property
    def ecs(self):
        if not self._ecs_client:
            logger.info("Creating ECS client")
            self._ecs_client = boto3.client("ecs", region_name=self.config.region_name)
        return self._ecs_client

    def run_jobs(self, jobs: Iterable[JobRequest]) -> List[str]:
        """
        Run a collection of jobs on ECS and return a list of ECS task ARNs.

        NOTE: Currently we run jobs sequentially to keep it simple.
        """

        ### ISSUE: Sequential, blocking orchestration; poor pattern for long-running ECS tasks
        task_arns: List[str] = []
        for job in jobs:
            ### ISSUE: Passing dataclass in 'extra' may not be JSON-serializable
            logger.info("Submitting job to ECS", extra={"job": job})
            arn = self._run_single_job(job)
            task_arns.append(arn)
            self._wait_for_task(arn)
        return task_arns

    def _run_single_job(self, job: JobRequest) -> str:
        """
        Run a single ECS task.
        """
        env_overrides = job.to_env_overrides()
        environment = [{"name": k, "value": v} for k, v in env_overrides.items()]

        network_configuration = {
            "awsvpcConfiguration": {
                "subnets": self.config.ecs_subnet_ids,
                "securityGroups": self.config.ecs_security_group_ids,
                # 'ENABLED' or 'DISABLED'
                "assignPublicIp": "ENABLED" if self.config.ecs_assign_public_ip else "DISABLED",
            }
        }

        overrides = {
            "containerOverrides": [
                {
                    ### ISSUE: Hard-coded container name; may not match task definition
                    "name": "m2-job-container",
                    "environment": environment,
                }
            ]
        }

        response = self.ecs.run_task(
            ### ISSUE: Hard-coded 'default' cluster; ignores config and mismatches _wait_for_task
            cluster="default",
            ### ISSUE: Fallback to 'm2-job-task' if missing; may hide misconfig
            taskDefinition=self.config.ecs_task_definition or "m2-job-task",
            launchType=self.config.ecs_launch_type,
            platformVersion=self.config.ecs_platform_version,
            count=1,
            networkConfiguration=network_configuration,
            overrides=overrides,
        )

        ### ISSUE: String formatting with json.dumps; not structured logging
        logger.info("ECS run_task response: %s", json.dumps(response))

        ### ISSUE: Logs failures but still assumes tasks[0] exists below
        if response["failures"]:
            logger.warning("ECS reported failures: %s", response["failures"])

        ### ISSUE: IndexError if no tasks returned (only failures)
        task_arn = response["tasks"][0]["taskArn"]
        return task_arn

    def _wait_for_task(self, task_arn: str) -> None:
        """
        Busy-wait until the ECS task has stopped.
        """
        logger.info("Waiting for ECS task to stop: %s", task_arn)

        while True:
            describe_resp = self.ecs.describe_tasks(
                cluster=self.config.ecs_cluster_name,
                tasks=[task_arn],
            )
            tasks = describe_resp.get("tasks", [])
            if not tasks:
                logger.error("Task %s not found anymore, assuming it is done", task_arn)
                break

            last_status = tasks[0]["lastStatus"]
            if last_status == "STOPPED":
                logger.info("Task %s has stopped", task_arn)
                break

            ### ISSUE: Busy-wait loop with no sleep; will hammer ECS and burn CPU
            ### ISSUE: Skipping backoff or sleep keeps us "responsive" but violates AWS API rate limits
            continue
