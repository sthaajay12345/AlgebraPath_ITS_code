"""
Optional Generative-AI Socratic hint (innovative feature 3).

If an OpenAI-compatible API key is present (OPENAI_API_KEY) the tutor can ask
a large language model for ONE guiding question. The LLM is grounded in the
ontology: it is given the equation, the topic's worked example and the
diagnosed misconception, and told not to reveal the answer.

Guardrail: any reply that contains the correct answer (in any common form) or
a final "x = ..." statement is rejected, and the tutor falls back to the
ontology's own authored hints. With no key, or on any network error, the
ontology hint is used – the system never depends on the LLM to work.
"""
import json
import os
import re
import urllib.request
from fractions import Fraction

SYSTEM_PROMPT = (
    "You are a patient maths tutor for 11-14 year olds in England. "
    "Reply with ONE short Socratic question (max 30 words) that helps the student find "
    "their next step. Never give the final answer or the value of x. Use UK spelling."
)


def answer_forms(ans: Fraction) -> set[str]:
    forms = {str(ans.numerator) if ans.denominator == 1 else f"{ans.numerator}/{ans.denominator}"}
    if ans.denominator != 1:
        forms.add(f"{float(ans):g}")
    return forms


def violates_guardrail(text: str, ans: Fraction) -> bool:
    t = text.replace("−", "-").replace(" ", "").lower()
    if re.search(r"x=-?\d", t):
        return True
    for f in answer_forms(ans):
        if re.search(rf"(?<![\d./]){re.escape(f)}(?![\d./])", t):
            return True
    return False


class SocraticHintGenerator:
    def __init__(self, client=None, model: str | None = None):
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("ALGEBRAPATH_LLM_MODEL", "gpt-4o-mini")
        self.client = client          # injectable for testing

    @property
    def enabled(self) -> bool:
        return self.client is not None or bool(self.api_key)

    def _call_api(self, user_prompt: str) -> str:
        if self.client is not None:
            return self.client(SYSTEM_PROMPT, user_prompt)
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps({"model": self.model, "temperature": 0.3, "max_tokens": 80,
                             "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                          {"role": "user", "content": user_prompt}]}).encode(),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"].strip()

    def hint(self, question: dict, topic: dict, misconception: dict | None, fallback: str) -> tuple[str, str]:
        """Returns (hint_text, source) where source is 'llm' or 'ontology'."""
        if not self.enabled:
            return fallback, "ontology"
        prompt = (f"Equation: {question['text']}\nTopic: {topic['label']}\n"
                  f"Worked example of the method: {topic['worked_example']}\n"
                  + (f"The student seems to hold this misconception: {misconception['label']}\n" if misconception else "")
                  + "Write one guiding question.")
        try:
            reply = self._call_api(prompt)
        except Exception:
            return fallback, "ontology"
        if not reply or violates_guardrail(reply, question["answer"]):
            return fallback, "ontology"
        return reply, "llm"
