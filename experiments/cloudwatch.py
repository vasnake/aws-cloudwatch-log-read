# /// script
# requires-python = "==3.13.*"
# dependencies = ["boto3>=1.35,<2"]
# ///
"""Run on the AWS-enabled host to check access to one CloudWatch log group."""

import argparse
import time
from contextlib import closing

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    NoCredentialsError,
    NoRegionError,
    ProfileNotFound,
)


def check(log_group: str, profile: str | None, region: str | None) -> None:
    session = boto3.Session(profile_name=profile, region_name=region)
    config = Config(connect_timeout=5, read_timeout=10, retries={"total_max_attempts": 2})
    with closing(session.client("logs", config=config)) as logs:
        print(f"Checking CloudWatch Logs in {logs.meta.region_name}")
        now_ms = time.time_ns() // 1_000_000
        # A successful first page verifies permission even if it contains no events.
        logs.filter_log_events(
            logGroupName=log_group,
            startTime=now_ms - 300_000,
            endTime=now_ms,
            limit=1,
        )
    print("PASS: FilterLogEvents succeeded. No log contents displayed.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_group", help="Exact CloudWatch Logs group name")
    parser.add_argument("--profile", help="Override the AWS profile")
    parser.add_argument("--region", help="Override the AWS region")
    args = parser.parse_args()
    try:
        check(args.log_group, args.profile, args.region)
    except ProfileNotFound:
        parser.exit(1, "FAIL: AWS profile not found. Check --profile.\n")
    except NoRegionError:
        parser.exit(1, "FAIL: No AWS region configured. Supply --region.\n")
    except NoCredentialsError:
        parser.exit(1, "FAIL: No AWS credentials found. Check the host profile.\n")
    except ClientError as error:
        code = error.response["Error"]["Code"]
        parser.exit(1, f"FAIL: AWS returned {code}. Check region, group and permissions.\n")
    except BotoCoreError as error:
        parser.exit(1, f"FAIL: AWS SDK error ({type(error).__name__}).\n")


if __name__ == "__main__":
    main()
