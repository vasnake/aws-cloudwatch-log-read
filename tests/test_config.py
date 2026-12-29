from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from aclorf.config import load_config

MINIMAL = "cloudwatch:\n  log_group: airflow-example-Task\n"


def test_minimal_and_example_share_defaults(tmp_path: Path) -> None:
    path = tmp_path / "minimal.yaml"
    path.write_text(MINIMAL)
    config = load_config(path)
    assert config == load_config(Path(__file__).parents[1] / "config/example.yaml")
    assert config.cloudwatch.log_group == "airflow-example-Task"
    assert config.server.host == "127.0.0.1"
    assert config.server.port == 8081
    assert config.aws.profile is None and config.aws.region is None
    assert config.limits.default_page_size == 200
    assert config.limits.max_page_size == 1000
    assert config.logging.level == "INFO"


@pytest.mark.parametrize(
    ("profile", "region"),
    [("dev", None), (None, "us-east-1"), ("dev", "us-east-1")],
)
def test_overrides(tmp_path: Path, profile: str | None, region: str | None) -> None:
    path = tmp_path / "custom.yaml"
    aws = {"profile": profile, "region": region}
    path.write_text(
        MINIMAL
        + yaml.safe_dump(
            {
                "aws": {k: v for k, v in aws.items() if v is not None},
                "server": {"host": "::1", "port": 9090},
                "limits": {"default_page_size": 5, "max_page_size": 5},
                "logging": {"level": "DEBUG"},
            }
        )
    )
    config = load_config(path)
    assert config.aws.model_dump() == aws
    assert config.server.host == "::1" and config.server.port == 9090
    assert config.limits.default_page_size == config.limits.max_page_size == 5
    assert config.logging.level == "DEBUG"


@pytest.mark.parametrize(
    "source",
    [
        "",
        "[]",
        "{}",
        "cloudwatch: {}",
        "cloudwatch: {log_group: '  '}",
        MINIMAL + "server: {host: 0.0.0.0}",
        MINIMAL + "server: {host: '::'}",
        MINIMAL + "server: {host: localhost}",
        MINIMAL + "server: {port: 0}",
        MINIMAL + "server: {port: 65536}",
        MINIMAL + "server: {port: true}",
        MINIMAL + "limits: {default_page_size: 0}",
        MINIMAL + "limits: {max_page_size: 10001}",
        MINIMAL + "limits: {max_page_size: 199}",
        MINIMAL + "logging: {level: UNKNOWN}",
        MINIMAL + "aws: {profile: ' '}",
        MINIMAL + "aws: {access_key: secret}",
        MINIMAL + "unknown: true",
    ],
)
def test_invalid_settings(tmp_path: Path, source: str) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(source)
    with pytest.raises(ValidationError) as error:
        load_config(path)
    assert "secret" not in str(error.value)


def test_missing_and_malformed_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    with pytest.raises(FileNotFoundError):
        load_config(path)
    path.write_text("cloudwatch: [")
    with pytest.raises(yaml.YAMLError):
        load_config(path)


def test_snapshot_survives_file_change(tmp_path: Path) -> None:
    path = tmp_path / "instance.yaml"
    path.write_text(MINIMAL)
    original = load_config(path)
    path.write_text("cloudwatch: {log_group: another-group}")
    assert original.cloudwatch.log_group == "airflow-example-Task"
    assert load_config(path).cloudwatch.log_group == "another-group"
    with pytest.raises(ValidationError):
        original.cloudwatch.log_group = "another-group"  # ty: ignore[invalid-assignment]
