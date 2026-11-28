"""Tests for the scripts/ layer of the "plus" fork (battalion, daily e-mail, gates, tracker helpers).

Everything runs against a temporary workspace (PLUS_WORKSPACE) and a fixed date (PLUS_TODAY), with no network,
no browser and no e-mail. The scripts read their paths at import time, so each test imports them afresh after
pointing the environment at its own temp dir. What these pin:

* every script compiles, and none carries personal data (the leak scan at the bottom);
* config/plus.json is merged over defaults that mirror config/plus.example.json;
* the tracker is read and written correctly with BOTH header styles (the upstream one and the short one of the
  old scripts) and an upstream-style header is never corrupted (only a trailing `url` column is added);
* gate_check, the batalhao claim/record flow, the /apply-x4 pool, the CLT x PJ maths and the invitations alert.
"""
import contextlib
import csv
import datetime as dt
import importlib
import io
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
TODAY = "2026-06-15"
OWN_MODULES = ("plus_config", "batalhao", "apply_x4", "gate_check", "funil", "carreiras", "convites", "email_vagas",
               "email_diario", "estagios", "monitor_vagas", "pasta_vaga", "clt_pj", "lembrete_vagas")

UPSTREAM_HEADER = ("date,company,sector,role,role_type,channel,status,contact_person,fit_rating,notes,"
                   "cv_file,cover_letter_file,source,deadline")
SHORT_HEADER = "date,company,role,url,status,cv_file,cover_letter_file,notes"


def run_main(func, *args):
    """Call func(*args), return (result, stdout)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = func(*args)
    return result, buf.getvalue()


class WorkspaceCase(unittest.TestCase):
    """A temp workspace, a fixed date, and fresh imports of the scripts for each test."""

    def setUp(self):
        self.ws = Path(tempfile.mkdtemp(prefix="plus-ws-"))
        self.addCleanup(shutil.rmtree, self.ws, True)
        patcher = mock.patch.dict(os.environ, {"PLUS_WORKSPACE": str(self.ws), "PLUS_TODAY": TODAY})
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(self._restore_path)
        self._purge()
        self.addCleanup(self._purge)

    @staticmethod
    def _restore_path():
        if str(SCRIPTS) in sys.path:
            sys.path.remove(str(SCRIPTS))

    @staticmethod
    def _purge():
        for name in OWN_MODULES:
            sys.modules.pop(name, None)

    def load(self, name):
        return importlib.import_module(name)

    def write(self, rel, text):
        path = self.ws / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def config(self, **sections):
        self.write("config/plus.json", json.dumps(sections))

    def rows(self):
        with open(self.ws / "job_search_tracker.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


class TestScriptsCompile(unittest.TestCase):
    def test_every_python_script_compiles(self):
        scripts = sorted(SCRIPTS.glob("*.py"))
        self.assertGreaterEqual(len(scripts), 15, scripts)
        with tempfile.TemporaryDirectory() as tmp:
            for script in scripts:
                with self.subTest(script=script.name):
                    py_compile.compile(str(script), cfile=str(Path(tmp) / (script.name + "c")), doraise=True)

    def test_shell_script_has_valid_syntax(self):
        if not shutil.which("bash"):
            self.skipTest("bash not available")
        result = subprocess.run(["bash", "-n", str(SCRIPTS / "lembrete_8h.sh")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class TestPlusConfig(WorkspaceCase):
    def test_check_flags_the_example_persona_and_missing_agent_files(self):
        example = json.loads((REPO / "config/plus.example.json").read_text(encoding="utf-8"))
        example["sectors"]["data-ptbr"] = dict(example["sectors"]["dev-ptbr"], agent="batalhao-data-ptbr")
        self.write("config/plus.json", json.dumps(example))
        pc = self.load("plus_config")
        _, out = run_main(pc.main, ["check"])
        self.assertIn("dados de exemplo", out)
        self.assertIn(".claude/agents/batalhao-data-ptbr.md", out)
        self.assertIn("RESPOSTAS-CONFIRMADAS.md", out)

    def test_defaults_without_a_config_file(self):
        pc = self.load("plus_config")
        cand = pc.section("candidate")
        self.assertEqual((cand["name"], cand["first_name"], cand["notify_email"], cand["phone"]), ("", "", "", ""))
        self.assertEqual(pc.quem(), "o candidato")
        self.assertEqual(pc.sector_ids(), ["dev-ptbr", "dev-en", "suporte-ptbr", "support-en"])
        self.assertEqual(pc.min_score(), 68)
        self.assertEqual(pc.today(), TODAY)
        self.assertEqual(pc.cv_padrao(), "CV_Dev_PT.pdf")
        self.assertEqual(pc.workspace(), self.ws.resolve())

    def test_defaults_mirror_the_example_file(self):
        pc = self.load("plus_config")
        example = json.loads((REPO / "config" / "plus.example.json").read_text(encoding="utf-8"))
        cfg = pc.load()

        def public(node):
            if isinstance(node, dict):
                return {k: public(v) for k, v in node.items() if not str(k).startswith("_")}
            return node

        for section in ("ranking", "gates", "geography", "portals", "gmail", "language_search", "email", "filters", "monitor"):
            self.assertIn(section, example, section)
            for key, value in public(example[section]).items():
                with self.subTest(section=section, key=key):
                    self.assertIn(key, cfg[section])
                    self.assertEqual(cfg[section][key], value)
        for key in ("timezone", "utc_offset_hours", "response_language"):
            self.assertEqual(cfg["candidate"][key], example["candidate"][key], key)
        self.assertEqual(public(cfg["kinds"]), public(example["kinds"]))
        self.assertEqual(public(cfg["languages"]), public(example["languages"]))
        self.assertEqual(public(cfg["sectors"]), public(example["sectors"]))
        self.assertNotIn("max_years_dev", cfg["gates"])  # the years limits live in kinds now

    def test_user_config_overrides_and_sectors_replace_wholesale(self):
        self.config(candidate={"first_name": "Casey", "notify_email": "casey@example.com"},
                    gates={"max_years_dev": 5},
                    portals={"pace_seconds": {"gupy.io": 40}},
                    sectors={"_doc": "x", "solo": {"kind": "dev", "language": "pt", "cv_pdf": "cv/champions/Casey.pdf"}})
        pc = self.load("plus_config")
        self.assertEqual(pc.quem(), "Casey")
        self.assertEqual(pc.section("gates")["max_years_dev"], 5)
        self.assertEqual(pc.max_years("dev"), 5)  # the legacy key still sets the dev limit
        self.assertEqual(pc.max_years("suporte"), 4)  # untouched default survives the merge
        self.assertEqual(pc.section("gates")["senior_titles_are_fail"], True)
        gaps, default = pc.pace_gaps()
        self.assertEqual(gaps["gupy.io"], 40)
        self.assertEqual(gaps["linkedin.com"], 60)
        self.assertEqual(default, 12)
        self.assertEqual(pc.sector_ids(), ["solo"])
        self.assertEqual(pc.sectors()["solo"]["agent"], "batalhao-solo")
        self.assertEqual(pc.cv_padrao(), "Casey.pdf")

    def test_invalid_json_fails_with_a_clear_message(self):
        self.write("config/plus.json", "{not json")
        pc = self.load("plus_config")
        with self.assertRaises(SystemExit) as ctx:
            pc.load()
        self.assertIn("config/plus.json inválido", str(ctx.exception))

    def test_required_values_fail_only_at_the_point_of_use(self):
        pc = self.load("plus_config")
        pc.load()  # an empty e-mail is fine until something needs it
        with self.assertRaises(SystemExit) as ctx:
            pc.require_email()
        self.assertIn("candidate.notify_email", str(ctx.exception))
        self.assertIn("config/plus.json", str(ctx.exception))
        with self.assertRaises(SystemExit) as ctx:
            pc.require_name()
        self.assertIn("candidate.name", str(ctx.exception))
        self.config(candidate={"name": "Alex Example", "notify_email": "candidato@mail.test"})
        self.assertEqual(pc.require_email(), "candidato@mail.test")
        self.assertEqual(pc.require_name(), "Alex Example")
        self.config(candidate={"notify_email": "alex@example.com"})
        with self.assertRaises(SystemExit) as ctx:
            pc.require_email()
        self.assertIn("exemplo", str(ctx.exception))  # the example address is never a real recipient

    def test_timezone_falls_back_to_the_utc_offset(self):
        self.config(candidate={"timezone": "Nowhere/Invalid", "utc_offset_hours": -5})
        pc = self.load("plus_config")
        self.assertEqual(pc.tzinfo().utcoffset(None).total_seconds(), -5 * 3600)

    def test_today_follows_the_configured_timezone(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("PLUS_TODAY")
            pc = self.load("plus_config")
            self.assertRegex(pc.today(), r"^\d{4}-\d\d-\d\d$")

    def test_region_regex_can_drop_the_remote_words(self):
        pc = self.load("plus_config")
        self.assertTrue(pc.in_region("Osasco, SP"))
        self.assertTrue(pc.in_region("São Paulo"))
        self.assertFalse(pc.in_region("Remoto"))
        self.assertTrue(pc.in_region("Remoto", include_remote=True))
        self.assertFalse(pc.in_region("Curitiba"))

    def test_sector_lookup_by_kind_and_language(self):
        pc = self.load("plus_config")
        self.assertEqual(pc.sector_for("dev", "pt"), "dev-ptbr")
        self.assertEqual(pc.sector_for("dev", "en"), "dev-en")
        self.assertEqual(pc.sector_for("suporte", "pt"), "suporte-ptbr")
        self.assertEqual(pc.sector_for("support", "en"), "support-en")  # alias of the kind
        self.assertIsNone(pc.sector_for("dados", "pt"))

    def test_cli_get_and_sectors(self):
        self.config(candidate={"notify_email": "candidato@mail.test"})
        pc = self.load("plus_config")
        _, out = run_main(pc.main, ["get", "candidate.notify_email"])
        self.assertEqual(out.strip(), "candidato@mail.test")
        _, out = run_main(pc.main, ["email"])
        self.assertEqual(out.strip(), "candidato@mail.test")
        _, out = run_main(pc.main, ["sectors"])
        self.assertIn("dev-ptbr | dev | pt | batalhao-dev-ptbr", out)
        _, out = run_main(pc.main, ["kinds"])
        self.assertIn("suporte | Suporte, sistemas e implantacao | max_years 4 |", out)
        self.assertIn("dev | Desenvolvimento | max_years 3 | padrão", out)
        _, out = run_main(pc.main, ["classify", "Analista de Suporte Sênior", "https://x.gupy.io/jobs/1"])
        self.assertIn("tipo: suporte", out)
        self.assertIn("setor: suporte-ptbr", out)
        self.assertIn("acima do nível", out)

    def test_default_kind_and_language_classification(self):
        pc = self.load("plus_config")
        self.assertEqual(pc.kind_ids(), ["suporte", "dev"])
        self.assertEqual(pc.fallback_kind(), "dev")
        self.assertEqual(pc.kind_of("Analista de Implantação ERP"), "suporte")
        self.assertEqual(pc.kind_of("Analista de Aplicações"), "suporte")  # accent-insensitive: aplicac
        self.assertEqual(pc.kind_of("Desenvolvedor Python"), "dev")  # nothing matched: the fallback kind
        self.assertEqual(pc.kind_label("support"), "Suporte, sistemas e implantacao")  # alias of the kind
        self.assertEqual(pc.language_of("Desenvolvedora Back-end", ""), "pt")
        self.assertEqual(pc.language_of("Backend Engineer", "https://jobs.lever.co/x/1"), "en")
        self.assertEqual(pc.language_of("Backend Engineer", "https://acme.gupy.io/jobs/1"), "pt")  # url_hosts
        self.assertEqual(pc.language_of("Integração de sistemas", ""), "pt")  # an accented letter reads as Portuguese
        self.assertEqual(pc.response_language(), "pt-BR")

    def test_custom_kind_has_its_own_regex_limit_and_sector(self):
        self.config(kinds={"_doc": "x",
                           "dados": {"label": "Dados e BI", "title_regex": "dados|\\bdata\\b|\\bbi\\b", "max_years": 2},
                           "dev": {"label": "Desenvolvimento", "title_regex": ""}},
                    languages={"pt": {"title_regex": "analista|desenvolvedor", "url_hosts": [".com.br"]},
                               "en": {"title_regex": "", "url_hosts": []}},
                    sectors={"dados-ptbr": {"kind": "dados", "language": "pt", "cv_pdf": "cv/champions/Dados.pdf"},
                             "dev-ptbr": {"kind": "dev", "language": "pt", "cv_pdf": "cv/champions/Dev.pdf"}})
        pc = self.load("plus_config")
        self.assertEqual(pc.kind_ids(), ["dados", "dev"])  # user kinds replace the defaults wholesale
        self.assertEqual(pc.kind_of("Analista de Dados Júnior"), "dados")
        self.assertEqual(pc.kind_of("Analista de Suporte"), "dev")  # no suporte kind any more: the fallback
        self.assertEqual(pc.max_years("dados"), 2)
        self.assertEqual(pc.max_years("dev"), 3)  # final fallback
        self.assertEqual(pc.sector_of("Analista de Dados", "https://x.example/1"), "dados-ptbr")
        self.assertEqual(pc.sector_of("Desenvolvedor Python", "https://x.example/1"), "dev-ptbr")
        self.assertIsNone(pc.sector_of("Data Engineer", "https://boards.greenhouse.io/x/1"))  # no dados-en sector
        self.assertEqual(pc.kind_terms("dados"), ["dados"])  # "Dados e BI": 'bi' is too short to be a search term
        self.assertIn("(?:dados|\\bdata\\b|\\bbi\\b)", pc.title_include_pattern())

    def test_kinds_fall_back_to_the_example_two_and_years_keep_backward_compatibility(self):
        self.config(kinds={}, gates={"max_years_support": 6})
        pc = self.load("plus_config")
        self.assertEqual(pc.kind_ids(), ["suporte", "dev"])
        self.assertEqual(pc.max_years("suporte"), 6)  # legacy key, no kinds in the user config
        self.assertEqual(pc.max_years("support"), 6)
        self.assertEqual(pc.max_years("dev"), 3)
        self.config(kinds={"suporte": {"title_regex": "suporte", "max_years": 2}, "dev": {"title_regex": ""}},
                    gates={"max_years_support": 6, "max_years_dev": 5})
        pc = self.load("plus_config")
        self.assertEqual(pc.max_years("suporte"), 2)  # kinds.<kind>.max_years wins over the legacy key
        self.assertEqual(pc.max_years("dev"), 5)  # no max_years in the kind: the legacy key still counts
        self.config(kinds={"vendas": {"title_regex": ""}})
        pc = self.load("plus_config")
        self.assertEqual(pc.max_years("vendas"), 3)

    def test_label_and_email_helpers(self):
        pc = self.load("plus_config")
        self.assertEqual(pc.gmail_label("daily_links"), "LINKS DE VAGAS PARA SE CANDIDATAR")
        self.assertEqual(pc.gmail_label_full("open"), "Candidaturas/Em aberto")
        self.assertEqual(pc.gmail_label_full("internship_links", internship=True),
                         "Estagios/LINKS DE ESTÁGIOS PARA SE CANDIDATAR")
        self.assertEqual(pc.quick_jobs_label(), "Vagas rapidas")
        self.assertEqual(pc.language_search()["language"], "ingles")
        self.assertFalse([k for k in pc.language_search() if k.startswith("_")])
        with self.assertRaises(SystemExit):
            pc.gmail_label("no_such_label")
        self.config(gmail={"label_prefix": "Jobs", "labels": {"open": "Open"}}, email={"quick_jobs_label": "Quick"},
                    candidate={"response_language": "en"})
        pc = self.load("plus_config")
        self.assertEqual(pc.gmail_label_full("open"), "Jobs/Open")
        self.assertEqual(pc.gmail_label("closed"), "Encerradas")  # labels merge key by key
        self.assertEqual(pc.quick_jobs_label(), "Quick")
        self.assertEqual(pc.response_language(), "en")

    def test_check_warns_about_kinds_languages_and_sectors_that_do_not_match(self):
        self.config(kinds={"a": {"title_regex": ""}, "b": {"title_regex": ""}},
                    sectors={"s1": {"kind": "zzz", "language": "xx"}})
        pc = self.load("plus_config")
        _, out = run_main(pc.main, ["check"])
        self.assertIn("exatamente um tipo com title_regex vazia", out)
        self.assertIn('kind "zzz" não está em kinds', out)
        self.assertIn('language "xx" não está em languages', out)
        self.assertIn("plus_config.py agents --write", out)

    def test_config_option_reads_another_file(self):
        other = self.write("elsewhere.json", json.dumps({"candidate": {"notify_email": "outro@mail.test"}}))
        pc = self.load("plus_config")
        _, out = run_main(pc.main, ["--config", str(other), "get", "candidate.notify_email"])
        self.assertEqual(out.strip(), "outro@mail.test")
        with self.assertRaises(SystemExit) as ctx:
            run_main(pc.main, ["--config", str(self.ws / "missing.json"), "show"])
        self.assertIn("não encontrado", str(ctx.exception))

    def test_playwright_cli_lookup_is_generic(self):
        pc = self.load("plus_config")
        fake_home = self.ws / "home"
        fake_home.mkdir()
        with mock.patch("pathlib.Path.home", return_value=fake_home), mock.patch.dict(os.environ):
            os.environ.pop("PLAYWRIGHT_CLI_JS", None)
            with self.assertRaises(SystemExit) as ctx:
                pc.find_playwright_cli()
            self.assertIn("npx @playwright/cli --help", str(ctx.exception))
            cli = fake_home / ".npm/_npx/abc/node_modules/@playwright/cli/playwright-cli.js"
            cli.parent.mkdir(parents=True)
            cli.write_text("//", encoding="utf-8")
            self.assertEqual(pc.find_playwright_cli(), cli)
            other = self.ws / "custom-cli.js"
            other.write_text("//", encoding="utf-8")
            os.environ["PLAYWRIGHT_CLI_JS"] = str(other)
            self.assertEqual(pc.find_playwright_cli(), other)


class TestTrackerHelpers(WorkspaceCase):
    def test_missing_tracker_is_created_with_the_upstream_header_plus_url(self):
        pc = self.load("plus_config")
        fields = pc.ensure_tracker()
        self.assertEqual(",".join(fields), UPSTREAM_HEADER + ",url")
        self.assertEqual((self.ws / "job_search_tracker.csv").read_text(encoding="utf-8").splitlines()[0], UPSTREAM_HEADER + ",url")

    def test_upstream_header_only_gains_a_trailing_url_column(self):
        old_row = "2026-05-01,Old Co,,Dev,,portal,applied,,80,\"note, with comma\",cv.pdf,,https://old.example/job,\n"
        path = self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n" + old_row)
        pc = self.load("plus_config")
        with open(path, "a", encoding="utf-8"):
            pass
        pc.append_row({"date": TODAY, "company": "New Co", "role": "Dev", "url": "https://new.example/1", "status": "drafted",
                       "notes": "n", "unknown_column": "ignored"})
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], UPSTREAM_HEADER + ",url")
        self.assertEqual(lines[1], old_row.rstrip("\n"))  # the old row is byte-identical
        rows = self.rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["notes"], "note, with comma")
        self.assertEqual(rows[1]["url"], "https://new.example/1")
        self.assertEqual(rows[1]["source"], "")
        self.assertEqual(rows[1]["deadline"], "")
        self.assertEqual(list(rows[1]), UPSTREAM_HEADER.split(",") + ["url"])

    def test_short_header_is_kept_exactly(self):
        path = self.write("job_search_tracker.csv", SHORT_HEADER + "\n")
        pc = self.load("plus_config")
        pc.append_row({"date": TODAY, "company": "Acme", "role": "Dev", "url": "https://a.example/1", "status": "applied",
                       "cv_file": "cv.pdf", "cover_letter_file": "", "notes": "x"})
        self.assertEqual(path.read_text(encoding="utf-8").splitlines()[0], SHORT_HEADER)
        with open(path, newline="", encoding="utf-8") as f:
            data = list(csv.reader(f))
        self.assertEqual(data[1], [TODAY, "Acme", "Dev", "https://a.example/1", "applied", "cv.pdf", "", "x"])

    def test_file_without_trailing_newline_is_not_corrupted(self):
        path = self.write("job_search_tracker.csv", SHORT_HEADER + "\n2026-05-01,Old,Dev,https://o.example,applied,,,n")
        pc = self.load("plus_config")
        pc.append_row({"date": TODAY, "company": "New", "role": "Dev", "url": "https://n.example", "status": "drafted"})
        self.assertEqual([r["company"] for r in self.rows()], ["Old", "New"])
        self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 3)

    def test_crlf_header_gets_url_without_losing_its_line_ending(self):
        path = self.write("job_search_tracker.csv", "")
        path.write_bytes((UPSTREAM_HEADER + "\r\n2026-05-01,Old,,Dev,,,applied,,,,,,,\r\n").encode())
        pc = self.load("plus_config")
        pc.ensure_tracker()
        raw = path.read_bytes()
        self.assertTrue(raw.startswith((UPSTREAM_HEADER + ",url\r\n").encode()), raw[:200])

    def test_url_falls_back_to_the_source_column(self):
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n2026-05-01,Old Co,,Dev,,portal,applied,,,,,,https://old.example/job,\n")
        pc = self.load("plus_config")
        rows = pc.read_tracker()
        self.assertEqual(rows[0]["url"], "https://old.example/job")
        self.assertEqual(pc.row_url({"source": "linkedin feed"}), "")

    def test_read_tracker_without_a_file_is_empty(self):
        pc = self.load("plus_config")
        self.assertEqual(pc.read_tracker(), [])


class TestGateCheck(WorkspaceCase):
    def verdict(self, text, title="Desenvolvedor Pleno", **gates):
        if gates:
            self.config(gates=gates)
        gc = self.load("gate_check")
        return gc.check(text, title)

    def test_completed_degree_required_fails_education(self):
        res = self.verdict("Requisitos: ensino superior completo em Ciência da Computação. Vaga remota.")
        self.assertEqual(res["education"]["verdict"], "FAIL")

    def test_equivalent_experience_is_not_a_fail(self):
        res = self.verdict("Requisitos: superior completo ou experiência equivalente. Vaga remota.")
        self.assertNotEqual(res["education"]["verdict"], "FAIL")

    def test_degree_gate_can_be_downgraded_by_config(self):
        res = self.verdict("Requisitos: ensino superior completo. Vaga remota.", completed_degree_required_is_fail=False)
        self.assertEqual(res["education"]["verdict"], "FLAG")

    def test_soft_word_on_another_line_does_not_soften_the_degree(self):
        res = self.verdict("Requisitos:\n- Superior completo em TI\nDiferencial: Docker")
        self.assertEqual(res["education"]["verdict"], "FAIL")

    def test_equivalent_experience_in_the_next_sentence_softens_the_degree(self):
        res = self.verdict("Superior completo em TI. Aceitamos experiência equivalente.")
        self.assertEqual(res["education"]["verdict"], "FLAG")

    def test_unrelated_in_progress_degree_does_not_soften_a_required_language(self):
        res = self.verdict("Graduação completa ou em andamento.\nEspanhol fluente obrigatório.")
        self.assertEqual(res["language"]["verdict"], "FAIL")

    def test_language_marked_as_a_plus_is_only_a_flag(self):
        res = self.verdict("Inglês avançado. Espanhol fluente é um plus.")
        self.assertEqual(res["language"]["verdict"], "FLAG")

    def test_desirable_on_the_next_bullet_does_not_soften_the_driving_licence(self):
        res = self.verdict("- CNH categoria B\n- Desejável: inglês")
        self.assertEqual(res["cnh"]["verdict"], "FAIL")

    def test_remote_lock_follows_the_candidate_country(self):
        self.assertEqual(self.verdict("Remote, US only.")["location"]["verdict"], "FAIL")
        self.assertEqual(self.verdict("Fully remote (Brazil only).")["location"]["verdict"], "PASS")
        self.config(geography={"remote_must_reach": "portugal"})
        gc = self.load("gate_check")
        self.assertEqual(gc.check("Remote role, EU only.", "Dev")["location"]["verdict"], "PASS")
        self.assertEqual(gc.check("Fully remote (Brazil only).", "Dev")["location"]["verdict"], "FAIL")

    def test_senior_title_fails_seniority(self):
        res = self.verdict("Vaga remota para quem gosta de código.", title="Desenvolvedor Backend Sênior")
        self.assertEqual(res["seniority"]["verdict"], "FAIL")

    def test_senior_title_can_be_allowed_by_config(self):
        res = self.verdict("Vaga remota para quem gosta de código.", title="Desenvolvedor Backend Sênior", senior_titles_are_fail=False)
        self.assertEqual(res["seniority"]["verdict"], "PASS")

    def test_driving_licence_fails_cnh(self):
        res = self.verdict("Requisito: CNH categoria B obrigatória para visitas a clientes. Vaga remota.")
        self.assertEqual(res["cnh"]["verdict"], "FAIL")
        res = self.verdict("CNH categoria B obrigatória. Vaga remota.", driving_requirement_is_fail=False)
        self.assertEqual(res["cnh"]["verdict"], "FLAG")

    def test_remote_posting_passes_location(self):
        res = self.verdict("Trabalho 100% remoto, de qualquer lugar do Brasil.")
        self.assertEqual(res["location"]["verdict"], "PASS")

    def test_onsite_follows_the_configured_regions(self):
        text = "Vaga presencial em Curitiba, PR."
        self.assertEqual(self.verdict(text)["location"]["verdict"], "FAIL")
        res = self.verdict("Vaga presencial em Osasco, SP.")
        self.assertEqual(res["location"]["verdict"], "PASS")
        self.config(geography={"onsite_regions_regex": "curitiba"})
        self.assertEqual(self.load("gate_check").check(text, "Dev")["location"]["verdict"], "PASS")

    def test_undeclared_language_fails(self):
        res = self.verdict("Alemão fluente obrigatório para falar com a matriz. Vaga remota.")
        self.assertEqual(res["language"]["verdict"], "FAIL")
        res = self.verdict("Fluent German required. Remote position.")
        self.assertEqual(res["language"]["verdict"], "FAIL")

    def test_declared_language_can_be_removed_from_the_gate(self):
        self.config(gates={"undeclared_languages_regex": "alemao|german"})
        gc = self.load("gate_check")
        self.assertEqual(gc.check("Espanhol fluente. Vaga remota.", "Dev")["language"]["verdict"], "PASS")
        self.assertEqual(gc.check("Alemão fluente. Vaga remota.", "Dev")["language"]["verdict"], "FAIL")

    def test_years_above_the_limit_fail_and_at_the_limit_flag(self):
        # defaults: dev limit 3, support limit 4
        self.assertEqual(self.verdict("Exigimos 4 anos de experiência com Node. Remoto.")["seniority"]["verdict"], "FAIL")
        self.assertEqual(self.verdict("Exigimos 3 anos de experiência com Node. Remoto.")["seniority"]["verdict"], "FLAG")
        self.assertEqual(self.verdict("Exigimos 2 anos de experiência com Node. Remoto.")["seniority"]["verdict"], "PASS")
        sup = "Analista de Suporte"
        self.assertEqual(self.verdict("Exigimos 4 anos de experiência em suporte. Remoto.", title=sup)["seniority"]["verdict"], "FLAG")
        self.assertEqual(self.verdict("Exigimos 5 anos de experiência em suporte. Remoto.", title=sup)["seniority"]["verdict"], "FAIL")

    def test_years_limits_come_from_config(self):
        # the legacy gates.max_years_dev key still works for configs written before kinds
        res = self.verdict("Exigimos 4 anos de experiência com Node. Remoto.", max_years_dev=5)
        self.assertEqual(res["seniority"]["verdict"], "PASS")
        res = self.verdict("Exigimos 5 anos de experiência com Node. Remoto.", max_years_dev=5)
        self.assertEqual(res["seniority"]["verdict"], "FLAG")
        res = self.verdict("Exigimos 6 anos de experiência com Node. Remoto.", max_years_dev=5)
        self.assertEqual(res["seniority"]["verdict"], "FAIL")

    def test_years_cap_follows_the_kind_of_the_title(self):
        self.config(kinds={"dados": {"title_regex": "dados|\\bdata\\b", "max_years": 2},
                           "dev": {"title_regex": "", "max_years": 6}})
        gc = self.load("gate_check")
        text = "Exigimos {} anos de experiência. Vaga remota."
        self.assertEqual(gc.check(text.format(2), "Analista de Dados")["seniority"]["verdict"], "FLAG")
        self.assertEqual(gc.check(text.format(3), "Analista de Dados")["seniority"]["verdict"], "FAIL")
        self.assertEqual(gc.check(text.format(5), "Desenvolvedor Go")["seniority"]["verdict"], "PASS")
        self.assertEqual(gc.check(text.format(6), "Desenvolvedor Go")["seniority"]["verdict"], "FLAG")

    def test_level_gate_follows_the_excluded_title_regex(self):
        self.assertEqual(self.verdict("Vaga remota.", title="Atendente de SAC")["level"]["verdict"], "FAIL")
        self.assertEqual(self.verdict("Vaga remota.", title="Analista de Suporte N2")["level"]["verdict"], "PASS")
        res = self.verdict("Vaga remota.", title="Atendente de SAC", excluded_title_regex="")
        self.assertEqual(res["level"]["verdict"], "PASS")  # empty regex: the level gate always passes
        res = self.verdict("Vaga remota.", title="Designer Gráfico", excluded_title_regex="design")
        self.assertEqual(res["level"]["verdict"], "FAIL")

    def test_senior_title_regex_comes_from_config(self):
        res = self.verdict("Vaga remota.", title="Desenvolvedor Pleno", senior_title_regex="\\bpleno\\b")
        self.assertEqual(res["seniority"]["verdict"], "FAIL")
        res = self.verdict("Vaga remota.", title="Desenvolvedor Sênior", senior_title_regex="\\bpleno\\b")
        self.assertEqual(res["seniority"]["verdict"], "PASS")

    def test_cli_exit_code_follows_the_fail_gates(self):
        gc = self.load("gate_check")
        path = self.write("ad.txt", "Ensino superior completo. Vaga remota.")
        _, out = run_main(lambda: gc.main([str(path), "--title", "Dev"]))
        self.assertIn("education", out)
        code, _ = run_main(gc.main, [str(path), "--title", "Dev"])
        self.assertEqual(code, 1)
        ok = self.write("ok.txt", "Vaga 100% remota para quem gosta de código.")
        code, _ = run_main(gc.main, [str(ok), "--title", "Dev"])
        self.assertEqual(code, 0)


class TestBatalhao(WorkspaceCase):
    def test_second_claim_for_the_same_job_is_a_duplicate(self):
        b = self.load("batalhao")
        code, out = run_main(b.cmd_claim, "dev-ptbr", "Acme Ltda", "Dev Pleno", "https://acme.example/jobs/1")
        self.assertEqual((code, out.strip()), (0, "OK"))
        code, out = run_main(b.cmd_claim, "dev-en", "Acme", "Dev Pleno", "https://www.acme.example/jobs/1?utm_source=x")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("DUP:"), out)
        self.assertIn("dev-ptbr", out)

    def test_released_claim_can_be_taken_again(self):
        b = self.load("batalhao")
        run_main(b.cmd_claim, "dev-ptbr", "Acme", "Dev", "https://acme.example/jobs/1")
        run_main(b.cmd_release, "dev-ptbr", "https://acme.example/jobs/1", "formulário quebrado")
        code, out = run_main(b.cmd_claim, "dev-en", "Acme", "Dev", "https://acme.example/jobs/1")
        self.assertEqual((code, out.strip()), (0, "OK"))

    def test_record_creates_the_tracker_with_the_upstream_header_plus_url(self):
        b = self.load("batalhao")
        run_main(b.cmd_claim, "dev-ptbr", "Acme", "Dev Pleno", "https://acme.example/jobs/1")
        _, out = run_main(b.cmd_record, "dev-ptbr", "Acme", "Dev Pleno", "https://acme.example/jobs/1", "drafted", "cv.pdf", "score 80")
        self.assertEqual(out.strip(), "GRAVADO")
        text = (self.ws / "job_search_tracker.csv").read_text(encoding="utf-8")
        self.assertEqual(text.splitlines()[0], UPSTREAM_HEADER + ",url")
        row = self.rows()[0]
        self.assertEqual((row["company"], row["role"], row["url"], row["status"], row["cv_file"]), ("Acme", "Dev Pleno", "https://acme.example/jobs/1", "drafted", "cv.pdf"))
        self.assertEqual(row["notes"], "[batalhao:dev-ptbr] score 80")
        self.assertEqual(row["date"], TODAY)
        claims = json.loads((self.ws / "output/batalhao/claims.json").read_text(encoding="utf-8"))["claims"]
        self.assertEqual(claims[0]["state"], "drafted")

    def test_record_with_the_short_header_keeps_it(self):
        self.write("job_search_tracker.csv", SHORT_HEADER + "\n")
        b = self.load("batalhao")
        run_main(b.cmd_record, "dev-en", "Globex", "Support Engineer", "https://globex.example/p/9", "applied", "cv.pdf", "ok", "carta.pdf")
        lines = (self.ws / "job_search_tracker.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], SHORT_HEADER)
        row = self.rows()[0]
        self.assertEqual((row["company"], row["url"], row["status"], row["cover_letter_file"]), ("Globex", "https://globex.example/p/9", "applied", "carta.pdf"))

    def test_record_never_corrupts_an_upstream_header(self):
        old = "2026-05-01,Old Co,,Dev,,portal,applied,,80,,old.pdf,,https://old.example/job,2026-06-01\n"
        path = self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n" + old)
        b = self.load("batalhao")
        run_main(b.cmd_record, "dev-ptbr", "New Co", "Dev", "https://new.example/1", "drafted", "cv.pdf", "n")
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], UPSTREAM_HEADER + ",url")
        self.assertEqual(lines[1], old.rstrip("\n"))
        rows = self.rows()
        self.assertEqual([r["company"] for r in rows], ["Old Co", "New Co"])
        self.assertEqual(rows[1]["url"], "https://new.example/1")
        self.assertEqual(rows[0]["deadline"], "2026-06-01")

    def test_record_twice_does_not_duplicate_the_row(self):
        b = self.load("batalhao")
        args = ("dev-ptbr", "Acme", "Dev", "https://acme.example/jobs/1", "drafted", "cv.pdf", "n")
        run_main(b.cmd_record, *args)
        _, out = run_main(b.cmd_record, *args)
        self.assertIn("JA REGISTRADA", out)
        self.assertEqual(len(self.rows()), 1)

    def test_claim_sees_a_job_recorded_with_the_url_in_the_source_column(self):
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n2026-05-01,Old Co,,Dev,,portal,applied,,,,,,https://old.example/job,\n")
        b = self.load("batalhao")
        code, out = run_main(b.cmd_claim, "dev-ptbr", "Other Name", "Other Role", "https://old.example/job")
        self.assertEqual(code, 1)
        self.assertIn("mesma URL", out)

    def test_pace_and_block_use_the_configured_domains(self):
        b = self.load("batalhao")
        code, out = run_main(b.cmd_pace, "dev-ptbr", "https://www.linkedin.com/jobs/view/1")
        self.assertEqual(code, 0)
        self.assertIn("LIBERADO linkedin.com", out)
        code, out = run_main(b.cmd_pace, "dev-ptbr", "https://br.indeed.com/vaga")
        self.assertEqual(code, 2)
        self.assertIn("PROIBIDO", out)
        run_main(b.cmd_bloqueio, "dev-ptbr", "https://jobs.example.org/x", "403")
        code, _ = run_main(b.cmd_pace, "dev-en", "https://jobs.example.org/y")
        self.assertEqual(code, 2)
        self.assertEqual(b.domain_of("https://x.gupy.io/job/1"), "gupy.io")
        self.assertEqual(b.domain_of("http://localhost:8000/a"), "localhost")

    def test_record_updates_the_existing_row_instead_of_duplicating(self):
        b = self.load("batalhao")
        url = "https://acme.gupy.io/jobs/1"
        run_main(b.cmd_record, "dev-ptbr", "Acme", "Dev Pleno", url, "blocked_portal", "cv.pdf", "CAPTCHA")
        _, out = run_main(b.cmd_record, "dev-ptbr", "Acme", "Dev Pleno", url + "?utm_source=x", "applied", "cv.pdf", "enviada", "carta.pdf")
        self.assertIn("ATUALIZADA (blocked_portal -> applied)", out)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["status"], rows[0]["cover_letter_file"]), ("applied", "carta.pdf"))
        self.assertIn("CAPTCHA", rows[0]["notes"])
        self.assertIn("enviada", rows[0]["notes"])

    def test_atualizar_changes_status_or_only_appends_a_note(self):
        b = self.load("batalhao")
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n2026-11-01,Old,,Dev,,,applied,,,first,,,https://old.example/1,\n")
        code, out = run_main(b.cmd_atualizar, "retomada", "https://old.example/1", "-", "retomada, parada em CAPTCHA")
        self.assertEqual(code, 0)
        self.assertIn("ATUALIZADA (applied -> applied)", out)
        code, _ = run_main(b.cmd_atualizar, "dev-ptbr", "https://old.example/1", "interview", "convite para entrevista")
        self.assertEqual(code, 0)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "interview")
        self.assertTrue(rows[0]["notes"].startswith("first; "))
        self.assertIn("retomada, parada em CAPTCHA", rows[0]["notes"])
        self.assertEqual(rows[0]["source"], "https://old.example/1")  # found through `source`, header untouched
        code, out = run_main(b.cmd_atualizar, "dev-ptbr", "https://nope.example/9", "-", "x")
        self.assertEqual(code, 1)

    def test_stale_claims_stop_blocking_after_a_day(self):
        b = self.load("batalhao")
        run_main(b.cmd_claim, "dev-ptbr", "Acme", "Dev", "https://acme.example/1")
        claims = json.loads((self.ws / "output/batalhao/claims.json").read_text(encoding="utf-8"))
        claims["claims"][0]["at"] = "2026-01-01T08:00:00"
        (self.ws / "output/batalhao/claims.json").write_text(json.dumps(claims), encoding="utf-8")
        code, out = run_main(b.cmd_claim, "dev-en", "Acme", "Dev", "https://acme.example/1")
        self.assertEqual((code, out.strip()), (0, "OK"))

    def test_nav_runs_the_browser_in_the_agent_session(self):
        b = self.load("batalhao")
        with mock.patch.object(b.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "ok\n", "")
            code, _ = run_main(b.main, ["nav", "dev-en", "goto", "https://x.example/1"])
        self.assertEqual(code, 0)
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["APPLICATION_BROWSER_SESSION"], "batalhao-dev-en")
        self.assertEqual(run.call_args.args[0][-2:], ["goto", "https://x.example/1"])

    def test_unblock_removes_an_agent_block_but_not_a_config_block(self):
        b = self.load("batalhao")
        run_main(b.cmd_bloqueio, "dev-ptbr", "https://www.linkedin.com/jobs/view/1", "429")
        code, _ = run_main(b.cmd_pace, "dev-en", "https://br.linkedin.com/jobs/view/2")
        self.assertEqual(code, 2)
        _, listing = run_main(b.cmd_bloqueios)
        self.assertIn("linkedin.com: 429", listing)
        self.assertIn("indeed.com: bloqueado pela config", listing)
        code, out = run_main(b.cmd_desbloquear, "https://br.linkedin.com/jobs/view/2")
        self.assertEqual(code, 0)
        self.assertIn("desbloqueado", out)
        code, _ = run_main(b.cmd_pace, "dev-en", "https://br.linkedin.com/jobs/view/2")
        self.assertEqual(code, 0)
        code, out = run_main(b.cmd_desbloquear, "indeed.com")
        self.assertEqual(code, 1)
        self.assertIn("portals.blocked_domains", out)

    def test_blocked_domains_and_pace_come_from_config(self):
        self.config(portals={"blocked_domains": ["vagas.example"], "pace_seconds": {"default": 30}})
        b = self.load("batalhao")
        self.assertEqual(b.BANNED, ("vagas.example",))
        self.assertEqual(b.DEFAULT_GAP, 30)
        code, _ = run_main(b.cmd_pace, "dev-ptbr", "https://vagas.example/1")
        self.assertEqual(code, 2)
        code, _ = run_main(b.cmd_pace, "dev-ptbr", "https://br.indeed.com/1")
        self.assertEqual(code, 0)

    def test_human_queue_names_the_candidate_from_config(self):
        b = self.load("batalhao")
        run_main(b.cmd_humano, "dev-ptbr", "Acme", "Dev", "https://acme.example/1", "CAPTCHA")
        text = (self.ws / "output/batalhao/SESSAO-ACOMPANHADA.md").read_text(encoding="utf-8")
        self.assertIn("Sessão acompanhada com o candidato", text)
        self.assertIn("CAPTCHA", text)
        self.config(candidate={"first_name": "Alex"})
        b = self.load("batalhao")
        (self.ws / "output/batalhao/SESSAO-ACOMPANHADA.md").unlink()
        run_main(b.cmd_humano, "dev-ptbr", "Acme", "Dev", "https://acme.example/1", "CAPTCHA")
        self.assertIn("Sessão acompanhada com Alex", (self.ws / "output/batalhao/SESSAO-ACOMPANHADA.md").read_text(encoding="utf-8"))

    def test_main_rejects_wrong_argument_counts(self):
        b = self.load("batalhao")
        code, out = run_main(b.main, ["claim", "only-one"])
        self.assertEqual(code, 1)
        self.assertIn("Uso (rodar da raiz do repo)", out)
        code, _ = run_main(b.main, [])
        self.assertEqual(code, 1)

    def test_browser_session_default_is_generic(self):
        source = (SCRIPTS / "application-browser.py").read_text(encoding="utf-8")
        self.assertIn("SESSAO_PADRAO = 'applications'", source)
        self.assertIsNone(re.search(r"applications-\d{6,}", source))

    def test_application_browser_explains_how_to_cache_the_playwright_cli(self):
        env = dict(os.environ, HOME=str(self.ws), PLUS_WORKSPACE=str(self.ws))
        env.pop("PLAYWRIGHT_CLI_JS", None)
        result = subprocess.run([sys.executable, str(SCRIPTS / "application-browser.py"), "tab-list"], env=env,
                                capture_output=True, text=True, cwd=str(self.ws))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("npx @playwright/cli --help", result.stderr)


class TestApplyX4(WorkspaceCase):
    def seen(self, **extra):
        base = {"status": "ranked", "rank_score": 80, "rank_date": TODAY, "posted": TODAY, "notes": "", "education_gate": "PASS",
                "experience_evidence_gate": "PASS", "location_gate": "PASS", "cnh_gate": "PASS", "language_gate": "PASS",
                "seniority_gate": "PASS"}
        base.update(extra)
        return base

    def fixture(self):
        jobs = {
            "ok-dev": self.seen(title="Desenvolvedor Full Stack Pleno", company="Acme", url="https://acme.gupy.io/jobs/1", rank_score=82),
            "ok-support-en": self.seen(title="Support Engineer", company="Globex", url="https://boards.greenhouse.io/globex/jobs/2", rank_score=75),
            "gate-fail": self.seen(title="Desenvolvedor Backend", company="Initech", url="https://initech.gupy.io/jobs/3", location_gate="FAIL"),
            "senior": self.seen(title="Desenvolvedor Sênior", company="Umbrella", url="https://umbrella.gupy.io/jobs/4"),
            "dup": self.seen(title="Desenvolvedor Node", company="Hooli", url="https://hooli.gupy.io/jobs/5"),
            "low": self.seen(title="Desenvolvedor Júnior", company="Low Co", url="https://low.gupy.io/jobs/6", rank_score=60),
            "stale": self.seen(title="Desenvolvedor React", company="Old Co", url="https://old.gupy.io/jobs/7", rank_date="2026-01-01"),
            "intern": self.seen(title="Estágio em Desenvolvimento", company="Intern Co", url="https://i.gupy.io/jobs/8", tipo="estagio"),
            "held": self.seen(title="Desenvolvedor Vue", company="Held Co", url="https://held.gupy.io/jobs/9", status="held"),
        }
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": jobs}))
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n2026-06-01,Hooli,,Desenvolvedor Node,,portal,applied,,,,,,https://hooli.gupy.io/jobs/5,\n")

    def pool(self, *args):
        x4 = self.load("apply_x4")
        _, out = run_main(x4.main, ["pool", *args])
        return json.loads(out)

    def test_pool_keeps_only_eligible_ranked_jobs_per_sector(self):
        self.fixture()
        pool = self.pool()
        self.assertEqual(sorted(pool), ["dev-en", "dev-ptbr", "suporte-ptbr", "support-en"])
        self.assertEqual([j["company"] for j in pool["dev-ptbr"]], ["Acme"])
        self.assertEqual([j["company"] for j in pool["support-en"]], ["Globex"])
        self.assertEqual(pool["dev-en"], [])
        self.assertEqual(pool["suporte-ptbr"], [])
        self.assertEqual(pool["dev-ptbr"][0]["score"], 82)

    def test_pool_minimum_comes_from_config_and_can_be_overridden(self):
        self.fixture()
        self.config(ranking={"min_score": 80})
        pool = self.pool()
        self.assertEqual([j["company"] for j in pool["dev-ptbr"]], ["Acme"])
        self.assertEqual(pool["support-en"], [])
        pool = self.pool("--min", "70")
        self.assertEqual([j["company"] for j in pool["support-en"]], ["Globex"])

    def test_pool_without_a_matching_sector_drops_the_job(self):
        self.fixture()
        self.config(sectors={"so-dev": {"kind": "dev", "language": "pt", "cv_pdf": "cv/champions/X.pdf"}})
        pool = self.pool()
        self.assertEqual(list(pool), ["so-dev"])
        self.assertEqual([j["company"] for j in pool["so-dev"]], ["Acme"])

    def test_senior_titles_stay_in_the_pool_when_config_allows_them(self):
        self.fixture()
        self.config(gates={"senior_titles_are_fail": False})
        companies = [j["company"] for j in self.pool()["dev-ptbr"]]
        self.assertIn("Umbrella", companies)

    def test_pool_needs_the_seen_jobs_file(self):
        x4 = self.load("apply_x4")
        with self.assertRaises(SystemExit) as ctx:
            run_main(x4.main, ["pool"])
        self.assertIn("seen_jobs.json", str(ctx.exception))

    def test_sector_of_maps_kind_and_language_to_a_configured_sector(self):
        x4 = self.load("apply_x4")
        self.assertEqual(x4.sector_of("Desenvolvedor Full Stack", "https://x.example/1"), "dev-ptbr")
        self.assertEqual(x4.sector_of("Full Stack Engineer", "https://boards.greenhouse.io/x/1"), "dev-en")
        self.assertEqual(x4.sector_of("Analista de Suporte N2", "https://x.example/1"), "suporte-ptbr")
        self.assertEqual(x4.sector_of("Technical Support Engineer", "https://jobs.lever.co/x/1"), "support-en")
        self.assertEqual(x4.sector_of("Backend Engineer", "https://x.com.br/1"), "dev-ptbr")  # a .com.br host reads as Portuguese
        self.assertFalse(hasattr(x4, "SUPPORT") or hasattr(x4, "PT_HOSTS"))  # no hard-coded classifier left

    def test_pool_routes_a_custom_kind_to_its_sector_and_drops_excluded_titles(self):
        jobs = {
            "data": self.seen(title="Analista de Dados", company="DataCo", url="https://d.gupy.io/jobs/1", rank_score=81),
            "dev": self.seen(title="Desenvolvedor Python", company="DevCo", url="https://v.gupy.io/jobs/2", rank_score=79),
            "sac": self.seen(title="Atendente de SAC", company="SacCo", url="https://s.gupy.io/jobs/3", rank_score=90),
        }
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": jobs}))
        self.config(kinds={"dados": {"title_regex": "dados", "max_years": 2}, "dev": {"title_regex": ""}},
                    sectors={"dados-ptbr": {"kind": "dados", "language": "pt"}, "dev-ptbr": {"kind": "dev", "language": "pt"}})
        pool = self.pool()
        self.assertEqual([j["company"] for j in pool["dados-ptbr"]], ["DataCo"])
        self.assertEqual([j["company"] for j in pool["dev-ptbr"]], ["DevCo"])  # SacCo: gates.excluded_title_regex


class TestCltPj(WorkspaceCase):
    def test_numbers_are_sane(self):
        c = self.load("clt_pj")
        self.assertAlmostEqual(c.inss_clt(1621.00), 121.575, places=2)
        self.assertAlmostEqual(c.inss_clt(10000), 988.09, places=1)  # capped at the ceiling
        self.assertEqual(c.irrf(2000, c.inss_clt(2000)), 0)
        self.assertGreater(c.irrf(8000, c.inss_clt(8000)), 0)
        previous = 0
        for salary in (4000, 6000, 8000, 10000):
            pj = c.pj_equivalente(salary, 1200, 300, 12)
            self.assertGreater(pj, salary, salary)
            self.assertLess(pj, salary * 2, salary)
            self.assertGreater(pj, previous)
            previous = pj
            self.assertGreater(c.pj_equivalente(salary, 1200, 300, 11), pj)  # fewer billed months need a higher rate

    def test_equivalent_pj_nets_the_same_yearly_money_as_clt(self):
        c = self.load("clt_pj")
        pj = c.pj_equivalente(6000, 1200, 300, 12)
        self.assertAlmostEqual(c.pj_liquido_mensal(pj, 300) * 12, c.clt_anual(6000, 1200), delta=5)

    def test_very_high_salary_does_not_crash(self):
        c = self.load("clt_pj")
        self.assertGreater(c.pj_equivalente(60000, 1200, 300, 12), 60000)

    def test_cli_prints_the_table(self):
        c = self.load("clt_pj")
        with mock.patch.object(sys, "argv", ["clt_pj.py", "6000"]):
            _, out = run_main(c.main)
        self.assertIn("CLT bruto | PJ equivalente | fator", out)
        self.assertIn("6000", out)


class TestConvites(WorkspaceCase):
    def invites(self):
        def day(n):
            return (dt.date.fromisoformat(TODAY) + dt.timedelta(days=n)).isoformat()

        return {"convites": [
            {"empresa": "Late Co", "vaga": "Dev", "etapa": "teste", "link": "https://l.example", "recebido": day(-6), "prazo": day(-2), "status": "aberto"},
            {"empresa": "Today Co", "vaga": "Dev", "etapa": "vídeo", "link": "https://t.example", "recebido": day(-3), "prazo": day(0), "status": "aberto"},
            {"empresa": "Soon Co", "vaga": "Dev", "etapa": "entrevista", "link": "https://s.example", "recebido": day(-1), "prazo": day(3), "status": "aberto"},
            {"empresa": "Default Co", "vaga": "Dev", "etapa": "questionário", "link": "https://d.example", "recebido": day(-1), "status": "aberto"},
            {"empresa": "Done Co", "vaga": "Dev", "etapa": "teste", "link": "https://x.example", "recebido": day(-9), "prazo": day(-5), "status": "feito"},
        ]}

    def test_open_invites_are_classified_and_sorted_by_deadline(self):
        cv = self.load("convites")
        lines = cv.linhas(self.invites(), cv.pc.today_date())
        self.assertEqual(len(lines), 4)  # the "feito" one is not listed
        self.assertTrue(lines[0].startswith("[ATRASADO 2d] Late Co"), lines[0])
        self.assertTrue(lines[1].startswith("[VENCE HOJE] Today Co"), lines[1])
        self.assertTrue(lines[2].startswith("[faltam 2d] Default Co"), lines[2])  # no deadline: received + 3 days
        self.assertTrue(lines[3].startswith("[faltam 3d] Soon Co"), lines[3])

    def test_hook_prints_session_start_json_only_when_something_is_open(self):
        cv = self.load("convites")
        with mock.patch.object(sys, "argv", ["convites.py", "--hook"]):
            _, out = run_main(cv.main)
        self.assertEqual(out, "")  # no file, no noise
        self.write("diario/convites.json", json.dumps(self.invites()))
        with mock.patch.object(sys, "argv", ["convites.py", "--hook"]):
            _, out = run_main(cv.main)
        payload = json.loads(out)
        self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("CONVITES ABERTOS (4)", payload["systemMessage"])

    def test_hook_survives_a_broken_file(self):
        self.write("diario/convites.json", "{broken")
        cv = self.load("convites")
        with mock.patch.object(sys, "argv", ["convites.py", "--hook"]):
            _, out = run_main(cv.main)
        self.assertEqual(out, "")

    def test_marking_an_invite_done(self):
        self.write("diario/convites.json", json.dumps(self.invites()))
        cv = self.load("convites")
        with mock.patch.object(sys, "argv", ["convites.py", "feito", "late"]):
            _, out = run_main(cv.main)
        self.assertIn("1 convite(s) marcados como feito", out)
        data = json.loads((self.ws / "diario/convites.json").read_text(encoding="utf-8"))
        late = next(c for c in data["convites"] if c["empresa"] == "Late Co")
        self.assertEqual((late["status"], late["atualizado"]), ("feito", TODAY))

    def test_listing_without_a_file_says_zero(self):
        cv = self.load("convites")
        with mock.patch.object(sys, "argv", ["convites.py"]):
            _, out = run_main(cv.main)
        self.assertIn("Convites abertos: 0", out)


class TestFunil(WorkspaceCase):
    def test_summary_reads_an_upstream_tracker_with_the_url_in_source(self):
        rows = [
            "2026-05-01,Acme,,Desenvolvedor Pleno,,portal,applied,,80,score 80,cv.pdf,,https://acme.gupy.io/jobs/1,",
            "2026-05-02,Globex,,Support Engineer,,portal,interview,,70,score 70 entrevista marcada,cv.pdf,c.pdf,https://boards.greenhouse.io/g/1,",
            "2026-05-03,Initech,,Desenvolvedor Sênior,,portal,no_response,,60,,cv.pdf,,https://initech.example/1,",
            "2026-06-10,Draft Co,,Dev,,portal,drafted,,90,score 90,cv.pdf,,https://draft.example/1,",
        ]
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n" + "\n".join(rows) + "\n")
        funil = self.load("funil")
        _, out = run_main(funil.main)
        self.assertIn("Tracker: 4 linhas | enviadas 3 | paradas esperando humano 1", out)
        self.assertIn("Retorno de qualquer tipo: 1 (33%)", out)  # no_response is not a return
        self.assertIn("gupy", out)
        self.assertIn("greenhouse", out)

    def test_pending_and_followup_views(self):
        rows = ["2026-06-01,Quiet Co,,Dev,,,applied,,,sem retorno,cv.pdf,,https://quiet.example/1,",
                "2026-06-14,Fresh Co,,Dev,,,applied,,,,cv.pdf,,https://fresh.example/1,",
                "2026-06-10,Blocked Co,,Dev,,,blocked_portal,,,score 85,cv.pdf,,https://blocked.example/1,"]
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n" + "\n".join(rows) + "\n")
        funil = self.load("funil")
        with mock.patch.object(sys, "argv", ["funil.py", "--followup"]):
            _, out = run_main(funil.main)
        self.assertIn("Quiet Co", out)
        self.assertNotIn("Fresh Co", out)
        with mock.patch.object(sys, "argv", ["funil.py", "--pendentes"]):
            _, out = run_main(funil.main)
        self.assertIn("Blocked Co", out)
        self.assertIn("https://blocked.example/1", out)

    def test_no_tracker_is_explained(self):
        funil = self.load("funil")
        _, out = run_main(funil.main)
        self.assertIn("job_search_tracker.csv ainda não existe", out)

    def test_type_table_lists_every_configured_kind(self):
        rows = ["2026-05-01,DataCo,,Analista de Dados,,,applied,,,,cv.pdf,,https://d.example/1,",
                "2026-05-02,Tagged,,Analista,,,applied,,,[batalhao:dados-ptbr] ok,cv.pdf,,https://t.example/1,",
                "2026-05-03,DevCo,,Desenvolvedor,,,applied,,,,cv.pdf,,https://v.example/1,"]
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n" + "\n".join(rows) + "\n")
        self.config(kinds={"dados": {"title_regex": "dados"}, "design": {"title_regex": "design"}, "dev": {"title_regex": ""}},
                    sectors={"dados-ptbr": {"kind": "dados", "language": "pt"}})
        funil = self.load("funil")
        self.assertEqual(funil.tipo("Analista", "[batalhao:dados-ptbr] x"), "dados")  # the sector in the notes wins
        _, out = run_main(funil.main)
        table = out.split("\nTipo", 1)[1].split("\n\n", 1)[0]
        self.assertRegex(table, r"dados\s+2\b")
        self.assertRegex(table, r"design\s+0\b")  # listed even without applications
        self.assertRegex(table, r"dev\s+1\b")
        self.assertNotIn("suporte", table)


class TestEmails(WorkspaceCase):
    def seed(self):
        jobs = {
            "a": {"title": "Desenvolvedor Pleno", "company": "Acme", "url": "https://acme.gupy.io/jobs/1", "first_seen": TODAY,
                  "status": "ranked", "rank_score": 70},
            "b": {"title": "Desenvolvedor Júnior", "company": "Below", "url": "https://below.gupy.io/jobs/2", "first_seen": TODAY,
                  "status": "ranked", "rank_score": 60},
            "c": {"title": "Support Engineer", "company": "Globex", "url": "https://globex.example/3", "first_seen": TODAY,
                  "status": "held", "notes": "confirmar modo"},
        }
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": jobs}))

    def test_email_vagas_uses_the_configured_minimum_and_recipient(self):
        self.seed()
        self.config(candidate={"notify_email": "candidato@mail.test"})
        ev = self.load("email_vagas")
        with mock.patch.object(sys, "argv", ["email_vagas.py", TODAY]):
            _, out = run_main(ev.main)
        self.assertIn("Assunto: [LINKS DE VAGAS PARA SE CANDIDATAR]", out)
        self.assertIn("Para: candidato@mail.test", out)
        html = (self.ws / f"rodadas/{TODAY}/email-vagas.html").read_text(encoding="utf-8")
        self.assertIn("Acme", html)
        self.assertNotIn("Below", html)
        self.assertIn("Globex", html)  # held jobs go to the "check first" section
        self.assertIn("CV_Dev_PT.pdf", html)

    def test_daily_emails_skip_jobs_the_battalion_would_not_send(self):
        jobs = {
            "ok": {"title": "Desenvolvedor Pleno", "company": "Acme", "url": "https://acme.gupy.io/jobs/1", "first_seen": TODAY,
                   "status": "ranked", "rank_score": 80, "posted": TODAY},
            "senior": {"title": "Desenvolvedor Sênior", "company": "SeniorCo", "url": "https://s.gupy.io/jobs/2",
                       "first_seen": TODAY, "status": "ranked", "rank_score": 90},
            "gate": {"title": "Desenvolvedor Backend", "company": "GateCo", "url": "https://g.gupy.io/jobs/3", "first_seen": TODAY,
                     "status": "ranked", "rank_score": 88, "education_gate": "FAIL"},
            "old": {"title": "Desenvolvedor Node", "company": "OldCo", "url": "https://o.gupy.io/jobs/4", "first_seen": TODAY,
                    "status": "ranked", "rank_score": 85, "posted": "2026-01-01"},
        }
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": jobs}))
        self.config(candidate={"notify_email": "candidato@mail.test"})
        for name in ("email_vagas", "email_diario"):
            mod = self.load(name)
            with mock.patch.object(sys, "argv", [f"{name}.py", TODAY]):
                run_main(mod.main)
            html = (self.ws / f"rodadas/{TODAY}/{name.replace('_', '-')}.html").read_text(encoding="utf-8")
            self.assertIn("Acme", html, name)
            for skipped in ("SeniorCo", "GateCo", "OldCo"):
                self.assertNotIn(skipped, html, f"{name} recommended {skipped}")

    def test_email_vagas_stops_without_a_recipient(self):
        self.seed()
        ev = self.load("email_vagas")
        with mock.patch.object(sys, "argv", ["email_vagas.py", TODAY]):
            with self.assertRaises(SystemExit) as ctx:
                run_main(ev.main)
        self.assertIn("candidate.notify_email", str(ctx.exception))

    def test_marking_links_does_not_need_a_recipient(self):
        self.seed()
        ev = self.load("email_vagas")
        with mock.patch.object(sys, "argv", ["email_vagas.py", TODAY, "--marcar"]):
            _, out = run_main(ev.main)
        self.assertIn("2 links marcados", out)
        sent = json.loads((self.ws / "diario/email-links.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(sent), ["https://acme.gupy.io/jobs/1", "https://globex.example/3"])

    def test_daily_email_groups_by_category_without_internship_config(self):
        self.seed()
        self.config(candidate={"notify_email": "candidato@mail.test"})
        ed = self.load("email_diario")
        with mock.patch.object(sys, "argv", ["email_diario.py", TODAY]):
            _, out = run_main(ed.main)
        self.assertIn("Para: candidato@mail.test", out)
        html = (self.ws / f"rodadas/{TODAY}/email-diario.html").read_text(encoding="utf-8")
        self.assertIn("Desenvolvimento", html)
        self.assertIn("Acme", html)
        self.assertNotIn("Estágios de", html)

    def test_daily_email_categories_come_from_kinds_and_the_quick_jobs_label(self):
        self.config(kinds={"dados": {"label": "Dados e BI", "title_regex": "dados"}, "dev": {"label": "Software", "title_regex": ""}},
                    sectors={"dados-ptbr": {"kind": "dados", "language": "pt"}},
                    email={"quick_jobs_label": "Bicos"}, gmail={"labels": {"daily_links": "MEUS LINKS"}})
        ed = self.load("email_diario")
        self.assertEqual(ed.categorias(), ("Dados e BI", "Software", "Bicos", "Estágios"))
        self.assertEqual(ed.TAG, "MEUS LINKS")
        self.assertEqual(ed.categoria_vaga({"title": "Analista de Dados"}), "Dados e BI")
        self.assertEqual(ed.categoria_vaga({"title": "Desenvolvedor"}), "Software")
        self.assertEqual(ed.categoria_vaga({"title": "Auxiliar", "tipo": "rapida"}), "Bicos")
        row = {"role": "Analista", "notes": "[batalhao:dados-ptbr] ok"}
        self.assertEqual(ed.categoria_linha(row), "Dados e BI")
        self.assertEqual(ed.categoria_linha({"role": "Auxiliar", "notes": "[batalhao:rapidas] ok"}), "Bicos")
        self.assertEqual(ed.categoria_monitor({"trilha": "Dados e BI", "titulo": "x"}), "Dados e BI")  # old state, no tipo
        self.assertEqual(ed.categoria_monitor({"trilha": "Outra", "tipo": "zzz", "titulo": "Analista de Dados"}), "Dados e BI")
        for name in ("Desenvolvimento", "Suporte, sistemas", "Administrativo"):
            self.assertFalse([c for c in ed.categorias() if c.startswith(name)], name)

    def test_email_vagas_groups_new_jobs_by_kind_and_names_quick_jobs_from_config(self):
        jobs = {"a": {"title": "Desenvolvedor Pleno", "company": "Acme", "url": "https://acme.gupy.io/jobs/1", "first_seen": TODAY,
                      "status": "ranked", "rank_score": 80},
                "b": {"title": "Analista de Implantação", "company": "Impl", "url": "https://impl.gupy.io/jobs/2", "first_seen": TODAY,
                      "status": "ranked", "rank_score": 75}}
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": jobs}))
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + f"\n{TODAY},Quick,,Auxiliar,,,applied,,,[batalhao:rapidas] ok,cv.pdf,,https://q.example/1,\n")
        self.config(candidate={"notify_email": "candidato@mail.test"}, email={"quick_jobs_label": "Bicos"})
        ev = self.load("email_vagas")
        with mock.patch.object(sys, "argv", ["email_vagas.py", TODAY]):
            run_main(ev.main)
        html = (self.ws / f"rodadas/{TODAY}/email-vagas.html").read_text(encoding="utf-8")
        self.assertLess(html.index("Suporte, sistemas e implantacao"), html.index("Impl"))
        self.assertLess(html.index("Impl"), html.index("<b>Desenvolvimento</b>"))  # kinds order: suporte, then dev
        self.assertIn("5. Bicos (CV padrão)", html)

    def test_internship_categories_follow_the_configured_courses(self):
        self.write("config/estagios.json", json.dumps({
            "cursos": {"Engenharia de Software": {}, "Design": {}}, "modos": ["remote"], "dias": 21,
            "segmentos": {"estagio-sw": {"curso": "Engenharia de Software", "titulo": "desenvolv|software", "queries": ["estágio dev"]},
                          "estagio-ds": {"curso": "Design", "titulo": "design|ux", "queries": ["estágio design"]}}}))
        ed = self.load("email_diario")
        self.assertEqual(ed.categoria_estagio("Estágio em Desenvolvimento"), "Estágios de Engenharia de Software")
        self.assertEqual(ed.categoria_estagio("Estágio UX"), "Estágios de Design")
        self.assertEqual(ed.categoria_estagio("Estágio qualquer", "Design e outros"), "Estágios de Design")
        self.assertEqual(ed.categoria_estagio("Estágio de marketing"), "Estágios")
        self.assertIn("Estágios de Design", ed.categorias())

    def test_internship_config_falls_back_to_the_example_and_explains(self):
        es = self.load("estagios")
        with self.assertRaises(SystemExit) as ctx:
            es.config()
        self.assertIn("config/estagios.example.json", str(ctx.exception))
        self.assertEqual(es.cursos(), [])
        self.write("config/estagios.example.json", json.dumps({"cursos": {"Curso X": {}}, "modos": ["remote"], "dias": 7, "segmentos": {}}))
        es = self.load("estagios")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            cfg = es.config()
        self.assertEqual(list(cfg["cursos"]), ["Curso X"])
        self.assertIn("cp config/estagios.example.json config/estagios.json", err.getvalue())
        self.write("config/estagios.json", json.dumps({"cursos": {"Curso Y": {}}, "modos": [], "dias": 1, "segmentos": {}}))
        es = self.load("estagios")
        self.assertEqual(es.cursos(), ["Curso Y"])

    def test_internship_email_names_the_course_of_each_job(self):
        self.write("config/estagios.json", json.dumps({
            "cursos": {"Curso X": {}}, "modos": ["remote"], "dias": 7,
            "segmentos": {"estagio-x": {"curso": "Curso X", "titulo": "x", "queries": []}}}))
        jobs = {"i": {"title": "Estágio X", "company": "Intern Co", "url": "https://i.example/1", "first_seen": TODAY, "status": "ranked",
                      "rank_score": 66, "tipo": "estagio", "curso": "Curso X"},
                "j": {"title": "Estágio Z", "company": "Low Co", "url": "https://j.example/1", "first_seen": TODAY, "status": "ranked",
                      "rank_score": 64, "tipo": "estagio", "curso": "Curso X"}}
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": jobs}))
        self.config(candidate={"notify_email": "candidato@mail.test"}, ranking={"internship_min_score": 65})
        es = self.load("estagios")
        _, out = run_main(es.main, ["email", TODAY])
        self.assertIn("Para: candidato@mail.test", out)
        html = (self.ws / f"rodadas/{TODAY}/email-estagios.html").read_text(encoding="utf-8")
        self.assertIn("Curso X", html)
        self.assertIn("Intern Co", html)
        self.assertNotIn("Low Co", html)


class TestCarreirasAndMonitor(WorkspaceCase):
    def test_carreiras_fails_helpfully_without_the_catalog(self):
        cr = self.load("carreiras")
        with mock.patch.object(sys, "argv", ["carreiras.py"]):
            with self.assertRaises(SystemExit) as ctx:
                cr.main()
        self.assertIn("config/carreiras.json", str(ctx.exception))

    def test_carreiras_title_filters_follow_the_senior_setting(self):
        cr = self.load("carreiras")
        want, drop = cr.filtros()
        self.assertTrue(want.search("Desenvolvedor Full Stack"))
        self.assertTrue(drop.search("Desenvolvedor Sênior"))
        self.assertTrue(drop.search("Estágio em suporte"))
        self.config(gates={"senior_titles_are_fail": False})
        cr = self.load("carreiras")
        self.assertIsNone(cr.filtros()[1].search("Desenvolvedor Sênior"))

    def test_carreiras_filters_can_be_replaced_in_config(self):
        self.config(filters={"carreiras_include_regex": "designer", "carreiras_exclude_regex": "freela"})
        cr = self.load("carreiras")
        want, drop = cr.filtros()
        self.assertTrue(want.search("Product Designer"))  # the include regex replaces the default
        self.assertIsNone(want.search("Desenvolvedor"))
        self.assertTrue(drop.search("Designer freela"))  # the exclude regex adds to the base list
        self.assertTrue(drop.search("Design intern"))

    def test_carreiras_defaults_come_from_kinds_and_gates_without_stack_exclusions(self):
        cr = self.load("carreiras")
        want, drop = cr.filtros()
        for title in ("Desenvolvedor PHP", ".NET Developer", "Android Developer", "Engenheiro de Software Go",
                      "Analista de Implantação", "Backend Engineer", "Desenvolvedor Salesforce"):
            with self.subTest(title=title):
                self.assertTrue(want.search(title))
                self.assertIsNone(drop.search(title))  # no stack is excluded by default
        for title in ("Estágio em TI", "Jovem Aprendiz", "Executivo de Vendas", "Analista de Suporte N1", "Gerente de Projetos",
                      "Desenvolvedor Sênior"):
            with self.subTest(title=title):
                self.assertTrue(drop.search(title))
        self.assertIsNone(want.search("Auxiliar de Limpeza"))
        for stack in ("php", "golang", "kotlin", "flutter", "delphi", "salesforce", "power ?bi", "devops", "abap"):
            self.assertNotIn(stack, cr.FORA_BASE)
        self.config(filters={"carreiras_exclude_regex": "\\.net|\\bphp\\b"},
                    kinds={"dados": {"title_regex": "dados"}, "dev": {"title_regex": ""}},
                    gates={"excluded_title_regex": ""})
        cr = self.load("carreiras")
        want, drop = cr.filtros()
        self.assertTrue(drop.search("Desenvolvedor PHP"))
        self.assertTrue(drop.search("Estágio em TI"))
        self.assertIsNone(drop.search("Analista de Suporte N1"))  # excluded_title_regex emptied
        self.assertTrue(want.search("Analista de Dados"))  # a custom kind joins the default include
        self.assertIsNone(want.search("Analista de Implantação"))  # the suporte kind is gone

    def job(self, **over):
        base = {"url": "https://x.example/1", "data": TODAY, "titulo": "Desenvolvedor Full Stack", "modo": "remote",
                "paises": ["br"], "regioes": [], "local": "", "texto": ""}
        base.update(over)
        return base

    def test_monitor_default_tracks_follow_the_kinds(self):
        mv = self.load("monitor_vagas")
        tracks = mv.trilhas()
        self.assertEqual(list(tracks), ["Suporte, sistemas e implantacao", "Desenvolvimento", "Estágios"])
        self.assertEqual([t["tipo"] for t in tracks.values()], ["suporte", "dev", "estagio"])
        self.assertEqual(tracks["Desenvolvimento"]["titulo"], "")  # fallback kind: the classifier decides
        self.assertIn(("suporte", "remote", "BR"), tracks["Suporte, sistemas e implantacao"]["freehire"])
        self.assertIn(("implantacao", "hybrid"), tracks["Suporte, sistemas e implantacao"]["gupy"])
        self.assertIn(("desenvolvimento", "remote", "BR"), tracks["Desenvolvimento"]["freehire"])
        source = (SCRIPTS / "monitor_vagas.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"[0-9]\s?x\s?[0-9]")  # no hard-coded work-schedule rules
        self.config(kinds={"dados": {"label": "Dados e BI", "title_regex": "dados"}, "design": {"label": "Design", "title_regex": ""}},
                    geography={"remote_must_reach": "portugal"})
        mv = self.load("monitor_vagas")
        tracks = mv.trilhas()
        self.assertEqual(list(tracks), ["Dados e BI", "Design", "Estágios"])
        self.assertIn(("dados", "remote", "PT"), tracks["Dados e BI"]["freehire"])
        job = self.job(titulo="Analista de Dados", paises=[], regioes=["global"])
        self.assertTrue(mv.serve(job, "Dados e BI", tracks["Dados e BI"], TODAY))
        self.assertFalse(mv.serve(job, "Design", tracks["Design"], TODAY))  # classified as dados, not design
        self.assertTrue(mv.serve(self.job(titulo="UX Designer", paises=[], regioes=["global"]), "Design", tracks["Design"], TODAY))

    def test_monitor_custom_track_keys(self):
        self.config(monitor={"trilhas": {"Rapidas": {"tipo": "rapida", "titulo": "auxiliar|assistente", "modos": ["remote"],
                                                      "excluir_texto": "\\bcnh\\b", "excluir": "noturno",
                                                      "freehire": [["assistente", "remote"]], "gupy": []}}})
        mv = self.load("monitor_vagas")
        track = mv.trilhas()["Rapidas"]
        self.assertEqual(track["freehire"], [("assistente", "remote", None)])
        self.assertTrue(mv.serve(self.job(titulo="Assistente Administrativo"), "Rapidas", track, TODAY))
        self.assertFalse(mv.serve(self.job(titulo="Assistente Administrativo", texto="Exige CNH B"), "Rapidas", track, TODAY))
        self.assertFalse(mv.serve(self.job(titulo="Assistente Administrativo", modo="hybrid", local="Osasco"), "Rapidas", track, TODAY))
        self.assertFalse(mv.serve(self.job(titulo="Auxiliar noturno"), "Rapidas", track, TODAY))
        self.assertTrue(mv.serve(self.job(titulo="Auxiliar (banco de talentos)"), "Rapidas", track, TODAY))  # excluir replaced the generic list
        self.assertFalse(mv.serve(self.job(titulo="Assistente de Televendas"), "Rapidas", track, TODAY))  # gates.excluded_title_regex
        self.config(monitor={"trilhas": {"Dev": {"titulo": "desenvolv"}}})
        mv = self.load("monitor_vagas")
        self.assertEqual(mv.trilhas()["Dev"]["tipo"], "dev")  # no tipo: inferred from the name

    def test_monitor_serve_rules(self):
        mv = self.load("monitor_vagas")
        trilha = mv.trilhas()["Desenvolvimento"]
        self.assertTrue(mv.serve(self.job(), "t", trilha, TODAY))
        self.assertFalse(mv.serve(self.job(titulo="Analista de Suporte"), "t", trilha, TODAY))  # belongs to the suporte kind
        self.assertTrue(mv.serve(self.job(titulo="Analista de Suporte"), "t", mv.trilhas()["Suporte, sistemas e implantacao"], TODAY))
        self.assertFalse(mv.serve(self.job(titulo="Desenvolvedor PcD (vaga exclusiva para PcD)"), "t", trilha, TODAY))
        self.assertFalse(mv.serve(self.job(titulo="Desenvolvedor Sênior"), "t", trilha, TODAY))
        self.assertFalse(mv.serve(self.job(paises=["us"]), "t", trilha, TODAY))
        self.assertTrue(mv.serve(self.job(paises=[], regioes=["latam"]), "t", trilha, TODAY))
        self.assertFalse(mv.serve(self.job(data="2026-01-01"), "t", trilha, TODAY))
        self.assertFalse(mv.serve(self.job(url="https://br.indeed.com/1"), "t", trilha, TODAY))
        self.assertTrue(mv.serve(self.job(modo="hybrid", local="Osasco SP"), "t", trilha, TODAY))
        self.assertFalse(mv.serve(self.job(modo="hybrid", local="Curitiba PR"), "t", trilha, TODAY))

    def test_monitor_tracks_can_be_replaced_in_config(self):
        self.config(monitor={"trilhas": {"Dados": {"tipo": "dev", "titulo": "data|dados",
                                                    "freehire": [["data analyst", "remote", "BR"]], "gupy": [["dados", "remote"]]}}})
        mv = self.load("monitor_vagas")
        tracks = mv.trilhas()
        self.assertEqual(list(tracks), ["Dados"])
        self.assertEqual(tracks["Dados"]["freehire"], [("data analyst", "remote", "BR")])
        self.assertEqual(tracks["Dados"]["gupy"], [("dados", "remote")])


class TestOtherScripts(WorkspaceCase):
    def test_pasta_vaga_builds_the_folder_for_a_tracker_row(self):
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n2026-06-10,Acme Ltda,,Dev Pleno,,portal,blocked_portal,,,"
                   "score 85 Inglês no anúncio: 'fluente',cv/champions/CV_Dev_PT.pdf,,https://acme.example/jobs/1,\n")
        self.write("cv/champions/CV_Dev_PT.pdf", "%PDF-1.4 fake")
        env = dict(os.environ, PLUS_WORKSPACE=str(self.ws))
        result = subprocess.run([sys.executable, str(SCRIPTS / "pasta_vaga.py"), "tracker", "https://acme.example/jobs/1"],
                                env=env, capture_output=True, text=True, cwd=str(self.ws))
        self.assertEqual(result.returncode, 0, result.stderr)
        folder = self.ws / "output/candidaturas/2026-06-10/acme-ltda_dev-pleno"
        text = (folder / "LEIAME.md").read_text(encoding="utf-8")
        self.assertIn("https://acme.example/jobs/1", text)
        self.assertIn("**Rank:** 85", text)
        self.assertIn("fluente", text)
        self.assertTrue((folder / "CV_Dev_PT.pdf").is_file())
        self.assertIn("**Idioma no anúncio:** 'fluente'", text)  # old "Inglês no anúncio" notes still parse
        result = subprocess.run([sys.executable, str(SCRIPTS / "pasta_vaga.py"), "tracker", "--pendentes"],
                                env=env, capture_output=True, text=True, cwd=str(self.ws))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pasta_vaga_language_flag_and_its_old_alias(self):
        env = dict(os.environ, PLUS_WORKSPACE=str(self.ws))
        for flag in ("--idioma", "--ingles"):
            with self.subTest(flag=flag):
                result = subprocess.run([sys.executable, str(SCRIPTS / "pasta_vaga.py"), "criar", "--data", TODAY, "--empresa", "Acme",
                                         "--cargo", "Dev", "--url", "https://a.example/1", flag, "C1 " + flag],
                                        env=env, capture_output=True, text=True, cwd=str(self.ws))
                self.assertEqual(result.returncode, 0, result.stderr)
                text = (self.ws / f"output/candidaturas/{TODAY}/acme_dev/LEIAME.md").read_text(encoding="utf-8")
                self.assertIn("**Idioma no anúncio:** C1 " + flag, text)

    def test_reminder_helpers(self):
        lv = self.load("lembrete_vagas")
        self.assertEqual(lv.falta("o portal do formulário está com defeito"), "formulário do portal com defeito (tentar de novo)")
        self.assertEqual(lv.falta("o site exige login para continuar"), "login ou cadastro no portal")
        self.assertEqual(lv.nota("Score final 87, ok"), 87)
        self.assertEqual(lv.falta("x | Falta o candidato: responder a pergunta de salário. Depois envia"), "responder a pergunta de salário")
        self.assertEqual(lv.falta("travou no Turnstile"), "só o CAPTCHA")
        self.assertEqual(lv.falta("nada de especial"), "abrir o link e terminar")
        self.assertEqual(lv.prazo("prazo 20/06", dt.date(2026, 6, 15)), dt.date(2026, 6, 20))
        self.assertIsNone(lv.prazo("sem data", dt.date(2026, 6, 15)))

    def test_reminder_html_lists_pending_high_score_rows(self):
        self.write("job_search_tracker.csv", UPSTREAM_HEADER + "\n2026-06-10,Acme,,Dev,,portal,awaiting_user,,,score 85 captcha,cv.pdf,,https://acme.example/1,\n"
                   "2026-06-10,Meh,,Dev,,portal,awaiting_user,,,score 60,cv.pdf,,https://meh.example/1,\n")
        self.config(candidate={"first_name": "Alex"})
        lv = self.load("lembrete_vagas")
        with mock.patch.object(sys, "argv", ["lembrete_vagas.py"]):
            _, out = run_main(lv.main)
        self.assertIn("Lembrete diário de vagas", out.splitlines()[0])
        html = (self.ws / f"rodadas/{TODAY}/lembrete-8h.html").read_text(encoding="utf-8")
        self.assertIn("Bom dia, Alex", html)
        self.assertIn("Acme", html)
        self.assertNotIn("Meh", html)

    def test_reminder_shell_script_requires_the_configured_recipient(self):
        text = (SCRIPTS / "lembrete_8h.sh").read_text(encoding="utf-8")
        self.assertIn("command -v claude", text)
        self.assertIn("plus_config.py email", text)  # strict: refuses an empty or example recipient
        self.assertIn('--tools "Read,ToolSearch"', text)
        self.assertNotIn("@", re.sub(r"[\w.-]+@[\w.-]*example\.com", "", text.replace("@playwright", "")))


class TestSpecialSessionsAndProfile(WorkspaceCase):
    def test_special_sessions_are_accepted_next_to_the_sector_ids(self):
        b = self.load("batalhao")
        self.assertEqual(b.SESSOES_ESPECIAIS, ("rapidas", "retomada", "freela", "diario", "linkedin-c1"))
        for agent in ("rapidas", "retomada", "freela", "dev-ptbr", "x4-dev-ptbr", "estagio-cc-dev"):
            with self.subTest(agent=agent):
                self.assertTrue(b.agente_conhecido(agent))
        self.assertFalse(b.agente_conhecido("dev-ptbt"))
        for agent in ("rapidas", "retomada", "freela"):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code, out = run_main(b.cmd_claim, agent, f"Co {agent}", "Auxiliar", f"https://{agent}.example/1")
                run_main(b.cmd_record, agent, f"Co {agent}", "Auxiliar", f"https://{agent}.example/1", "applied", "cv.pdf", "ok")
            self.assertEqual((code, out.strip()), (0, "OK"))
            self.assertEqual(err.getvalue(), "")  # no typo warning for a special session
        notes = [r["notes"] for r in self.rows()]
        self.assertEqual(notes, ["[batalhao:rapidas] ok", "[batalhao:retomada] ok", "[batalhao:freela] ok"])

    def test_unknown_agent_only_warns_on_stderr(self):
        b = self.load("batalhao")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, out = run_main(b.cmd_claim, "dev-ptbt", "Acme", "Dev", "https://acme.example/1")
        self.assertEqual((code, out.strip()), (0, "OK"))
        self.assertIn("confira a grafia", err.getvalue())

    def test_configured_sector_ids_are_known_agents(self):
        self.config(sectors={"meu-setor": {"kind": "dev", "language": "pt"}})
        b = self.load("batalhao")
        self.assertTrue(b.agente_conhecido("meu-setor"))
        self.assertFalse(b.agente_conhecido("dev-ptbr"))

    def test_master_profile_is_copied_without_caches_or_locks(self):
        b = self.load("batalhao")
        master = self.ws / "output/private/chromium-profile"
        (master / "Default").mkdir(parents=True)
        (master / "Default/Cookies").write_text("cookies", encoding="utf-8")
        (master / "Default/Cache").mkdir()
        (master / "Default/Cache/blob").write_text("junk", encoding="utf-8")
        (master / "GPUCache").mkdir()
        (master / "SingletonLock").symlink_to("host-123")
        for rsync in (True, False):
            profile = self.ws / f"output/private/profiles/batalhao-{'a' if rsync else 'b'}"
            if rsync and not shutil.which("rsync"):
                continue
            with self.subTest(rsync=rsync):
                if rsync:
                    b.copiar_perfil_mestre(master, profile)
                else:
                    with mock.patch.object(b.subprocess, "run", side_effect=FileNotFoundError("rsync")):
                        b.copiar_perfil_mestre(master, profile)
                self.assertEqual((profile / "Default/Cookies").read_text(encoding="utf-8"), "cookies")
                self.assertFalse((profile / "Default/Cache").exists() and any((profile / "Default/Cache").iterdir()))
                self.assertFalse((profile / "GPUCache").exists())
                self.assertFalse(os.path.lexists(profile / "SingletonLock"))
        self.assertTrue((master / "SingletonLock").is_symlink())  # the master is never touched

    def isolated_home(self):
        home = self.ws / "home"
        home.mkdir(exist_ok=True)
        patcher = mock.patch.dict(os.environ, {"HOME": str(home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        for var in ("PLAYWRIGHT_CLI_JS", "PLAYWRIGHT_CHROMIUM_EXECUTABLE"):
            os.environ.pop(var, None)
        return home

    def test_browser_open_without_chromium_says_how_to_install_it(self):
        self.isolated_home()
        b = self.load("batalhao")
        code, out = run_main(b.cmd_browser_open, "freela")
        self.assertEqual(code, 1)
        self.assertIn("npx playwright install chromium", out)

    def test_browser_open_points_to_the_login_command_when_there_is_no_master_profile(self):
        home = self.isolated_home()
        fake = self.ws / "chrome"
        fake.write_text("#!/bin/sh\n", encoding="utf-8")
        os.environ["PLAYWRIGHT_CHROMIUM_EXECUTABLE"] = str(fake)
        cli = self.ws / "playwright-cli.js"
        cli.write_text("process.exit(1)", encoding="utf-8")  # the fake CLI always fails, so nothing real is launched
        os.environ["PLAYWRIGHT_CLI_JS"] = str(cli)
        b = self.load("batalhao")
        with mock.patch.object(b, "browser", return_value=subprocess.CompletedProcess([], 1, "", "no session")):
            code, out = run_main(b.cmd_browser_open, "freela")
        self.assertEqual(code, 1)  # the (fake) open failed, but the guidance came first
        self.assertIn("application-session.py login", out)
        self.assertTrue(home.is_dir())

    def test_session_script_status_and_resume_guidance(self):
        self.isolated_home()
        env = dict(os.environ, PLUS_WORKSPACE=str(self.ws))
        status = subprocess.run([sys.executable, str(SCRIPTS / "application-session.py"), "status"], env=env,
                                capture_output=True, text=True, cwd=str(self.ws))
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("Navegador vivo disponível: False", status.stdout)
        self.assertIn("Perfil mestre existe: False", status.stdout)
        resume = subprocess.run([sys.executable, str(SCRIPTS / "application-session.py"), "resume"], env=env,
                                capture_output=True, text=True, cwd=str(self.ws))
        self.assertNotEqual(resume.returncode, 0)
        self.assertIn("application-session.py login", resume.stderr)
        private = self.ws / "output/private"
        self.assertEqual(oct(private.stat().st_mode & 0o777), "0o700")

    def test_session_script_documents_the_first_login(self):
        text = (SCRIPTS / "application-session.py").read_text(encoding="utf-8")
        for command in ("npx @playwright/cli --help", "npx playwright install chromium", "application-session.py login",
                        "batalhao.py painel", "application-session.py save", "application-browser.py close"):
            self.assertIn(command, text)
        self.assertIn("output/private/chromium-profile", text)


class TestSharedConfigFiles(WorkspaceCase):
    """The scripts against the real catalog and the real internship example shipped in config/."""

    def use_real(self, name, as_name=None):
        (self.ws / "config").mkdir(exist_ok=True)
        shutil.copy(REPO / "config" / name, self.ws / "config" / (as_name or name))

    def test_email_subject_tags_match_the_skills(self):
        ev, es = self.load("email_vagas"), self.load("estagios")
        self.assertEqual(ev.TAG, "LINKS DE VAGAS PARA SE CANDIDATAR")
        self.assertEqual(es.TAG, "LINKS DE ESTÁGIOS PARA SE CANDIDATAR")
        self.assertEqual(self.load("email_diario").TAG, ev.TAG)

    def test_real_internship_example_is_valid_for_the_scripts(self):
        self.use_real("estagios.example.json")
        es = self.load("estagios")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            cfg = es.config()
        self.assertIn("cp config/estagios.example.json config/estagios.json", err.getvalue())
        courses = list(cfg.get("cursos") or {})
        self.assertGreaterEqual(len(courses), 1)
        self.assertEqual(es.cursos(), [])  # optional reads never fall back to the example (no fake categories in e-mails)
        for key in ("modos", "dias", "segmentos", "cidade", "excluir_titulo_regex"):
            self.assertIn(key, cfg)
        sector_ids = self.load("plus_config").sector_ids()
        for seg, item in cfg["segmentos"].items():
            with self.subTest(segment=seg):
                self.assertTrue(seg.startswith("estagio-"))
                self.assertIn(item["curso"], courses)
                self.assertTrue(item["queries"])
                re.compile(item["titulo"], re.I)
                self.assertIn(item["navegador"], sector_ids)
        for course, item in cfg["cursos"].items():
            self.assertTrue(item["marcador_gmail"].startswith("Estagios/"), course)  # a label NAME, never an id
        self.use_real("estagios.example.json", "estagios.json")  # once the user copies it, courses become categories
        ed = self.load("email_diario")
        self.assertEqual(ed.categoria_estagio("Estágio em Desenvolvimento"), "Estágios de " + courses[0])

    def test_internship_default_exclusion_is_generic(self):
        es = self.load("estagios")
        fora = es.fora_titulo()
        for title in ("Jovem Aprendiz", "Estágio Ensino Médio", "Estágio Pós-graduação", "Estágio (banco de talentos)",
                      "Estágio exclusivo para PcD", "Programa Trainee"):
            with self.subTest(title=title):
                self.assertTrue(fora.search(title))
        for title in ("Estágio em Direito", "Estágio em Enfermagem", "Estágio Comercial", "Estágio em Marketing"):
            with self.subTest(title=title):
                self.assertIsNone(fora.search(title))  # areas are the user's choice, not a code default
        self.assertNotIn("direito", es.FORA_BASE)
        self.write("config/estagios.json", json.dumps({"cursos": {}, "excluir_titulo_regex": "direito|jur[ií]dic"}))
        es = self.load("estagios")
        self.assertTrue(es.fora_titulo().search("Estágio Jurídico"))
        self.assertTrue(es.fora_titulo().search("Jovem Aprendiz"))  # the user's list adds to the generic one
        self.assertEqual(es.TAG, "LINKS DE ESTÁGIOS PARA SE CANDIDATAR")

    def test_internship_pool_filters_and_splits_by_segment(self):
        example = json.loads((REPO / "config" / "estagios.example.json").read_text(encoding="utf-8"))
        example["excluir_titulo_regex"] = "direito"  # areas outside the courses are excluded by the user's own regex
        self.write("config/estagios.json", json.dumps(example))
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": {"s": {"url": "https://seen.example/1", "title": "x", "company": "y"}}}))
        results = [
            {"id": "1", "title": "Estágio em Desenvolvimento de Software", "company": "Acme", "url": "https://acme.example/1?utm_source=x",
             "work_mode": "remote", "location": "Brasil", "date": "2026-06-14"},
            {"id": "2", "title": "Estágio em Direito", "company": "Law Co", "url": "https://law.example/2", "work_mode": "remote", "date": "2026-06-14"},
            {"id": "3", "title": "Estágio Desenvolvedor", "company": "Far Co", "url": "https://far.example/3", "work_mode": "hybrid",
             "location": "Curitiba, PR", "date": "2026-06-14"},
            {"id": "4", "title": "Analista de Dados", "company": "Data Co", "url": "https://data.example/4", "work_mode": "remote", "date": "2026-06-14"},
            {"id": "5", "title": "Estágio em TI", "company": "Indeed Co", "url": "https://br.indeed.com/5", "work_mode": "remote", "date": "2026-06-14"},
            {"id": "6", "title": "Estágio Financeiro", "company": "Fin Co", "url": "https://fin.example/6", "work_mode": "remote", "date": "2026-06-13"},
            {"id": "7", "title": "Estágio em TI", "company": "Near Co", "url": "https://near.example/7", "work_mode": "hybrid",
             "location": "São Paulo, SP", "date": "2026-06-12"},
            {"id": "8", "title": "Estágio de Suporte", "company": "Seen Co", "url": "https://seen.example/1", "work_mode": "remote", "date": "2026-06-12"},
        ]
        es = self.load("estagios")
        fake = subprocess.CompletedProcess([], 0, json.dumps({"results": results}), "")
        with mock.patch.object(es.subprocess, "run", return_value=fake) as run, mock.patch("time.sleep"):
            _, out = run_main(es.cmd_pool)
        command = run.call_args_list[0].args[0]
        self.assertEqual(command[command.index("--country") + 1], "BR")  # from geography.remote_must_reach
        summary = json.loads(out.strip().splitlines()[-1].split(" {", 1)[0])
        self.assertEqual((summary["nao_estagio"], summary["fora"], summary["local"], summary["vistas"]), (1, 2, 1, 1))
        pool = json.loads((self.ws / f"output/intern-apply/{TODAY}/pool.json").read_text(encoding="utf-8"))
        self.assertEqual([j["empresa"] for j in pool["estagio-cc-dev"]], ["Acme"])
        self.assertEqual(pool["estagio-cc-dev"][0]["url"], "https://acme.example/1")
        self.assertEqual([j["empresa"] for j in pool["estagio-cc-ti"]], ["Near Co"])
        self.assertEqual([j["empresa"] for j in pool["estagio-eco-financas"]], ["Fin Co"])

    def test_internship_join_adds_the_course_of_the_segment(self):
        self.use_real("estagios.example.json", "estagios.json")
        self.write("job_scraper/seen_jobs.json", json.dumps({"seen": {}}))
        self.write(f"output/batalhao/estagio-cc-dev/avaliadas-{TODAY}.json", json.dumps(
            {"k1": {"title": "Estágio Dev", "company": "Acme", "url": "https://acme.example/1", "status": "ranked", "rank_score": 70}}))
        es = self.load("estagios")
        _, out = run_main(es.cmd_juntar, TODAY)
        self.assertIn("1 estágios novos", out)
        entry = json.loads((self.ws / "job_scraper/seen_jobs.json").read_text(encoding="utf-8"))["seen"]["k1"]
        self.assertEqual((entry["tipo"], entry["segmento"], entry["curso"], entry["first_seen"]),
                         ("estagio", "estagio-cc-dev", es.cursos()[0], TODAY))

    def test_real_catalog_only_uses_sources_the_script_can_read(self):
        self.use_real("carreiras.json")
        cr = self.load("carreiras")
        companies = cr.carregar_lista()
        self.assertGreater(len(companies), 20)
        needs_slug = {"gupy", "inhire", "greenhouse", "lever", "solides", "totvs", "recrutai", "github"}
        for item in companies:
            with self.subTest(company=item.get("nome")):
                self.assertIn(item["ats"], set(cr.FONTES) | {"manual"})
                for key in ("nome", "tipo") + (("url",) if item["ats"] == "manual" else ("login",)):
                    self.assertIn(key, item)
                if item["ats"] in needs_slug:
                    self.assertTrue(item.get("slug"))

    def test_carreiras_run_lists_only_new_matching_jobs(self):
        self.use_real("carreiras.json")
        self.write("job_search_tracker.csv", SHORT_HEADER + "\n2026-06-01,Acme,Dev Sênior,https://known.example/job/3,applied,,,\n")
        cr = self.load("carreiras")
        jobs = [{"id": "1", "title": "Desenvolvedor Full Stack Pleno", "url": "https://x.example/job/1", "modo": "remoto"},
                {"id": "2", "title": "Desenvolvedor Sênior", "url": "https://x.example/job/2", "modo": "remoto"},
                {"id": "3", "title": "Analista de Suporte N2", "url": "https://known.example/job/3", "modo": "remoto"},
                {"id": "4", "title": "Auxiliar de Limpeza", "url": "https://x.example/job/4", "modo": ""}]
        def fake(entry):
            return [dict(j) for j in jobs]

        with mock.patch.dict(cr.FONTES, {name: fake for name in cr.FONTES}), mock.patch.object(cr.time, "sleep"), \
                mock.patch.object(sys, "argv", ["carreiras.py", "--json", "--empresa", "totvs"]):
            _, out = run_main(cr.main)
        found = json.loads(out)["vagas"]
        self.assertTrue(found)
        self.assertEqual({v["title"] for v in found}, {"Desenvolvedor Full Stack Pleno"})
        self.assertTrue(all(v["empresa"].lower().startswith("totvs") for v in found))
        self.assertEqual(list(json.loads((self.ws / "job_scraper/carreiras_seen.json").read_text(encoding="utf-8")))[0].split(":")[0], "totvs")
        with mock.patch.dict(cr.FONTES, {name: fake for name in cr.FONTES}), mock.patch.object(cr.time, "sleep"), \
                mock.patch.object(sys, "argv", ["carreiras.py", "--json", "--empresa", "totvs"]):
            _, out = run_main(cr.main)
        self.assertEqual(json.loads(out)["vagas"], [])  # second run: nothing is new


AGENT_TEMPLATE = REPO / "docs" / "templates" / "batalhao-agent.md.tmpl"


class TestAgentGenerator(WorkspaceCase):
    """`python3 scripts/plus_config.py agents [--write]`: one sector agent per configured sector, from the template."""

    def use_example(self):
        (self.ws / "config").mkdir(exist_ok=True)
        shutil.copy(REPO / "config" / "plus.example.json", self.ws / "config" / "plus.json")

    def agents(self, *args):
        pc = self.load("plus_config")
        code, out = run_main(pc.main, ["agents", *args])
        self.assertEqual(code, 0, out)
        return out

    def test_dry_run_lists_what_would_change_and_writes_nothing(self):
        self.use_example()
        out = self.agents()
        for name in ("batalhao-dev-ptbr", "batalhao-dev-en", "batalhao-suporte-ptbr", "batalhao-support-en"):
            self.assertIn(f"seria criado: .claude/agents/{name}.md", out)
        self.assertIn("Nada foi gravado", out)
        self.assertFalse((self.ws / ".claude").exists())

    def test_write_creates_the_files_then_reports_no_change(self):
        self.use_example()
        out = self.agents("--write")
        self.assertIn("criado: .claude/agents/batalhao-dev-en.md (setor dev-en)", out)
        pc = self.load("plus_config")
        text = (self.ws / ".claude/agents/batalhao-dev-en.md").read_text(encoding="utf-8")
        self.assertEqual(text, pc.render_agent("dev-en"))
        self.assertNotIn("{{", text)
        out = self.agents()
        self.assertEqual(out.count("sem mudança:"), 4)
        self.assertNotIn("Nada foi gravado", out)

    def test_never_deletes_and_lists_agents_without_a_sector(self):
        self.write(".claude/agents/batalhao-old.md", "old")
        self.write(".claude/agents/batalhao-freela.md", "freela")
        self.write(".claude/agents/linkedin-c1.md", "other")
        self.config(kinds={"dados": {"label": "Dados e BI", "title_regex": "dados", "max_years": 2}, "dev": {"title_regex": ""}},
                    sectors={"dados-ptbr": {"label": "Dados, empresas no Brasil", "kind": "dados", "language": "pt",
                                            "agent": "batalhao-dados"}})
        out = self.agents("--write")
        self.assertIn("criado: .claude/agents/batalhao-dados.md (setor dados-ptbr)", out)
        self.assertIn("sem setor: .claude/agents/batalhao-old.md", out)
        self.assertNotIn("batalhao-freela.md", out)
        self.assertNotIn("linkedin-c1", out)
        for name in ("batalhao-old.md", "batalhao-freela.md", "linkedin-c1.md"):
            self.assertTrue((self.ws / ".claude/agents" / name).is_file(), name)
        text = (self.ws / ".claude/agents/batalhao-dados.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: batalhao-dados\ndescription: \""))
        self.assertIn("`dados` (Dados e BI)", text)
        self.assertIn("browser-open dados-ptbr", text)
        self.assertIn("sectors.dados-ptbr.cv_pdf", text)

    def test_frontmatter_is_yaml_safe_and_bad_agent_names_are_refused(self):
        self.config(sectors={"s1": {"label": 'Dev "remoto": C:\\ path', "kind": "dev", "language": "pt"}})
        pc = self.load("plus_config")
        head = pc.render_agent("s1").split("\n---\n", 1)[0]
        description = next(line for line in head.splitlines() if line.startswith("description: "))
        self.assertIn('Dev \\"remoto\\": C:\\\\ path', description)
        self.assertTrue(description.endswith('"'))
        self.assertIsNone(re.search(r'(?<!\\)"', description[len('description: "'):-1]))  # every inner quote is escaped
        self.assertIn('Dev "remoto": C:\\ path', pc.render_agent("s1").split("\n---\n", 1)[1])  # the body keeps it raw
        self.config(sectors={"s1": {"kind": "dev", "language": "pt", "agent": "../../evil"}})
        pc = self.load("plus_config")
        with self.assertRaises(SystemExit) as ctx:
            run_main(pc.main, ["agents", "--write"])
        self.assertIn("inválido", str(ctx.exception))
        self.assertFalse((self.ws / ".claude").exists())

    def test_config_option_renders_the_example_without_a_plus_json(self):
        pc = self.load("plus_config")
        code, out = run_main(pc.main, ["--config", str(REPO / "config" / "plus.example.json"), "agents"])
        self.assertEqual(code, 0)
        self.assertEqual(out.count("seria criado:"), 4)

    def test_template_is_generic(self):
        text = AGENT_TEMPLATE.read_text(encoding="utf-8")
        for placeholder in ("{{SEG}}", "{{AGENT}}", "{{LABEL}}", "{{KIND}}", "{{KIND_LABEL}}", "{{LANGUAGE}}"):
            self.assertIn(placeholder, text)
        self.assertIn("candidate.response_language", text)
        self.assertIn("Regras de redação do candidato", text)
        for hard_coded in ("travess", "Responda em português", "Jr", "Pleno", "N2", "nearshore", "Brasil", "Gupy", "LinkedIn",
                           "inglês", "português", "suporte", "Desenvolvedor"):
            self.assertNotIn(hard_coded, text, hard_coded)

    def test_shipped_agent_files_equal_the_template_rendered_with_the_example(self):
        self.use_example()
        pc = self.load("plus_config")
        for sid in pc.sector_ids():
            with self.subTest(sector=sid):
                shipped = REPO / ".claude" / "agents" / f"{pc.agent_name(sid)}.md"
                self.assertEqual(shipped.read_text(encoding="utf-8"), pc.render_agent(sid),
                                 "regenerate: python3 scripts/plus_config.py --config config/plus.example.json agents --write")


# ---------- the leak scan ----------

# Generic patterns only: this file is public, so it must never list anyone's real name, city, employer or numbers.
# Owners keep their own terms in tests/private_leak_terms.txt (gitignored, one regex per line); when that file
# exists, every tracked text file is also scanned for those terms.
PRIVATE_TERMS_FILE = REPO / "tests" / "private_leak_terms.txt"
PERSONAL_MAIL = re.compile(r"[\w.+-]+@(gmail|googlemail|outlook|hotmail|live|yahoo|icloud|uol|bol|terra)\.[a-z.]+", re.I)
GMAIL_LABEL_ID = re.compile(r"\bLabel_[0-9]+\b")
DASHES = (chr(0x2013), chr(0x2014))
SPACED_DOUBLE_HYPHEN = " " + "-" * 2 + " "


def _scanned_files():
    files = [p for p in SCRIPTS.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    files.append(Path(__file__).resolve())
    files.append(REPO / "config" / "plus.example.json")
    files.append(AGENT_TEMPLATE)
    files += sorted(p for p in (REPO / ".claude" / "agents").glob("batalhao-*.md") if p.name != "batalhao-freela.md")
    return files


def _tracked_text_files():
    """Files git tracks (or, outside a git checkout, the repo minus runtime folders), text only."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
        paths = [REPO / name for name in out.decode("utf-8").split("\0") if name]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", "node_modules", "output", "diario", "rodadas", "__pycache__"}
        paths = [p for p in REPO.rglob("*") if p.is_file() and not skip.intersection(p.relative_to(REPO).parts)]
    texts = []
    for path in paths:
        if path.is_file() and path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ttf", ".otf", ".woff", ".woff2"}:
            try:
                texts.append((path, path.read_text(encoding="utf-8")))
            except UnicodeDecodeError:
                continue
    return texts


class TestNoPersonalDataInScripts(unittest.TestCase):
    def test_no_personal_mailbox_or_gmail_label_id_in_tracked_files(self):
        hits = []
        for path, text in _tracked_text_files():
            for number, line in enumerate(text.splitlines(), 1):
                if PERSONAL_MAIL.search(line) or GMAIL_LABEL_ID.search(line):
                    hits.append(f"{path.relative_to(REPO)}:{number}")
        self.assertEqual(hits, [])

    @unittest.skipUnless(PRIVATE_TERMS_FILE.is_file(), "no tests/private_leak_terms.txt on this machine")
    def test_private_terms_never_reach_tracked_files(self):
        terms = [line.strip() for line in PRIVATE_TERMS_FILE.read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.startswith("#")]
        regex = re.compile("|".join(terms), re.I)
        hits = []
        for path, text in _tracked_text_files():
            for number, line in enumerate(text.splitlines(), 1):
                if regex.search(line):
                    hits.append(f"{path.relative_to(REPO)}:{number}")
        self.assertEqual(hits, [])

    def test_no_dash_characters_and_no_spaced_double_hyphens(self):
        hits = []
        for path in _scanned_files():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if any(d in line for d in DASHES) or SPACED_DOUBLE_HYPHEN in line:
                    hits.append(f"{path.relative_to(REPO)}:{number}")
        self.assertEqual(hits, [])

    def test_no_absolute_home_paths_in_scripts(self):
        regex = re.compile(r"(?<![\w.~$])/home/\w+")
        hits = [p.name for p in _scanned_files() if p.suffix in (".py", ".sh") and regex.search(p.read_text(encoding="utf-8"))]
        self.assertEqual(hits, [])

    def test_usage_lines_say_to_run_from_the_repo_root(self):
        bad = []
        for path in SCRIPTS.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            if re.search(r"rodar de\s+\w+/", text, re.I):
                bad.append(path.name)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
