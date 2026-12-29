"""Compare quoted and regex CloudWatch filters on the N015 sample streams."""

import argparse
from contextlib import closing
from statistics import median
from time import perf_counter

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from aclorf.models import literal_pattern
from experiments.search import COLD, TRAIN, fetch, reason

# The last case tests whether a quoted asterisk changes the match semantics.
CASES = (
    "tepSenso",
    "aws_default",
    "EmrStepSensor.execute",
    "outside TaskInstance!",
    "{baseoperator.py:416}",
    "Task(EmrStepSensor)",
    "17:15:00+00:00",
    "EmrStepSensor.*execute",
)


def measure(logs, group, pattern, expected):
    start = perf_counter()
    actual, calls = fetch(
        logs, group, logStreamNames=[COLD, TRAIN], filterPattern=pattern
    )
    elapsed_ms = (perf_counter() - start) * 1000
    missing = len(expected - actual.keys())
    extra = len(actual.keys() - expected)
    return missing, extra, calls, elapsed_ms


def compare(logs, group, text, expected, rounds):
    patterns = {"quoted": f'"{text}"', "regex": literal_pattern(text)}
    print(f"{text!r} expected={len(expected)}")
    if not expected and text != "EmrStepSensor.*execute":
        print("  INCONCLUSIVE: no matching sample")
        return False

    # Check correctness first. Exclude these warm-up requests from timings.
    equivalent = True
    for name, pattern in patterns.items():
        try:
            missing, extra, calls, _ = measure(logs, group, pattern, expected)
        except ClientError as error:
            if reason(error) != "InvalidParameterException":
                raise
            print(f"  {name}: rejected by AWS")
            equivalent = False
            continue
        print(f"  {name}: missing={missing} extra={extra} calls={calls}")
        if missing or extra:
            equivalent = False
    if not equivalent:
        print("  DIFFERENT: skipping timing")
        return False

    timings = {name: [] for name in patterns}
    totals = dict.fromkeys(patterns, 0)
    for i in range(rounds):
        order = list(patterns) if i % 2 == 0 else list(reversed(patterns))
        for name in order:
            missing, extra, calls, elapsed = measure(
                logs, group, patterns[name], expected
            )
            if missing or extra:
                print(f"  INCONCLUSIVE: {name} changed during timing")
                return False
            totals[name] += calls
            timings[name].append(elapsed)
    for name, samples in timings.items():
        print(
            f"  {name}: median={median(samples):.1f} ms, calls={totals[name]} over {rounds} searches"
        )
    return True


def run(logs, group, rounds):
    baseline, pages = fetch(logs, group, logStreamNames=[COLD, TRAIN])
    print(f"Baseline: {len(baseline)} events, {pages} calls")
    if {event["logStreamName"] for event in baseline.values()} != {COLD, TRAIN}:
        raise RuntimeError(
            "Missing sample streams. Check the group, time range and retention."
        )
    matched = 0
    for text in CASES:
        expected = {key for key, event in baseline.items() if text in event["message"]}
        matched += compare(logs, group, text, expected, rounds)
    print(f"Both modes matched the baseline in {matched}/{len(CASES)} cases.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_group")
    parser.add_argument("--profile")
    parser.add_argument("--region")
    parser.add_argument("--rounds", type=int, default=4, choices=(2, 4, 6, 8, 10))
    args = parser.parse_args()
    try:
        session = boto3.Session(profile_name=args.profile, region_name=args.region)
        # Disable retries so call counts and timings do not hide throttling.
        config = Config(
            connect_timeout=5, read_timeout=10, retries={"total_max_attempts": 1}
        )
        with closing(session.client("logs", config=config)) as logs:
            run(logs, args.log_group, args.rounds)
    except (ClientError, BotoCoreError, RuntimeError) as error:
        parser.exit(1, f"STOP: {reason(error)}\n")


if __name__ == "__main__":
    main()
