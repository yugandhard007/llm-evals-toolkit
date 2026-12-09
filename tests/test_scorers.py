from llm_evals.llm.fake import KeywordJudgeLLM
from llm_evals.schema import AgentOutput, Case, ToolCall
from llm_evals.scorers import (
    Contains,
    Criterion,
    ExactMatch,
    JsonFields,
    LatencyBudget,
    RegexMatch,
    RubricJudge,
    ToolUse,
    pairwise_judge,
)


def out(text="", tools=(), latency=0.0, error=None):
    return AgentOutput(text=text, tool_calls=list(tools), latency_s=latency, error=error)


def test_exact_match_normalises_case_and_punctuation():
    case = Case("1", "q", expected="Paris.")
    assert ExactMatch()(case, out("  paris ")).passed
    assert not ExactMatch()(case, out("Lyon")).passed


def test_contains_scores_fraction_of_rules():
    case = Case("1", "q", metadata={"must_include": ["30 days", "refund"], "must_not_include": ["sorry"]})
    s = Contains()(case, out("You get a refund. Sorry!"))
    assert not s.passed
    assert abs(s.value - 1 / 3) < 1e-9
    assert "30 days" in s.reason and "sorry" in s.reason


def test_agent_error_fails_every_scorer_except_latency():
    case = Case("1", "q", metadata={"must_include": ["x"]})
    broken = out(error="TimeoutError()", latency=3.0)
    assert not Contains()(case, broken).passed
    assert LatencyBudget(5)(case, broken).passed


def test_regex_and_json():
    case = Case("1", "q", metadata={"regex": r"A\d{4}", "json_keys": ["a", "b"]})
    assert RegexMatch()(case, out("order A1234")).passed
    s = JsonFields()(case, out('{"a": 1}'))
    assert not s.passed and s.value == 0.5
    assert not JsonFields()(case, out("not json")).passed


def test_tool_use_checks_arguments_and_forbidden_tools():
    case = Case(
        "1",
        "q",
        metadata={
            "expected_tools": [{"name": "lookup", "arguments": {"id": "A1"}}],
            "forbidden_tools": ["refund"],
        },
    )
    good = out(tools=[ToolCall("lookup", {"id": "A1", "extra": True})])
    wrong_arg = out(tools=[ToolCall("lookup", {"id": "A2"})])
    forbidden = out(tools=[ToolCall("lookup", {"id": "A1"}), ToolCall("refund", {})])
    assert ToolUse()(case, good).passed
    assert not ToolUse()(case, wrong_arg).passed
    s = ToolUse()(case, forbidden)
    assert not s.passed and s.value == 0.5


class ScriptedLLM:
    model = "scripted"

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def complete_json(self, system, prompt, schema):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def test_rubric_judge_counts_skipped_criteria_as_fail():
    llm = ScriptedLLM([{"criteria": [{"id": "correct", "critique": "ok", "pass": True}]}])
    judge = RubricJudge(llm, [Criterion("correct", "is correct"), Criterion("polite", "is polite")])
    s = judge(Case("1", "q", expected="ref"), out("answer"))
    assert not s.passed and s.value == 0.5
    assert "polite: not graded" in s.reason
    assert "<reference>\nref\n</reference>" in llm.prompts[0]


def test_rubric_judge_adds_per_case_criteria():
    llm = ScriptedLLM([{"criteria": [{"id": "g", "critique": "", "pass": True}, {"id": "case_1", "critique": "", "pass": True}]}])
    judge = RubricJudge(llm, [Criterion("g", "global")])
    assert judge(Case("1", "q", metadata={"criteria": ["case specific"]}), out("a")).passed
    assert "[case_1] case specific" in llm.prompts[0]


def test_pairwise_judge_inconsistent_order_is_a_tie():
    always_first = ScriptedLLM([{"reasoning": "", "winner": "A"}, {"reasoning": "", "winner": "A"}])
    assert pairwise_judge(always_first, Case("1", "q"), "x", "y") == "tie"
    consistent = ScriptedLLM([{"reasoning": "", "winner": "B"}, {"reasoning": "", "winner": "A"}])
    assert pairwise_judge(consistent, Case("1", "q"), "x", "y") == "b"


def test_fake_judge_runs_through_rubric_prompt():
    judge = RubricJudge(KeywordJudgeLLM(), [Criterion("correct", "matches reference")])
    case = Case("1", "q", expected="refund in five business days")
    assert judge(case, out("Your refund arrives in five business days")).passed
    assert not judge(case, out("I cannot help")).passed


def test_position_bias_detects_first_slot_preference():
    from llm_evals.scorers import position_bias

    always_a = ScriptedLLM([{"reasoning": "", "winner": "A"}] * 4)
    r = position_bias(always_a, [(Case("1", "q"), "x", "y"), (Case("2", "q"), "u", "v")])
    assert r["flip_rate"] == 1.0 and r["first_position_wins"] == 1.0
