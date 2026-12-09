from __future__ import annotations

from abc import ABC, abstractmethod

from ..schema import AgentOutput, Case, Score


class Scorer(ABC):
    """A scorer looks at one (case, output) pair and returns a Score.

    Subclasses set `name` (used as the column in reports) and implement `score`.
    If the agent errored, the base class fails the case without calling the
    subclass, so scorers never have to handle missing output.
    """

    name: str = "scorer"

    def __call__(self, case: Case, output: AgentOutput) -> Score:
        if output.error:
            return Score(self.name, 0.0, False, f"agent error: {output.error}")
        return self.score(case, output)

    @abstractmethod
    def score(self, case: Case, output: AgentOutput) -> Score: ...
