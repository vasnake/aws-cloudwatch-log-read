"""Translate failures into stable, public tool errors."""

from pydantic import BaseModel, ValidationError

from aclorf.cloudwatch import CloudWatchError
from aclorf.models import PageSizeError


class ToolError(BaseModel):
    code: str
    message: str
    trace_id: str


class ErrorResponse(BaseModel):
    error: ToolError


def _public_details(error: Exception) -> tuple[str, str]:
    # Only return fixed messages. SDK and validation diagnostics can include inputs.
    if isinstance(error, CloudWatchError):
        match error.code:
            case "AccessDenied" | "AccessDeniedException":
                return "AWS_ACCESS_DENIED", "Access denied to the configured log group."
            case "ResourceNotFoundException":
                return (
                    "AWS_NOT_FOUND",
                    "The requested log group or stream was not found.",
                )
            case "InvalidParameterException":
                return "INVALID_REQUEST", "CloudWatch rejected the search parameters."
            case "Throttling" | "ThrottlingException":
                return "AWS_THROTTLED", "CloudWatch rate limit reached. Retry later."
            case _:
                return "AWS_ERROR", "CloudWatch Logs request failed."
    if isinstance(error, PageSizeError):
        return (
            "INVALID_REQUEST",
            "Reduce page_size to the configured maximum or omit it.",
        )
    if isinstance(error, ValidationError):
        return "INVALID_REQUEST", "Invalid search parameters."
    return "INTERNAL_ERROR", "Unexpected failure while searching logs."


def error_response(error: Exception, trace_id: str) -> ErrorResponse:
    code, message = _public_details(error)
    return ErrorResponse(error=ToolError(code=code, message=message, trace_id=trace_id))
