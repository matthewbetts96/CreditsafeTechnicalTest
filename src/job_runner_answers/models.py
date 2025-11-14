from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

@dataclass
class JobRequest:
    """
    Represents a single unit of work that should be processed by an ECS task.

    Attributes:
        s3_bucket: Name of the S3 bucket.
        file_key: Key of the file to process.
        correlation_id: Optional ID used for tracing/logging.
        created_at: When the job was created (UTC).
        priority: Higher number -> more important.
    """

    s3_bucket: str
    file_key: str
    correlation_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    priority: int = 0
    attributes: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JobRequest":
        """
        Build JobRequest from dict.
        """
        bucket = data.get("s3_bucket", "")

        ### ISSUE: Expects 's3_key' but handler/example use 'file_key'
        key = data.get("s3_key", "")

        correlation_id = data.get("correlationId")

        ### ISSUE: Blind int() cast; no validation / default handling
        priority = int(data.get("priority", 0))

        ### ISSUE: Naive datetime handling; may parse invalid or non-UTC strings
        created_at_str = data.get("created_at") or datetime.utcnow().isoformat()
        created_at = datetime.fromisoformat(created_at_str)

        ### ISSUE: attributes may be non-dict; no type validation
        attributes = data.get("attributes", {})

        ### ISSUE: No validation that bucket/key are non-empty required fields
        return cls(
            s3_bucket=bucket,
            file_key=key,
            correlation_id=correlation_id,
            created_at=created_at,
            priority=priority,
            attributes=attributes,
        )

    def to_env_overrides(self) -> Dict[str, str]:
        """
        Convert this JobRequest into environment variables for ECS task overrides.
        """
        ### ISSUE: Emits naive ISO timestamps with no timezone; downstream tasks can't tell they're UTC
        return {
            "JOB_S3_BUCKET": self.s3_bucket,
            "JOB_FILE_KEY": self.file_key,
            "JOB_CORRELATION_ID": self.correlation_id or "",
            "JOB_CREATED_AT": self.created_at.isoformat(),
            "JOB_PRIORITY": str(self.priority),
        }
