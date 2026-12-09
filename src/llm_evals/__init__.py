"""llm_evals: test LLM agents with code checks, calibrated LLM judges and honest statistics."""

from .calibration import agreement, corrected_pass_rate
from .dataset import load_cases
from .runner import RunResult, run_eval
from .schema import AgentOutput, Case, CaseResult, Score, ToolCall
from .stats import bootstrap_ci, compare_paired
from .targets import http_target, python_target, wrap_function

__version__ = "0.1.0"
