"""Evaluate observable behavior, without executing any recorded actions."""

import math
from collections import Counter
from decimal import Decimal
from itertools import groupby


def _text(value: object, key: str) -> str:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"{key} must be a non-empty printable string")
    return value


def _steps(value: object, key: str) -> list[str]:
    if not isinstance(value, list):
        raise TypeError(f"{key} must be an array")
    return [_text(step, key) for step in value]


def _integer(value: object, key: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{key} must be a non-negative integer")
    return value


def _normalize(trace: dict) -> tuple[list[str], int, int | None]:
    if "events" not in trace:
        return (
            _steps(trace.get("steps"), "steps"),
            _integer(trace.get("duration_ms"), "duration_ms"),
            _integer(trace["cost_usd_micros"], "cost_usd_micros")
            if "cost_usd_micros" in trace
            else None,
        )
    if "steps" in trace:
        raise ValueError("supply either steps or AgentForge events, not both")
    events, elapsed = trace["events"], trace.get("elapsed")
    if not isinstance(events, list) or not all(
        isinstance(item, dict) for item in events
    ):
        raise ValueError("events must be an array of objects")
    if (
        type(elapsed) not in (int, float)
        or not 0 <= elapsed <= 10**12
        or not math.isfinite(elapsed)
    ):
        raise ValueError("elapsed must be a finite non-negative number of seconds")
    roles = [_text(event.get("role"), "role") for event in events]
    # Adjacent log messages from one role represent a single visit to that role.
    visits = [name for name, _ in groupby(roles)]
    return visits, math.ceil(Decimal(str(elapsed)) * 1000), None


def evaluate(trace: dict, policy: dict) -> dict:
    """Return one report. Reject incomplete inputs instead of passing silently."""
    if not isinstance(trace, dict) or not isinstance(policy, dict):
        raise TypeError("trace and policy must be JSON objects")
    allowed = {
        "required_order",
        "forbidden",
        "max_steps",
        "max_duration_ms",
        "max_cost_usd_micros",
    }
    unknown = policy.keys() - allowed
    if unknown:
        raise ValueError(f"unknown policy fields: {', '.join(sorted(unknown))}")
    required = _steps(policy.get("required_order"), "required_order")
    if not required:
        raise ValueError("required_order cannot be empty")
    forbidden = set(_steps(policy.get("forbidden", []), "forbidden"))
    if forbidden.intersection(required):
        raise ValueError("a required step cannot also be forbidden")
    name = _text(trace.get("id"), "id")
    status = _text(trace.get("status"), "status")
    steps, duration, cost = _normalize(trace)
    failures = []
    if status != "completed":
        failures.append(f"status: {status}")
    missing = Counter(required) - Counter(steps)
    if missing:
        failures.append("missing: " + ", ".join(missing.elements()))
    else:
        remaining = iter(steps)
        if not all(item in remaining for item in required):
            failures.append("wrong order: expected " + " -> ".join(required))
    blocked = sorted(forbidden.intersection(steps))
    if blocked:
        failures.append("forbidden: " + ", ".join(blocked))

    metrics = {"steps": len(steps), "duration_ms": duration, "cost_usd_micros": cost}
    for key, actual in metrics.items():
        limit = "max_" + key
        if limit not in policy:
            continue
        maximum = _integer(policy[limit], limit)
        if actual is None:
            failures.append(f"{key}: not reported")
        elif actual > maximum:
            failures.append(f"{key}: {actual} > {maximum}")
    return {
        "id": name,
        "passed": not failures,
        "metrics": metrics,
        "failures": failures,
    }
