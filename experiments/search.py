# /// script
# requires-python = "==3.13.*"
# dependencies = ["boto3>=1.35,<2"]
# ///
"""Check CloudWatch search behavior against two known MWAA streams on the host."""

import argparse
import re
from contextlib import closing
from datetime import datetime

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

RUN = "run_id=scheduled__2026-12-28T17_15_00+00_00"
COLD = f"dag_id=cold_games_recommendation/{RUN}/task_id=watch_step_cold_games_recommendation/attempt=1.log"
TRAIN = (
    f"dag_id=games_recommendation/{RUN}/task_id=watch_step_model_training/attempt=1.log"
)
BEGIN = datetime.fromisoformat("2026-12-28T18:31:00Z")
END = datetime.fromisoformat("2026-12-28T18:32:00Z")


def literal(text):
    # CloudWatch's regex dialect accepts ASCII hex escapes for punctuation.
    if not text or not text.isascii():
        raise ValueError("Expected nonempty ASCII text")
    body = "".join(c if c.isalnum() else f"\\x{ord(c):02X}" for c in text)
    if len(body) + 2 > 1024:
        raise ValueError("Encoded pattern exceeds the CloudWatch limit")
    return f"%{body}%"


def fetch(logs, group, *, limit=100, **filters):
    request = dict(
        logGroupName=group,
        startTime=int(BEGIN.timestamp() * 1000),
        endTime=int(END.timestamp() * 1000) - 1,
        limit=limit,
        **filters,
    )
    events = {}
    seen = set()
    for page in range(1, 21):
        response = logs.filter_log_events(**request)
        batch = response["events"]
        if len(batch) > limit:
            raise RuntimeError("Page exceeded requested event count")
        for event in batch:
            key = event["eventId"]
            if key in events:
                raise RuntimeError("Duplicate event ID during pagination")
            events[key] = event
        token = response.get("nextToken")
        if not token:
            return events, page
        if token in seen:
            raise RuntimeError("Repeated continuation token")
        seen.add(token)
        request["nextToken"] = token
    raise RuntimeError("Stopped at 20 pages before reaching the end")


def run(logs, group):
    streams = [COLD, TRAIN]
    baseline, pages = fetch(logs, group, logStreamNames=streams)
    print(f"Baseline: {len(baseline)} events in {pages} page(s)")

    # Local comparisons are a test oracle only. AWS performs every search.
    def ids(test):
        return {key for key, event in baseline.items() if test(event)}

    cold = ids(lambda e: e["logStreamName"] == COLD)
    train = ids(lambda e: e["logStreamName"] == TRAIN)
    if not cold or not train or cold | train != set(baseline):
        raise RuntimeError(
            "Expected both sample streams. Check group, event times and retention."
        )

    failures = 0

    def check(label, expected, *, paged=False, **filters):
        nonlocal failures
        try:
            actual, pages = fetch(logs, group, **filters)
        except (ClientError, RuntimeError) as error:
            print(f"FAIL {label}: {reason(error)}")
            failures += 1
            return
        ok = actual.keys() == expected and (not paged or pages > 1)
        failures += int(not ok)
        print(
            f"{'PASS' if ok else 'FAIL'} {label}: expected {len(expected)}, received {len(actual)}, pages {pages}"
        )

    check("exact stream", cold, logStreamNames=[COLD])
    check("attempt prefix", train, logStreamNamePrefix=TRAIN.removesuffix("log"))
    check("pagination", set(baseline), paged=True, limit=2, logStreamNames=streams)

    cases = [
        ("inside word", "tepSenso"),
        ("literal dot", "EmrStepSensor.execute"),
        ("quotes and underscore", "'aws_default'"),
        ("braces and colon", "{baseoperator.py:416}"),
        ("spaces and punctuation", "outside TaskInstance!"),
        ("parentheses", "Task(EmrStepSensor)"),
        ("timestamp plus sign", "17:15:00+00:00"),
        ("case sensitivity", "emrstepsensor.execute"),
        ("literal wildcard", "EmrStepSensor.*execute"),
    ]
    for label, text in cases:
        expected = ids(lambda e, text=text: text in e["message"])
        if not expected and label not in ("case sensitivity", "literal wildcard"):
            print(f"INCONCLUSIVE {label}: no positive example in baseline")
            failures += 1
            continue
        check(label, expected, logStreamNames=streams, filterPattern=literal(text))

    regex = r"WARNING|UP_FOR_RESCHEDULE"
    expected = ids(lambda e: re.search(regex, e["message"]))
    if not expected:
        raise RuntimeError("Missing native regex examples in baseline")
    check("native regex", expected, logStreamNames=streams, filterPattern=f"%{regex}%")
    return failures


def reason(error):
    if isinstance(error, ClientError):
        return error.response["Error"]["Code"]
    if isinstance(error, BotoCoreError):
        return type(error).__name__
    return str(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_group")
    parser.add_argument("--profile")
    parser.add_argument("--region")
    args = parser.parse_args()
    try:
        session = boto3.Session(profile_name=args.profile, region_name=args.region)
        config = Config(
            connect_timeout=5, read_timeout=10, retries={"total_max_attempts": 3}
        )
        with closing(session.client("logs", config=config)) as logs:
            failures = run(logs, args.log_group)
    except (ClientError, BotoCoreError, RuntimeError) as error:
        parser.exit(1, f"STOP: {reason(error)}\n")
    if failures:
        parser.exit(1, f"{failures} checks failed or inconclusive.\n")


if __name__ == "__main__":
    main()
