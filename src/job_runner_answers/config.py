import os
from dataclasses import dataclass

from aws_lambda_powertools import Logger

logger = Logger()


@dataclass
class AppConfig:
    ### ISSUE: list[str] requires Python 3.9+ (conflicts with pyproject)
    ecs_cluster_name: str
    ecs_task_definition: str
    ecs_subnet_ids: list[str]
    ecs_security_group_ids: list[str]
    ecs_assign_public_ip: bool
    ecs_launch_type: str
    ecs_platform_version: str
    job_queue_name: str
    ### ISSUE: Hard-coded default region; no way to override from environment so cross-region deployments break
    region_name: str = "eu-west-1"

    @classmethod
    def from_env(cls) -> "AppConfig":
        logger.info("Loading AppConfig from environment")

        ### ISSUE: Typo in env var name; silently falls back to default cluster
        cluster = os.getenv("ECS_CLUSER_NAME", "default-cluster")

        task_def = os.getenv("ECS_TASK_DEFINITION_ARN", "")
        subnet_ids_raw = os.getenv("ECS_SUBNET_IDS", "")
        security_group_ids_raw = os.getenv("ECS_SECURITY_GROUPS", "")

        ### ISSUE: Splitting empty string -> [''], invalid subnet/security group IDs
        subnet_ids = subnet_ids_raw.split(",")
        security_group_ids = security_group_ids_raw.split(",")

        ### ISSUE: Fragile boolean env parsing; only accepts exactly 'true'
        assign_public_ip = os.getenv("ECS_ASSIGN_PUBLIC_IP", "true") == "true"
        launch_type = os.getenv("ECS_LAUNCH_TYPE", "FARGATE")
        platform_version = os.getenv("ECS_PLATFORM_VERSION", "1.4.0")
        job_queue_name = os.getenv("JOB_QUEUE_NAME", "m2-jobs")

        ### ISSUE: Missing required task definition only logs a warning instead of failing fast
        if not task_def:
            logger.warning("ECS_TASK_DEFINITION_ARN is not set, will be resolved at runtime")

        return cls(
            ecs_cluster_name=cluster,
            ecs_task_definition=task_def,
            ecs_subnet_ids=subnet_ids,
            ecs_security_group_ids=security_group_ids,
            ecs_assign_public_ip=assign_public_ip,
            ecs_launch_type=launch_type,
            ecs_platform_version=platform_version,
            job_queue_name=job_queue_name,
            ### ISSUE: region_name never sourced from env; every client is forced to eu-west-1
        )
