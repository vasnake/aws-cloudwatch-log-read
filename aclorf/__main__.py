"""Start aclorf with one configuration file and one CloudWatch client.

uv run python -m aclorf --config config/airflow-task.yaml
"""

import argparse
from contextlib import closing
from pathlib import Path

import boto3
import yaml
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from aclorf.cloudwatch import CloudWatchReader
from aclorf.config import load_config
from aclorf.observability import configure_logging
from aclorf.server import serve


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m aclorf", description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="Instance YAML file")
    args = parser.parse_args()
    try:
        config = load_config(args.config)
    except ValidationError as error:
        parser.error(str(error))
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        parser.error(f"Cannot read YAML configuration ({type(error).__name__})")

    configure_logging(config.logging)
    try:
        session = boto3.Session(
            profile_name=config.aws.profile, region_name=config.aws.region
        )
        client = session.client("logs")
    except (BotoCoreError, ClientError) as error:
        parser.exit(
            1, f"Could not initialize CloudWatch Logs ({type(error).__name__})\n"
        )

    with closing(client):
        reader = CloudWatchReader(client, config.cloudwatch.log_group, config.limits)
        serve(config, reader.search)


if __name__ == "__main__":
    main()
