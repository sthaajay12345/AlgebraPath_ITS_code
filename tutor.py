"""
Tutoring engine: pedagogical decisions.

  * choose_next()  – adaptive learning pathway over the ontology's prerequisite
                     graph + difficulty matched to the BKT mastery estimate,
                     with periodic interleaved review of mastered topics.
  * assess()       – checks an answer and, if wrong, diagnoses the likely
                     misconception by matching it to the ontology's distractors.
  * explain_choice() – plain-English explanation of WHY a question was picked
                     (explainable-AI feature / open learner model).
"""
import re
from fractions import Fraction

from .learner_model import MASTERY, UNLOCK, LearnerModel
from .ontology_service import OntologyService

REVIEW_EVERY = 6   # every 6th question revisits a mastered topic (interleaving)


def parse_answer(text: str) -> Fraction | None:
    """Accepts '4', 'x = 4', '-3', '−3', '7/2', '3.5', ' x=-1/2 '."""
    if text is None:
        return None
    s = text.strip().lower().replace("−", "-").replace(" ", "")
    s = re.sub(r"^x=", "", s)
    if not re.fullmatch(r"-?\d+(\.\d+)?(/-?\d+)?", s):
        return None
    try:
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        return None


def target_difficulty(p: float) -> int:
    if p < 0.40:
        return 1
    if p < 0.75:
        return 2
    return 3


class Tutor:
    def __init__(self, onto: OntologyService):
        self.onto = onto

    # ------------------------------------------------------------- pathway
    def unlocked(self, lm: LearnerModel, topic_id: str) -> bool:
        return all(lm.p_topic(p) >= UNLOCK for p in self.onto.topic(topic_id)["prerequisites"])

    def pathway(self, lm: LearnerModel) -> list[dict]:
        out = []
        for t in self.onto.topics:
            p = lm.p_topic(t["id"])
            status = "mastered" if p >= MASTERY else ("available" if self.unlocked(lm, t["id"]) else "locked")
            out.append(dict(**t, p=round(p, 2), status=status))
        return out

    def current_topic(self, lm: LearnerModel) -> str | None:
        for t in self.onto.topics:
            if not lm.is_mastered(t["id"]) and self.unlocked(lm, t["id"]):
                return t["id"]
        return None

    def choose_next(self, lm: LearnerModel) -> tuple[dict | None, dict]:
        """Returns (question, reason) where reason feeds the explanation."""
        n = len(lm.history)
        mastered = [t["id"] for t in self.onto.topics if lm.is_mastered(t["id"])]
        topic = self.current_topic(lm)
        review = False
        if mastered and n > 0 and n % REVIEW_EVERY == 0:
            # spaced/interleaved review of the mastered topic practised least recently
            last_seen = {t: max((i for i, h in enumerate(lm.history) if h["topic"] == t), default=-1) for t in mastered}
            topic, review = min(last_seen, key=last_seen.get), True
        if topic is None:
            return None, dict(kind="complete")

        p = lm.p_topic(topic)
        target = 3 if review else target_difficulty(p)
        answered_right = {h["q"] for h in lm.history if h["correct"]}
        last_q = lm.history[-1]["q"] if lm.history else None
        pool = [q for q in self.onto.questions_for(topic) if q["id"] not in answered_right and q["id"] != last_q]
        if not pool:   # bank exhausted – allow repeats, least recently seen first
            seen_order = {h["q"]: i for i, h in enumerate(lm.history)}
            pool = sorted((q for q in self.onto.questions_for(topic) if q["id"] != last_q),
                          key=lambda q: seen_order.get(q["id"], -1))[:3]
        q = min(pool, key=lambda q: (abs(q["difficulty"] - target), q["id"]))
        return q, dict(kind="review" if review else "learn", topic=topic, p=p, target=target)

    def explain_choice(self, lm: LearnerModel, q: dict, reason: dict) -> str:
        if reason.get("kind") == "complete":
            return "You have mastered every topic in this unit."
        t = self.onto.topic(reason["topic"])
        level = {1: "an easier", 2: "a medium", 3: "a harder"}[q["difficulty"]]
        pct = round(reason["p"] * 100)
        if reason["kind"] == "review":
            return (f"Review question: you mastered '{t['label']}' earlier. Mixing in an old topic "
                    f"now and then helps you remember it for longer.")
        pre = t["prerequisites"]
        pre_txt = ""
        if pre:
            pre_lab = ", ".join(f"'{self.onto.topic(p)['label']}' ({round(lm.p_topic(p) * 100)}%)" for p in pre)
            pre_txt = f" It unlocked because you are secure on {pre_lab}."
        return (f"You are working on '{t['label']}'. I estimate your mastery at {pct}%, so I picked "
                f"{level} question.{pre_txt} Mastery is reached at {round(MASTERY * 100)}%.")

    # ------------------------------------------------------------ assessment
    def assess(self, q: dict, answer_text: str) -> dict:
        val = parse_answer(answer_text)
        if val is None:
            return dict(valid=False, correct=False, message="I couldn't read that as a number. Try something like 4, -3 or 7/2.")
        if val == q["answer"]:
            return dict(valid=True, correct=True, misconceptions=[], message="Correct – nicely done.")
        mids = q["distractors"].get(val, [])
        if mids:
            m = self.onto.misconceptions[mids[0]]
            return dict(valid=True, correct=False, misconceptions=mids,
                        message=f"Not quite. {m['feedback']}", diagnosis=m["label"])
        return dict(valid=True, correct=False, misconceptions=[],
                    message="Not quite. Check each step, and try substituting your answer back into the equation.")

    def needs_worked_example(self, lm: LearnerModel, result: dict) -> bool:
        """Remediation rule: the same misconception twice -> show a worked example."""
        return any(lm.misconception_counts.get(m, 0) >= 2 for m in result.get("misconceptions", []))
