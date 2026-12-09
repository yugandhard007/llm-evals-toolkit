"""Adapters that turn "an agent" into something the runner can call.

A target is any callable `Case -> AgentOutput`. Two adapters cover most agents:

* `python_target("package.module:function")` for an agent you can import. The
  function takes the input string and returns either a string or a dict with
  `text` and optionally `tool_calls` and `cost_usd`.
* `http_target(url)` for an agent running as a service. It POSTs
  `{"input": ..., "case_id": ...}` and expects the same dict shape back.

Both time the call and turn exceptions into `AgentOutput.error` so one broken
case never stops a run.
"""

from __future__ import annotations

import importlib
import json
import time
import urllib.request
from typing import Any, Callable

from .schema import AgentOutput, Case, ToolCall

Target = Callable[[Case], AgentOutput]


def _to_output(raw: Any, latency: float) -> AgentOutput:
    if isinstance(raw, str):
        return AgentOutput(text=raw, latency_s=latency)
    if isinstance(raw, dict):
        return AgentOutput(
            text=raw.get("text", ""),
            tool_calls=[
                t if isinstance(t, ToolCall) else ToolCall(t["name"], t.get("arguments", {}))
                for t in raw.get("tool_calls", [])
            ],
            latency_s=latency,
            cost_usd=raw.get("cost_usd"),
        )
    raise TypeError(f"Agent returned {type(raw).__name__}; expected str or dict")


def wrap_function(fn: Callable[[str], Any]) -> Target:
    def target(case: Case) -> AgentOutput:
        start = time.perf_counter()
        try:
            raw = fn(case.input)
        except Exception as exc:  # the agent's failure is a result, not a crash
            return AgentOutput(text="", latency_s=time.perf_counter() - start, error=repr(exc))
        return _to_output(raw, time.perf_counter() - start)

    return target


def python_target(spec: str) -> Target:
    module_name, _, attr = spec.partition(":")
    if not attr:
        raise ValueError("python target must look like 'package.module:function'")
    fn = getattr(importlib.import_module(module_name), attr)
    return wrap_function(fn)


def http_target(url: str, timeout_s: float = 120.0, headers: dict[str, str] | None = None) -> Target:
    def target(case: Case) -> AgentOutput:
        body = json.dumps({"input": case.input, "case_id": case.id}).encode()
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json", **(headers or {})}
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = json.loads(resp.read())
        except Exception as exc:
            return AgentOutput(text="", latency_s=time.perf_counter() - start, error=repr(exc))
        return _to_output(raw, time.perf_counter() - start)

    return target
