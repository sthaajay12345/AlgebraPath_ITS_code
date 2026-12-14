"""
Question bank and "bug library" for AlgebraPath.

Knowledge acquisition note: the misconceptions below were taken from the
research literature on errors in solving linear equations (see report, 4a).
Each misconception is written as a *buggy rule*: a small function that
produces the answer a learner holding that misconception would give.
These predicted wrong answers are stored in the ontology as Distractor
individuals, so the tutor can recognise a misconception from an answer.
"""
from fractions import Fraction as F

TOPIC_ORDER = ["OneStepAddSub", "OneStepMulDiv", "TwoStep", "Brackets", "BothSides"]

# Each question: id, topic, form, params, difficulty (1-3), skills
_RAW = [
    # ---- One-step + / -
    ("Q01", "OneStepAddSub", "addsub", dict(b=7, c=12), 1),
    ("Q02", "OneStepAddSub", "addsub", dict(b=-4, c=9), 1),
    ("Q03", "OneStepAddSub", "addsub", dict(b=15, c=6), 2),
    ("Q04", "OneStepAddSub", "addsub", dict(b=-11, c=-3), 2),
    ("Q05", "OneStepAddSub", "addsub", dict(b=F(3, 2), c=5), 3),
    ("Q06", "OneStepAddSub", "addsub", dict(b=-23, c=-40), 3),
    # ---- One-step x / ÷
    ("Q07", "OneStepMulDiv", "mul", dict(a=4, c=28), 1),
    ("Q08", "OneStepMulDiv", "div", dict(a=3, c=6), 1),
    ("Q09", "OneStepMulDiv", "mul", dict(a=6, c=-42), 2),
    ("Q10", "OneStepMulDiv", "div", dict(a=5, c=-4), 2),
    ("Q11", "OneStepMulDiv", "mul", dict(a=4, c=10), 3),
    ("Q12", "OneStepMulDiv", "mul", dict(a=-8, c=36), 3),
    # ---- Two-step
    ("Q13", "TwoStep", "twostep", dict(a=3, b=5, c=20), 1),
    ("Q14", "TwoStep", "twostep", dict(a=2, b=-7, c=9), 1),
    ("Q15", "TwoStep", "twostep", dict(a=5, b=12, c=-3), 2),
    ("Q16", "TwoStep", "twostep", dict(a=4, b=-9, c=-1), 2),
    ("Q17", "TwoStep", "twostep", dict(a=6, b=7, c=10), 3),
    ("Q18", "TwoStep", "twostep", dict(a=-3, b=4, c=19), 3),
    # ---- Brackets
    ("Q19", "Brackets", "brackets", dict(a=2, b=3, c=14), 1),
    ("Q20", "Brackets", "brackets", dict(a=5, b=-1, c=20), 1),
    ("Q21", "Brackets", "brackets", dict(a=3, b=4, c=6), 2),
    ("Q22", "Brackets", "brackets", dict(a=4, b=-6, c=-8), 2),
    ("Q23", "Brackets", "brackets", dict(a=6, b=2, c=9), 3),
    ("Q24", "Brackets", "brackets", dict(a=-2, b=5, c=4), 3),
    # ---- Unknowns on both sides
    ("Q25", "BothSides", "bothsides", dict(a=5, b=2, c=2, d=14), 1),
    ("Q26", "BothSides", "bothsides", dict(a=7, b=-3, c=4, d=9), 1),
    ("Q27", "BothSides", "bothsides", dict(a=6, b=10, c=2, d=-6), 2),
    ("Q28", "BothSides", "bothsides", dict(a=3, b=-8, c=5, d=4), 2),
    ("Q29", "BothSides", "bothsides", dict(a=9, b=4, c=3, d=13), 3),
    ("Q30", "BothSides", "bothsides", dict(a=2, b=-5, c=-4, d=10), 3),
]

SKILLS_BY_FORM = {
    "addsub": ["AddSubtractBothSides", "HandleNegatives"],
    "mul": ["MultiplyDivideBothSides"],
    "div": ["MultiplyDivideBothSides"],
    "twostep": ["AddSubtractBothSides", "MultiplyDivideBothSides"],
    "brackets": ["ExpandBrackets", "AddSubtractBothSides", "MultiplyDivideBothSides"],
    "bothsides": ["CollectLikeTerms", "AddSubtractBothSides", "MultiplyDivideBothSides", "HandleNegatives"],
}


def fmt_num(v) -> str:
    v = F(v)
    return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"


def _lin(a, b, var="x") -> str:
    """Format ax + b with tidy signs and coefficients."""
    a, b = F(a), F(b)
    if a == 1:
        s = var
    elif a == -1:
        s = f"−{var}"
    else:
        s = f"{fmt_num(a).replace('-', '−')}{var}"
    if b > 0:
        s += f" + {fmt_num(b)}"
    elif b < 0:
        s += f" − {fmt_num(-b)}"
    return s


def render(form: str, p: dict) -> str:
    n = lambda v: fmt_num(v).replace("-", "−")
    if form == "addsub":
        return f"{_lin(1, p['b'])} = {n(p['c'])}"
    if form == "mul":
        return f"{_lin(p['a'], 0)} = {n(p['c'])}"
    if form == "div":
        return f"x ÷ {n(p['a'])} = {n(p['c'])}"
    if form == "twostep":
        return f"{_lin(p['a'], p['b'])} = {n(p['c'])}"
    if form == "brackets":
        inner = _lin(1, p["b"])
        return f"{n(p['a'])}({inner}) = {n(p['c'])}"
    if form == "bothsides":
        return f"{_lin(p['a'], p['b'])} = {_lin(p['c'], p['d'])}"
    raise ValueError(form)


def solve(form: str, p: dict) -> F:
    a, b, c, d = (F(p.get(k, 0)) for k in "abcd")
    if form == "addsub":
        return c - b
    if form == "mul":
        return c / a
    if form == "div":
        return c * a
    if form == "twostep":
        return (c - b) / a
    if form == "brackets":
        return c / a - b
    if form == "bothsides":
        return (d - b) / (a - c)
    raise ValueError(form)


def _safe_div(x, y):
    return None if y == 0 else F(x) / F(y)


def buggy_answers(form: str, p: dict) -> dict:
    """Bug library: misconception id -> answer a learner holding it would give."""
    a, b, c, d = (F(p.get(k, 0)) for k in "abcd")
    out = {}
    if form == "addsub":
        out["SignChangeOmitted"] = c + b
        out["EqualsAsAnswerSign"] = c
    elif form == "mul":
        out["SubtractedCoefficient"] = c - a
        out["DivisionInverted"] = _safe_div(a, c)
    elif form == "div":
        out["MultipliedInsteadOfDivided"] = c / a
    elif form == "twostep":
        out["SignChangeOmitted"] = (c + b) / a
        out["SubtractedCoefficient"] = (c - b) - a
        out["DivisionInverted"] = _safe_div(a, c - b)
    elif form == "brackets":
        out["PartialExpansion"] = (c - b) / a
        out["SignChangeOmitted"] = (c + a * b) / a
    elif form == "bothsides":
        out["CollectedWithWrongSign"] = _safe_div(d - b, a + c)
        out["SignChangeOmitted"] = _safe_div(d + b, a - c)
        out["DivisionInverted"] = _safe_div(a - c, d - b)
    return out


def compute_distractors(q: dict) -> dict:
    """Unique, non-correct predicted wrong answers (first misconception wins on a tie)."""
    seen, result = {q["answer"]}, {}
    for mid, val in buggy_answers(q["form"], q["params"]).items():
        if val is None or val in seen:
            continue
        seen.add(val)
        result[mid] = val
    return result


QUESTIONS = []
for qid, topic, form, params, diff in _RAW:
    QUESTIONS.append(dict(
        id=qid, topic=topic, form=form, params=params, difficulty=diff,
        text=f"Solve for x:   {render(form, params)}",
        answer=solve(form, params),
        skills=SKILLS_BY_FORM[form] + (["HandleNegatives"] if diff == 3 and "HandleNegatives" not in SKILLS_BY_FORM[form] else []),
    ))
