"""Guards for the plus layer's ranking rules and shipped config files.

04-job-evaluation.md carries the eligibility gates A to E and the "Ranking
adjustments" table; config/plus.example.json carries the numbers; and
tools/rank_state.py resolves adjustment NAMES to those numbers when it writes
a ranking back. Three copies of the same rule is exactly where drift starts, so
these tests pin them to one another:

- the doc names gates A to E, the automatic pre-check and the adjustments;
- every adjustment key the doc names exists in config/plus.example.json, and
  every key of the example config's `ranking.adjustments` is documented;
- the defaults printed in the doc, the example config and the tool agree;
- the four shipped JSON files parse, and the catalog doc lists every company;
- the tool persists the new gate fields, applies the adjustments and files
  vetoed and held entries apart, without disturbing a result that carries none
  of them (that half is covered by test_rank_state.py and still passes).
"""
import importlib.util
import json
import re
import unittest
from pathlib import Path

from tests import test_rank_state as base

REPO = Path(__file__).resolve().parent.parent
EVALUATION = REPO / ".claude" / "skills" / "job-application-assistant" / "04-job-evaluation.md"
RANK_COMMAND = REPO / ".claude" / "commands" / "rank.md"
PLUS_EXAMPLE = REPO / "config" / "plus.example.json"
ESTAGIOS_EXAMPLE = REPO / "config" / "estagios.example.json"
DOCUMENTS_EXAMPLE = REPO / "config" / "candidate-documents.example.json"
CARREIRAS = REPO / "config" / "carreiras.json"
EMPRESAS_DOC = REPO / "docs" / "EMPRESAS.md"
RANK_STATE = REPO / "tools" / "rank_state.py"

SCORES = {"technical": 80, "experience": 60, "behavioral": 70, "career": 75}  # weighted: 72
SCORES_40 = dict.fromkeys(("technical", "experience", "behavioral", "career"), 40)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def section(text: str, heading: str) -> str:
    """Body of a `## ` section, up to the next `## ` heading."""
    start = text.index(heading) + len(heading)
    end = text.find("\n## ", start)
    return text[start:] if end == -1 else text[start:end]


def adjustment_rows(doc: str) -> dict[str, int]:
    """{config key: default} from the first two columns of the doc's table."""
    body = section(doc, "## Ranking adjustments")
    rows = re.findall(r"^\| `([a-z_]+)` \| ([+-]?\d+) \|", body, re.MULTILINE)
    return {key: int(value) for key, value in rows}


def load_rank_state_module():
    spec = importlib.util.spec_from_file_location("rank_state_under_test", RANK_STATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EvaluationFrameworkDocument(unittest.TestCase):
    def setUp(self):
        self.text = EVALUATION.read_text(encoding="utf-8")
        self.config = load_json(PLUS_EXAMPLE)["ranking"]["adjustments"]

    def test_gates_a_to_e_are_documented(self):
        for heading in (
            "### A. Education Gate",
            "### B. Demonstrated Experience Gate",
            "### C. Seniority & Level Gate",
            "### D. Driving Gate",
            "### E. Location & Language Gate",
        ):
            self.assertIn(heading, self.text, f"04-job-evaluation.md lost {heading}")

    def test_gate_rules_name_the_config_that_drives_them(self):
        gates = section(self.text, "## Eligibility Gates A to E")
        # the years limits live in kinds.<kind>.max_years (older docs named gates.max_years_dev / _support)
        self.assertTrue(re.search(r"kinds\.[<\w*>-]+\.max_years", gates)
                        or ("gates.max_years_dev" in gates and "gates.max_years_support" in gates),
                        "the gates section must name the years limit key (kinds.<kind>.max_years)")
        for needle in (
            "gates.completed_degree_required_is_fail",
            "gates.senior_titles_are_fail",
            "gates.driving_requirement_is_fail",
            "geography.onsite_regions_regex",
            "geography.remote_must_reach",
            "70%",
        ):
            self.assertIn(needle, gates, f"the gates section must mention {needle}")

    def test_automatic_pre_check_command_is_documented(self):
        self.assertIn('python3 scripts/gate_check.py <posting.txt> --title "<title>"', self.text)
        self.assertIn("floor", self.text, "the pre-check must be described as a floor, not a verdict")

    def test_upstream_sections_survive(self):
        self.assertTrue(self.text.startswith("---\nframework_version:"), "frontmatter marker missing")
        for heading in (
            "## Eligibility Gate",
            "## Language Gate",
            "## Scoring Dimensions",
            "## Company Research Cache",
            "## Weighting",
            "## Thresholds",
        ):
            self.assertIn(heading, self.text, f"upstream section {heading} was lost")

    def test_candidate_specific_text_stays_placeholder(self):
        for placeholder in ("[YOUR_PRIMARY_SKILLS]", "[YOUR_CAREER_GOAL_1]", "[YOUR_FINANCIAL_SITUATION_CONTEXT]"):
            self.assertIn(placeholder, self.text, f"/setup fills {placeholder}; it must not be pre-filled")

    def test_ranking_adjustments_section_exists_after_weighting(self):
        self.assertIn("## Ranking adjustments", self.text)
        self.assertLess(self.text.index("## Weighting"), self.text.index("## Ranking adjustments"))
        self.assertLess(self.text.index("## Ranking adjustments"), self.text.index("## Thresholds"))

    def test_every_adjustment_named_in_the_doc_exists_in_the_example_config(self):
        named = adjustment_rows(self.text)
        self.assertTrue(named, "could not read the adjustments table")
        missing = sorted(set(named) - set(self.config))
        self.assertEqual(missing, [], f"documented adjustments absent from plus.example.json: {missing}")

    def test_every_example_config_adjustment_is_documented(self):
        body = section(self.text, "## Ranking adjustments")
        undocumented = [key for key in self.config if not key.startswith("_") and f"`{key}`" not in body]
        self.assertEqual(undocumented, [], f"plus.example.json adjustments the doc never explains: {undocumented}")

    def test_defaults_in_the_doc_match_the_example_config(self):
        for key, value in adjustment_rows(self.text).items():
            self.assertEqual(self.config[key], value, f"{key}: the doc shows {value}, the example config says {self.config[key]}")

    def test_rank_state_defaults_match_the_example_config(self):
        module = load_rank_state_module()
        expected = {key: value for key, value in self.config.items() if not key.startswith("_")}
        self.assertEqual(module.ADJUSTMENT_DEFAULTS, expected)

    def test_rank_command_tells_agents_to_apply_gates_and_adjustments(self):
        text = RANK_COMMAND.read_text(encoding="utf-8")
        for field in ('"education"', '"experience_evidence"', '"coverage_pct"', '"matched_core"', '"unmatched_core"',
                      '"seniority_gate"', '"cnh_gate"', '"location_verdict"', '"language_gate"', '"adjustments"'):
            self.assertIn(field, text, f"rank.md's scoring-agent JSON lost {field}")
        self.assertIn("gate_check.py", text)
        self.assertIn("gates A to E", text)


class ShippedConfigFiles(unittest.TestCase):
    def test_all_four_files_parse_as_json(self):
        for path in (PLUS_EXAMPLE, ESTAGIOS_EXAMPLE, DOCUMENTS_EXAMPLE, CARREIRAS):
            with self.subTest(path=path.name):
                self.assertIsInstance(load_json(path), dict)

    def test_estagios_example_is_internally_consistent(self):
        config = load_json(ESTAGIOS_EXAMPLE)
        for key in ("cursos", "modos", "dias", "segmentos"):
            self.assertIn(key, config)
        for name, segment in config["segmentos"].items():
            with self.subTest(segment=name):
                self.assertIn(segment["curso"], config["cursos"])
                self.assertTrue(segment["queries"])
                re.compile(segment["titulo"])
        sectors = load_json(PLUS_EXAMPLE)["sectors"]
        for name, segment in config["segmentos"].items():
            self.assertIn(segment["navegador"], sectors, f"{name} uses a browser profile no sector defines")

    def test_candidate_documents_example_carries_no_values(self):
        config = load_json(DOCUMENTS_EXAMPLE)
        for key in ("cpf", "rg", "birth_date", "cpf_use_authorized", "matricula"):
            self.assertIn(key, config)
            self.assertEqual(config[key], "", f"{key} in the shipped example must stay empty")
        for key, value in config["address"].items():
            if key != "country":
                self.assertEqual(value, "", f"address.{key} in the shipped example must stay empty")

    def test_carreiras_catalog_is_well_formed_and_documented(self):
        catalog = load_json(CARREIRAS)
        companies = catalog["empresas"]
        self.assertGreater(len(companies), 20)
        for company in companies:
            with self.subTest(company=company.get("nome")):
                for key in ("nome", "tipo", "ats"):
                    self.assertTrue(company.get(key), f"missing {key}")
                if company["ats"] == "manual":
                    self.assertTrue(company.get("url", "").startswith("https://"))
        doc = EMPRESAS_DOC.read_text(encoding="utf-8")
        absent = [c["nome"] for c in companies if c["nome"] not in doc]
        self.assertEqual(absent, [], f"docs/EMPRESAS.md is generated from config/carreiras.json; regenerate it: {absent}")


class RankStateGatesAndAdjustments(base.RankStateCase):
    def results(self, payload):
        path = self.tmp / "results.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def apply(self, payload, *extra, expect=0):
        return self.run_tool("apply", "--results", self.results(payload), "--config", str(self.tmp / "none.json"),
                             *extra, expect=expect)

    def scored(self, key="a", **over):
        result = {"key": key, "status": "scored", "scores": dict(SCORES)}
        result.update(over)
        return result

    def test_adjustments_are_resolved_by_name_and_explain_the_score(self):
        self.write_state({"a": base.entry()})
        out = self.apply([self.scored(adjustments=["level_match", "junior_bonus", "proximity_corridor"])])
        stored = self.read_state()["a"]
        self.assertEqual(stored["rank_weighted"], 72)
        self.assertEqual(stored["rank_score"], 87)  # 72 + 3 + 4 + 8
        self.assertEqual(stored["rank_adjustments"], ["level_match", "junior_bonus", "proximity_corridor"])
        self.assertEqual(stored["rank_adjustment_total"], 15)
        self.assertEqual(stored["rank_verdict"], "Strong Fit", "the band is read from the final score")
        self.assertEqual(out["ranked"][0]["weighted"], 72)

    def test_no_adjustments_leaves_the_weighted_score_alone(self):
        self.write_state({"a": base.entry(rank_adjustments=["stale"], rank_weighted=1, rank_adjustment_total=1)})
        self.apply([self.scored()])
        stored = self.read_state()["a"]
        self.assertEqual(stored["rank_score"], 72)
        for field in ("rank_weighted", "rank_adjustments", "rank_adjustment_total"):
            self.assertNotIn(field, stored, "a re-score replaces the old adjustment trail, never mixes with it")

    def test_missing_core_tool_counts_per_tool_and_is_floored(self):
        self.write_state({"a": base.entry(), "b": base.entry()})
        self.apply([
            self.scored("a", adjustments=["missing_core_tool_penalty"]),
            self.scored("b", adjustments=["missing_core_tool_penalty"] * 4),
        ])
        state = self.read_state()
        self.assertEqual(state["a"]["rank_score"], 67)  # 72 - 5
        self.assertEqual(state["b"]["rank_score"], 62)  # 72 - 10, the cap, not 72 - 20

    def test_final_score_is_capped(self):
        self.write_state({"a": base.entry()})
        scores = dict.fromkeys(("technical", "experience", "behavioral", "career"), 98)
        self.apply([self.scored(scores=scores, adjustments=["level_match", "junior_bonus"])])
        self.assertEqual(self.read_state()["a"]["rank_score"], 100)

    def test_config_overrides_the_defaults_value_by_value(self):
        self.write_state({"a": base.entry()})
        config = self.tmp / "plus.json"
        config.write_text(json.dumps({"ranking": {"adjustments": {"level_match": 10, "junior_bonus": "x", "nope": 9}}}),
                          encoding="utf-8")
        self.run_tool("apply", "--results", self.results([self.scored(adjustments=["level_match", "junior_bonus"])]),
                      "--config", str(config))
        self.assertEqual(self.read_state()["a"]["rank_score"], 86)  # 72 + 10 (override) + 4 (default kept: "x" ignored)

    def test_unknown_or_contradictory_adjustments_are_errors_and_write_nothing(self):
        original = base.entry()
        self.write_state({"a": dict(original), "b": dict(original), "c": dict(original)})
        out = self.apply([
            self.scored("a", adjustments=["made_up"]),
            self.scored("b", adjustments=["fresh_posting_bonus", "stale_posting_penalty"]),
            self.scored("c", adjustments=["score_cap"]),
        ], expect=1)
        self.assertEqual(sorted(e["key"] for e in out["errors"]), ["a", "b", "c"])
        for key in "abc":
            self.assertEqual(self.read_state()[key], original)

    def test_gate_fields_are_persisted_and_location_is_mirrored(self):
        self.write_state({"a": base.entry()})
        self.apply([self.scored(
            education={"gate": "PASS", "reason": "no degree requirement"},
            experience_evidence={"gate": "PASS", "coverage_pct": 85, "matched_core": ["x"], "unmatched_core": [],
                                 "reason": "all central requirements evidenced"},
            seniority_gate="FLAG", cnh_gate="PASS", location_verdict="PASS", language_gate="PASS",
        )])
        stored = self.read_state()["a"]
        self.assertEqual(stored["education_gate"], "PASS")
        self.assertEqual(stored["education_gate_reason"], "no degree requirement")
        self.assertEqual(stored["experience_evidence_gate"], "PASS")
        self.assertEqual(stored["experience_coverage_pct"], 85)
        self.assertEqual(stored["experience_matched_core"], ["x"])
        self.assertEqual(stored["experience_unmatched_core"], [])
        self.assertEqual(stored["seniority_gate"], "FLAG")
        self.assertEqual(stored["cnh_gate"], "PASS")
        self.assertEqual(stored["location_gate"], "PASS")
        self.assertEqual(stored["status"], "ranked", "a seniority FLAG stays in the ranking")

    def test_a_result_without_the_new_fields_invents_no_gate(self):
        self.write_state({"a": base.entry()})
        self.apply([self.scored()])
        stored = self.read_state()["a"]
        for field in ("education_gate", "experience_evidence_gate", "seniority_gate", "cnh_gate"):
            self.assertNotIn(field, stored)
        self.assertEqual(stored["location_gate"], "PASS")

    def test_location_gate_key_is_accepted_as_the_location_verdict(self):
        self.write_state({"a": base.entry()})
        out = self.apply([self.scored(location_gate="FAIL")])
        self.assertEqual(self.read_state()["a"]["location_verdict"], "FAIL")
        self.assertEqual([r["key"] for r in out["vetoed"]], ["a"])

    def test_a_failed_gate_excludes_the_entry_and_keeps_no_score(self):
        cases = {
            "education": ({"education": {"gate": "FAIL", "reason": "bachelor's required"}}, "Excluded - degree required"),
            "experience": ({"experience_evidence": {"gate": "FAIL", "coverage_pct": 40}}, "Excluded - core experience missing"),
            "seniority": ({"seniority_gate": "FAIL"}, "Excluded - seniority"),
            "cnh": ({"cnh_gate": "FAIL"}, "Excluded - driving license"),
        }
        for name, (fields, verdict) in cases.items():
            with self.subTest(gate=name):
                self.write_state({"a": base.entry(rank_score=90)})
                out = self.apply([self.scored(adjustments=["level_match"], **fields)])
                stored = self.read_state()["a"]
                self.assertEqual(stored["status"], "skipped")
                self.assertEqual(stored["rank_verdict"], verdict)
                self.assertNotIn("rank_score", stored)
                self.assertNotIn("rank_adjustments", stored)
                self.assertEqual([r["key"] for r in out["vetoed"]], ["a"])
                self.assertEqual(out["ranked"], [])

    def test_unverified_education_or_experience_is_held_not_ranked(self):
        self.write_state({"a": base.entry(), "b": base.entry()})
        out = self.apply([
            self.scored("a", education={"gate": "FLAG", "reason": "ambiguous wording"}),
            self.scored("b", experience_evidence={"gate": "FLAG", "coverage_pct": 65}),
        ])
        state = self.read_state()
        for key in "ab":
            self.assertEqual(state[key]["status"], "held")
            self.assertEqual(state[key]["rank_verdict"], "Hold - eligibility unverified")
            self.assertEqual(state[key]["rank_score"], 72, "the score of a held job is kept for when the flag resolves")
        self.assertEqual(sorted(r["key"] for r in out["held"]), ["a", "b"])
        self.assertEqual(out["ranked"], [])

    def test_a_fail_wins_over_a_flag(self):
        self.write_state({"a": base.entry()})
        out = self.apply([self.scored(education={"gate": "FLAG"}, seniority_gate="FAIL")])
        self.assertEqual(self.read_state()["a"]["status"], "skipped")
        self.assertEqual(out["held"], [])
        self.assertEqual(out["vetoed"][0]["gate_fails"], ["seniority"])

    def test_invalid_gate_values_are_errors_and_write_nothing(self):
        original = base.entry()
        bad = (
            {"education": {"gate": "PASS_EQUIVALENT_EXPERIENCE"}},
            {"education": "PASS"},
            {"experience_evidence": {"gate": "PASS", "coverage_pct": 140}},
            {"experience_evidence": {"gate": "PASS", "coverage_pct": True}},
            {"seniority_gate": "maybe"},
            {"cnh_gate": 3},
            {"location_verdict": "NOPE"},
            {"language_gate": "probably"},
        )
        for fields in bad:
            with self.subTest(fields=fields):
                self.write_state({"a": dict(original)})
                out = self.apply([self.scored(**fields)], expect=1)
                self.assertEqual(len(out["errors"]), 1)
                self.assertEqual(self.read_state()["a"], original)

    def test_lower_case_gate_values_are_normalized(self):
        self.write_state({"a": base.entry()})
        self.apply([self.scored(seniority_gate="fail")])
        self.assertEqual(self.read_state()["a"]["seniority_gate"], "FAIL")

    def test_lower_case_location_and_language_values_are_normalized(self):
        self.write_state({"a": base.entry()})
        out = self.apply([self.scored(location_verdict="fail", language_gate="flag")])
        stored = self.read_state()["a"]
        self.assertEqual((stored["location_verdict"], stored["location_gate"], stored["language_gate"]), ("FAIL", "FAIL", "FLAG"))
        self.assertEqual([r["key"] for r in out["vetoed"]], ["a"], "a lower-case fail is still a veto")

    def test_a_fresh_gate_replaces_the_old_detail(self):
        self.write_state({"a": base.entry(experience_matched_core=["old"], experience_evidence_reason="old reason")})
        self.apply([self.scored(experience_evidence={"gate": "PASS", "coverage_pct": 90})])
        stored = self.read_state()["a"]
        self.assertNotIn("experience_matched_core", stored)
        self.assertNotIn("experience_evidence_reason", stored)
        self.assertEqual(stored["experience_coverage_pct"], 90)


if __name__ == "__main__":
    unittest.main()
