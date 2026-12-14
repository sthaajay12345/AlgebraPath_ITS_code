"""
OntologyService – the only part of the application that talks to the OWL file.

The interface never hard-codes domain knowledge: topics, prerequisites,
questions, hints, distractors and misconception feedback are all read from
the ontology through owlready2 and SPARQL. Swapping in an edited .owl file
(e.g. after adding questions in Protégé) changes the tutor's behaviour
without changing Python code.
"""
from fractions import Fraction
from functools import cached_property
from pathlib import Path

from owlready2 import World

DEFAULT_OWL = Path(__file__).resolve().parent.parent / "ontology" / "algebrapath.owl"
NS = "http://www.example.org/algebrapath/linear-equations.owl#"
PREFIX = f"PREFIX ap: <{NS}>\nPREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"


class OntologyService:
    def __init__(self, owl_path: Path | str = DEFAULT_OWL):
        self.world = World()
        self.onto = self.world.get_ontology(Path(owl_path).resolve().as_uri()).load()

    # ------------------------------------------------------------ helpers
    def sparql(self, query: str):
        return list(self.world.sparql(PREFIX + query))

    # ------------------------------------------------------------- topics
    @cached_property
    def topics(self) -> list[dict]:
        rows = self.sparql("""
            SELECT ?t ?label ?order ?worked WHERE {
              ?t rdf:type ap:OneStepTopic . ?t ap:label_en ?label ; ap:sequenceOrder ?order ; ap:workedExample ?worked .
            }""") + self.sparql("""
            SELECT ?t ?label ?order ?worked WHERE {
              ?t rdf:type ap:MultiStepTopic . ?t ap:label_en ?label ; ap:sequenceOrder ?order ; ap:workedExample ?worked .
            }""")
        out = []
        for t, label, order, worked in rows:
            out.append(dict(
                id=t.name.replace("Topic_", ""), label=label, order=order, worked_example=worked,
                prerequisites=[p.name.replace("Topic_", "") for p in t.hasPrerequisite],
                skills=[s.name.replace("Skill_", "") for s in t.developsSkill],
                concepts=[dict(label=c.label_en, text=c.explanationText) for c in t.usesConcept],
            ))
        return sorted(out, key=lambda d: d["order"])

    def topic(self, topic_id: str) -> dict:
        return next(t for t in self.topics if t["id"] == topic_id)

    def all_prerequisites(self, topic_id: str) -> list[str]:
        """Transitive closure of hasPrerequisite (what a reasoner would infer)."""
        seen, stack = set(), list(self.topic(topic_id)["prerequisites"])
        while stack:
            p = stack.pop()
            if p not in seen:
                seen.add(p)
                stack.extend(self.topic(p)["prerequisites"])
        return sorted(seen, key=lambda x: self.topic(x)["order"])

    def hints(self, topic_id: str) -> list[str]:
        rows = self.sparql(f"""
            SELECT ?lvl ?txt WHERE {{
              ap:Topic_{topic_id} ap:hasHint ?h . ?h ap:hintLevel ?lvl ; ap:hintText ?txt .
            }} ORDER BY ?lvl""")
        return [txt for _, txt in rows]

    # ---------------------------------------------------------- questions
    @cached_property
    def questions(self) -> dict[str, dict]:
        rows = self.sparql("""
            SELECT ?q ?text ?ans ?topic ?rank WHERE {
              ?q rdf:type ap:Question ; ap:questionText ?text ; ap:correctAnswer ?ans ;
                 ap:belongsToTopic ?topic ; ap:hasDifficulty ?d . ?d ap:difficultyRank ?rank .
            }""")
        out = {}
        for q, text, ans, topic, rank in rows:
            out[q.name] = dict(
                id=q.name, text=text, answer=Fraction(ans), topic=topic.name.replace("Topic_", ""),
                difficulty=rank, skills=[s.name.replace("Skill_", "") for s in q.requiresSkill],
                distractors={Fraction(d.distractorValue): [m.name.replace("Misconception_", "")
                                                            for m in d.indicatesMisconception]
                             for d in q.hasDistractor},
            )
        return out

    def questions_for(self, topic_id: str) -> list[dict]:
        return sorted((q for q in self.questions.values() if q["topic"] == topic_id), key=lambda q: q["id"])

    # ------------------------------------------------------- misconceptions
    @cached_property
    def misconceptions(self) -> dict[str, dict]:
        out = {}
        for m in self.onto.Misconception.instances():
            out[m.name.replace("Misconception_", "")] = dict(
                label=m.label_en, feedback=m.feedbackText,
                kind="conceptual" if self.onto.ConceptualMisconception in m.is_a else "procedural",
                skills=[s.name.replace("Skill_", "") for s in m.affectsSkill])
        return out

    @cached_property
    def skills(self) -> dict[str, dict]:
        return {s.name.replace("Skill_", ""): dict(label=s.label_en, text=s.explanationText)
                for s in self.onto.Skill.instances()}

    def stats(self) -> dict:
        o = self.onto
        return dict(classes=len(list(o.classes())), object_properties=len(list(o.object_properties())),
                    data_properties=len(list(o.data_properties())), individuals=len(list(o.individuals())),
                    topics=len(self.topics), questions=len(self.questions),
                    misconceptions=len(self.misconceptions), skills=len(self.skills))
