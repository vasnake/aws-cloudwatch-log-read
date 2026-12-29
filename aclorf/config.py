"""Load a single immutable configuration snapshot at startup."""

from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Settings(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, hide_input_in_errors=True
    )


class ServerConfig(Settings):
    host: str = "127.0.0.1"
    port: int = Field(default=8081, ge=1, le=65535)

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        address = ip_address(value)
        if address.is_unspecified:
            raise ValueError("Choose a specific listening IP address")
        return str(address)


class AwsConfig(Settings):
    profile: NonBlank | None = None
    region: NonBlank | None = None


class CloudWatchConfig(Settings):
    log_group: NonBlank


class LimitsConfig(Settings):
    default_page_size: int = Field(default=200, gt=0)
    max_page_size: int = Field(default=1000, gt=0, le=10_000)

    @model_validator(mode="after")
    def validate_page_sizes(self) -> Self:
        if self.default_page_size > self.max_page_size:
            raise ValueError("default_page_size must not exceed max_page_size")
        return self


class LoggingConfig(Settings):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"


class Config(Settings):
    cloudwatch: CloudWatchConfig
    server: ServerConfig = Field(default_factory=ServerConfig)
    aws: AwsConfig = Field(default_factory=AwsConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


def load_config(path: Path) -> Config:
    """Read the selected file once, without resolving AWS credentials."""
    with path.open(encoding="utf-8") as source:
        return Config.model_validate(yaml.safe_load(source))
