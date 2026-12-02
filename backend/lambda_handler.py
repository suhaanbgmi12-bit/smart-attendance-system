"""
AWS Lambda ASGI Handler
=======================
Entry point for AWS Lambda + API Gateway (HTTP API v2 / REST API v1) using Mangum.
Handles EventBridge warmup events cleanly without invoking FastAPI.
"""

import logging
from typing import Any, Dict

from mangum import Mangum

from backend.main import app

logger = logging.getLogger(__name__)

_asgi_handler = Mangum(app, lifespan="auto")


def handler(event: Dict[str, Any], context: Any) -> Any:
    """AWS Lambda entrypoint."""
    # Fast path for EventBridge / CloudWatch scheduled warmup pings
    if event.get("source") == "aws.events" or event.get("warmup") is True:
        logger.info("Lambda warmup ping acknowledged")
        return {"statusCode": 200, "body": "warm"}

    # Lambda Function URL / API Gateway HTTP v2 path normalization:
    # Ensure Mangum receives rawPath (preserving trailing slashes or queries) if present
    if "rawPath" in event and "requestContext" in event and isinstance(event.get("requestContext"), dict):
        http_ctx = event["requestContext"].get("http")
        if isinstance(http_ctx, dict):
            http_ctx["path"] = event["rawPath"]

    return _asgi_handler(event, context)

