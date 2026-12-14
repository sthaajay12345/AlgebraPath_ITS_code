"""
Learner model: Bayesian Knowledge Tracing (BKT).

Each topic is treated as a knowledge component with a probability that the
learner has mastered it. After every answer the probability is updated with
Bayes' rule and then a learning transition is applied:

  P(L | correct) = P(L)(1 - S) / [P(L)(1 - S) + (1 - P(L)) G]
  P(L | wrong)   = P(L) S      / [P(L) S + (1 - P(L))(1 - G)]
  P(L_next)      = P(L | obs) + (1 - P(L | obs)) T

where S = slip, G = guess, T = transit (learning) probability.
Skill-level estimates use the same update so the dashboard can show which
*procedures* are weak, not just which topics.

The parameter values below are sensible defaults taken from the typical
ranges reported in the knowledge-tracing literature; in a real deployment
they would be fitted to log data (see report, limitations).
"""
from dataclasses import dataclass, field

MASTERY = 0.95      # topic counted as mastered
UNLOCK = 0.85       # prerequisites must reach this before a topic unlocks


@dataclass
class BKTParams:
    p_init: float = 0.20
    p_transit: float = 0.15
    p_guess: float = 0.20
    p_slip: float = 0.10


def bkt_update(p: float, correct: bool, prm: BKTParams) -> float:
    if correct:
        num = p * (1 - prm.p_slip)
        den = num + (1 - p) * prm.p_guess
    else:
        num = p * prm.p_slip
        den = num + (1 - p) * (1 - prm.p_guess)
    posterior = num / den if den else p
    return posterior + (1 - posterior) * prm.p_transit


@dataclass
class LearnerModel:
    name: str
    topic_p: dict = field(default_factory=dict)
    skill_p: dict = field(default_factory=dict)
    history: list = field(default_factory=list)           # list of attempt dicts
    misconception_counts: dict = field(default_factory=dict)
    hints_used: int = 0
    params: BKTParams = field(default_factory=BKTParams)

    def p_topic(self, t):
        return self.topic_p.get(t, self.params.p_init)

    def p_skill(self, s):
        return self.skill_p.get(s, self.params.p_init)

    def record(self, question: dict, correct: bool, answer_text: str, misconceptions: list[str], hints: int = 0):
        t = question["topic"]
        before = self.p_topic(t)
        # A response after several hints is weaker evidence of mastery: treat as incorrect for BKT
        evidence = correct and hints < 2
        self.topic_p[t] = bkt_update(before, evidence, self.params)
        for s in question["skills"]:
            self.skill_p[s] = bkt_update(self.p_skill(s), evidence, self.params)
        for m in misconceptions:
            self.misconception_counts[m] = self.misconception_counts.get(m, 0) + 1
        self.history.append(dict(q=question["id"], topic=t, correct=correct, answer=answer_text,
                                 misconceptions=misconceptions, hints=hints,
                                 p_before=round(before, 3), p_after=round(self.topic_p[t], 3)))

    def is_mastered(self, t):
        return self.p_topic(t) >= MASTERY

    # ---------------------------------------------------------- persistence
    def to_dict(self):
        return dict(name=self.name, topic_p=self.topic_p, skill_p=self.skill_p, history=self.history,
                    misconception_counts=self.misconception_counts, hints_used=self.hints_used)

    @classmethod
    def from_dict(cls, d):
        return cls(name=d["name"], topic_p=d.get("topic_p", {}), skill_p=d.get("skill_p", {}),
                   history=d.get("history", []), misconception_counts=d.get("misconception_counts", {}),
                   hints_used=d.get("hints_used", 0))
