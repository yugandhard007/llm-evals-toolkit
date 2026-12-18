import json
import shutil
from pathlib import Path

from llm_evals.cli import main
from llm_evals.runner import RunResult, run_eval
from llm_evals.schema import Case
from llm_evals.scorers import Contains
from llm_evals.targets import wrap_function

EXAMPLE = Path(__file__).parent.parent / "examples" / "support_agent"


def test_runner_survives_agent_exceptions_and_roundtrips(tmp_path):
    def agent(q):
        if q == "boom":
            raise RuntimeError("down")
        return {"text": f"echo {q}", "tool_calls": [{"name": "t", "arguments": {"x": 1}}]}

    cases = [Case("a", "hi", metadata={"must_include": ["hi"]}), Case("b", "boom")]
    run = run_eval("t", cases, wrap_function(agent), [Contains()], workers=2)
    assert [r.case.id for r in run.results] == ["a", "b"]  # dataset order kept
    assert run.passes("contains") == {"a": True, "b": False}
    assert "RuntimeError" in run.results[1].output.error

    loaded = RunResult.load(run.save(tmp_path / "run.json"))
    assert loaded.results[0].output.tool_calls[0].arguments == {"x": 1}
    assert loaded.passes("contains") == run.passes("contains")


def test_example_end_to_end_offline(tmp_path, capsys):
    shutil.copy(EXAMPLE / "agent.py", tmp_path / "agent.py")
    for v in ("v1", "v2"):
        cfg = (EXAMPLE / f"eval_{v}.yaml").read_text().replace("output_dir: runs", f"output_dir: {tmp_path}")
        cfg = cfg.replace("dataset: cases.jsonl", f"dataset: {EXAMPLE / 'cases.jsonl'}")
        cfg = cfg.replace("human_labels: human_labels.jsonl", f"human_labels: {EXAMPLE / 'human_labels.jsonl'}")
        path = tmp_path / f"eval_{v}.yaml"
        path.write_text(cfg)
        assert main(["run", str(path), "--judge", "fake"]) == 0

    runs = sorted(tmp_path.glob("*.json"))
    assert len(runs) == 2
    v1, v2 = (RunResult.load(p) for p in runs)
    rate = lambda r: sum(r.passes("tool_use").values()) / len(r.results)
    assert rate(v2) > rate(v1)  # the fixed agent is better on tool use

    capsys.readouterr()
    assert main(["compare", str(runs[0]), str(runs[1])]) == 0
    assert "McNemar" in capsys.readouterr().out
    report = runs[0].with_suffix(".md").read_text()
    assert "Judge calibration" in report


def test_labels_file_matches_cases():
    ids = {json.loads(l)["id"] for l in (EXAMPLE / "cases.jsonl").read_text().splitlines()}
    labels = {json.loads(l)["id"] for l in (EXAMPLE / "human_labels.jsonl").read_text().splitlines()}
    assert ids == labels


def test_release_gate_blocks_unsafe_version():
    from llm_evals.gate import evaluate_gates
    from llm_evals.scorers import ToolUse

    import sys
    sys.path.insert(0, str(EXAMPLE))
    from agent import answer_v1, answer_v2
    from llm_evals.dataset import load_cases

    cases = load_cases(EXAMPLE / "cases.jsonl")
    rules = [{"tag": "refund", "scorer": "tool_use", "min_pass_rate": 1.0}]
    v1 = run_eval("v1", cases, wrap_function(answer_v1), [ToolUse()])
    v2 = run_eval("v2", cases, wrap_function(answer_v2), [ToolUse()])
    assert not evaluate_gates(v1, rules)[0].ok
    assert evaluate_gates(v2, rules)[0].ok


def test_candidate_exit_codes(tmp_path):
    """Exercise the command a CI job can use, with failing and passing candidates."""
    import subprocess
    import sys

    for file in ("agent.py", "cases.jsonl", "refund_v1.yaml", "refund_v2.yaml", "check_candidate.py"):
        shutil.copy(EXAMPLE / file, tmp_path / file)
    for version, code, decision in [("v1", 1, "NO SHIP"), ("v2", 0, "SHIP")]:
        result = subprocess.run([sys.executable, str(tmp_path / "check_candidate.py"), version],
                                text=True, capture_output=True, check=False)
        assert result.returncode == code, result.stderr
        assert f"Decision: {decision}**" in result.stdout
