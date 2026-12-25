"""DORA-style release metrics, bucketed into Vietnam-time weeks (Monday 00:00, UTC+7)."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import median

WEEK = 7 * 86400
VIETNAM = 7 * 3600
# 1970-01-01 was a Thursday; Monday 1970-01-05 00:00 Vietnam time is the epoch for week starts.
MONDAY = 4 * 86400 - VIETNAM
SUCCESS = "SUCCEEDED"
FAILURE = {"FAILED", "UNKNOWN"}


@dataclass(frozen=True)
class Finished:
    device_id: str
    status: str
    at: int


@dataclass(frozen=True)
class Event:
    request_id: str
    status: str
    at: int


def week_start(at: int) -> int:
    return at - (at - MONDAY) % WEEK


def _median(values: list[int]) -> float | None:
    return float(median(values)) if values else None


def compute(deployments: Iterable[Finished], events: Iterable[Event], now: int, weeks: int) -> dict:
    first = week_start(now) - (weeks - 1) * WEEK
    starts = [first + index * WEEK for index in range(weeks)]
    succeeded: dict[int, int] = defaultdict(int)
    failed: dict[int, int] = defaultdict(int)
    waits: dict[int, list[int]] = defaultdict(list)
    recoveries: dict[int, list[int]] = defaultdict(list)
    unrecovered = 0

    by_device: dict[str, list[Finished]] = defaultdict(list)
    for row in sorted(deployments, key=lambda item: item.at):
        by_device[row.device_id].append(row)
        if row.at < first:
            continue
        if row.status == SUCCESS:
            succeeded[week_start(row.at)] += 1
        elif row.status in FAILURE:
            failed[week_start(row.at)] += 1

    # Time to restore: a failure on a device is restored by the next success on that device.
    for rows in by_device.values():
        for index, row in enumerate(rows):
            if row.status not in FAILURE or row.at < first:
                continue
            fix = next((later for later in rows[index + 1:] if later.status == SUCCESS), None)
            if fix is None:
                unrecovered += 1
            else:
                recoveries[week_start(row.at)].append(fix.at - row.at)

    # Approval wait: from entering PENDING_APPROVAL to APPROVED, per approval round.
    pending: dict[str, int] = {}
    for event in sorted(events, key=lambda item: item.at):
        if event.status == "PENDING_APPROVAL":
            pending[event.request_id] = event.at
        elif event.status == "APPROVED" and event.request_id in pending:
            started = pending.pop(event.request_id)
            if event.at >= first:
                waits[week_start(event.at)].append(event.at - started)
        elif event.status in ("REJECTED", "WITHDRAWN", "DRAFT"):
            pending.pop(event.request_id, None)

    rows = []
    for start in starts:
        done = succeeded[start] + failed[start]
        rows.append({
            "start": start,
            "deployments": succeeded[start],
            "failed": failed[start],
            "failure_rate": failed[start] / done if done else None,
            "approvals": len(waits[start]),
            "approval_wait_median": _median(waits[start]),
            "recoveries": len(recoveries[start]),
            "recovery_median": _median(recoveries[start]),
        })
    total_ok = sum(succeeded[start] for start in starts)
    total_failed = sum(failed[start] for start in starts)
    all_waits = [value for start in starts for value in waits[start]]
    all_recoveries = [value for start in starts for value in recoveries[start]]
    finished = total_ok + total_failed
    return {
        "weeks": rows,
        "summary": {
            "deployments": total_ok,
            "per_week": total_ok / weeks,
            "failed": total_failed,
            "failure_rate": total_failed / finished if finished else None,
            "approvals": len(all_waits),
            "approval_wait_median": _median(all_waits),
            "recoveries": len(all_recoveries),
            "recovery_median": _median(all_recoveries),
            "unrecovered": unrecovered,
        },
    }
