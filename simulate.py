"""
Simulated-learner evaluation of AlgebraPath's sequencing policy.

IMPORTANT: these are *simulated* students, not real pupils. The simulation
lets us check that the adaptive logic behaves sensibly before any study with
real learners (which would need ethical approval and school consent).

Each simulated student has a hidden true knowledge state per topic:
  * starts knowing a topic with prob 0.15 for entry topics, 0.05 otherwise
  * on each practice opportunity learns it with prob 0.25 if all the topic's
    prerequisites are truly known, otherwise only 0.04 (prerequisite effect)
  * answers correctly with prob 0.9 if known (slip 0.1), else 0.15 (guess)
  * when wrong, 65% of the time gives the answer predicted by one of the
    question's misconception distractors.

Three policies get the same 40-question budget:
  ADAPTIVE  – the real AlgebraPath Tutor (BKT + prerequisite graph + difficulty)
  FIXED     – the 30 bank questions in order (6 per topic), then repeated
  RANDOM    – any question from the bank, uniformly at random
"""
import json
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from algebrapath.learner_model import LearnerModel           # noqa: E402
from algebrapath.ontology_service import OntologyService     # noqa: E402
from algebrapath.question_bank import fmt_num                # noqa: E402
from algebrapath.tutor import Tutor                          # noqa: E402

BUDGET, N_STUDENTS, SEED = 40, 500, 7032


class SimStudent:
    def __init__(self, onto, rng):
        self.onto, self.rng = onto, rng
        self.known = {t["id"]: rng.random() < (0.15 if not t["prerequisites"] else 0.05) for t in onto.topics}

    def answer(self, q):
        t = q["topic"]
        prereq_ok = all(self.known[p] for p in self.onto.topic(t)["prerequisites"])
        correct = self.rng.random() < (0.9 if self.known[t] else 0.15)
        if not self.known[t] and self.rng.random() < (0.25 if prereq_ok else 0.04):
            self.known[t] = True                                  # learning happens through practice
        if correct:
            return fmt_num(q["answer"])
        if q["distractors"] and self.rng.random() < 0.65:
            return fmt_num(self.rng.choice(list(q["distractors"])))
        return str(self.rng.randint(-20, 20))


def run(policy, onto, tutor, rng):
    s, lm = SimStudent(onto, rng), LearnerModel("sim")
    bank = sorted(onto.questions.values(), key=lambda q: q["id"])
    wasted, first_all = 0, None
    for i in range(BUDGET):
        if policy == "ADAPTIVE":
            q, _ = tutor.choose_next(lm)
            if q is None:
                break
        elif policy == "FIXED":
            q = bank[i % len(bank)]
        else:
            q = rng.choice(bank)
        if s.known[q["topic"]] and q["difficulty"] < 3:
            wasted += 1                                           # easy/medium practice on a topic already known
        ans = s.answer(q)
        r = tutor.assess(q, ans)
        lm.record(q, r["correct"], ans, r["misconceptions"])
        if first_all is None and all(s.known.values()):
            first_all = i + 1
    n_known = sum(s.known.values())
    # did the model's mastery judgements agree with the hidden truth?
    agree = sum((lm.p_topic(t) >= 0.95) == s.known[t] for t in s.known)
    return dict(topics_learned=n_known, all_learned=first_all is not None,
                q_to_all=first_all, wasted=wasted, attempts=len(lm.history), model_agreement=agree / len(s.known))


def main():
    onto = OntologyService()
    tutor = Tutor(onto)
    results = {}
    for policy in ("ADAPTIVE", "FIXED", "RANDOM"):
        rng = random.Random(SEED)                                 # same student population for each policy
        runs = [run(policy, onto, tutor, rng) for _ in range(N_STUDENTS)]
        q_all = [r["q_to_all"] for r in runs if r["q_to_all"]]
        results[policy] = dict(
            mean_topics_learned=round(statistics.mean(r["topics_learned"] for r in runs), 2),
            pct_all_topics_learned=round(100 * sum(r["all_learned"] for r in runs) / N_STUDENTS, 1),
            median_questions_to_learn_all=statistics.median(q_all) if q_all else None,
            mean_wasted_questions=round(statistics.mean(r["wasted"] for r in runs), 1),
            mean_model_agreement_pct=round(100 * statistics.mean(r["model_agreement"] for r in runs), 1),
        )

    # performance: ontology load + selection latency
    t0 = time.perf_counter(); OntologyService(); load_ms = (time.perf_counter() - t0) * 1000
    lm = LearnerModel("timing"); t0 = time.perf_counter()
    for _ in range(1000):
        tutor.choose_next(lm)
    sel_ms = (time.perf_counter() - t0)
    results["performance"] = dict(ontology_load_ms=round(load_ms, 1), mean_selection_ms=round(sel_ms, 3))

    out = Path(__file__).parent / "simulation_results.json"
    out.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
