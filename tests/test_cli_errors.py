# tests/test_cli_errors.py — plain errors and correct text at the command line
"""What a person sees when a command cannot do what was asked.

Every case here used to end in a Python traceback, or in a message that
pointed the wrong way. What these tests pin:

  * a missing, unreadable, empty or non-mapping input file, or one that is
    not YAML, is one plain line and exit 1, for every command that takes a
    file;
  * unquoted decimals and dates in a hypothesis are listed with the other
    registration refusals, every one at once;
  * `blocks add` names every missing required field, stores unquoted dates
    as the text a quoted file would have stored, and a block already stored
    with date objects does not crash `blocks list`, `status` or `verify`;
  * `--version`, `init --help`, the `status` block line and the gate line's
    threshold say what they mean;
  * the refusal of a second eval only suggests commands that work, and
    `report` names the entry, not the gate engine, when the entry changed.
"""

import datetime as dt
import importlib.util
import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

import yaml
from click.testing import CliRunner

import proofhouse
from proofhouse.cli.main import cli

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_script(folder, name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(folder, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Project(unittest.TestCase):
    """A temp directory with `proofhouse init` run in it."""

    def setUp(self):
        self.old_cwd = os.getcwd()
        self.work = tempfile.mkdtemp(prefix="ph-cli-errors-")
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        os.chdir(self.work)
        self.addCleanup(os.chdir, self.old_cwd)
        self.runner = CliRunner()
        self.ok("init")

    def run_cli(self, *args):
        return self.runner.invoke(cli, list(args), catch_exceptions=True)

    def ok(self, *args):
        result = self.run_cli(*args)
        self.assertEqual(result.exit_code, 0, result.output)
        return result

    def refused(self, *args):
        """Exit 1, a message, and no traceback or uncaught exception."""
        result = self.run_cli(*args)
        self.assertEqual(result.exit_code, 1, result.output)
        self.assertNotIn("Traceback", result.output)
        self.assertTrue(result.exception is None
                        or isinstance(result.exception, SystemExit),
                        repr(result.exception))
        return result

    def write(self, name, text):
        with open(os.path.join(self.work, name), "w") as fh:
            fh.write(text)
        return name

    def demo(self):
        """Copy in the quick-start demo files."""
        self.ok("demo")

    def demo_through_gate(self):
        """The quick start up to a recorded FAIL verdict."""
        self.demo()
        self.ok("blocks", "add", "block.yaml")
        self.ok("register", "hypothesis.yaml")
        self.assertEqual(self.run_eval(), 0)
        result = self.run_cli("gate", "H-2026-DEMO")
        self.assertEqual(result.exit_code, 1, result.output)
        return result

    def run_eval(self, entry_id="H-2026-DEMO"):
        # The copy `proofhouse demo` wrote, as a user would run it.
        module = _load_script(self.work, "run_eval")
        module.ENTRY_ID = entry_id
        out = io.StringIO()
        with redirect_stdout(out):
            code = module.main()
        os.chdir(self.work)
        self.last_eval_output = out.getvalue()
        return code


class TestInputFiles(_Project):
    """Item 1: one plain line, exit 1, for every command that takes a file."""

    def _commands(self, path):
        return [
            ("blocks", "add", path),
            ("register", path),
            ("amend", "H-NONE", path, "--rationale", "r", "--impact", "i"),
        ]

    def test_missing_file(self):
        for args in self._commands("nope.yaml"):
            result = self.refused(*args)
            self.assertIn("nope.yaml", result.output)
            self.assertIn("No file", result.output)

    def test_directory_instead_of_file(self):
        os.mkdir("adir")
        for args in self._commands("adir"):
            result = self.refused(*args)
            self.assertIn("adir", result.output)

    def test_not_yaml(self):
        self.write("bad.yaml", "id: [unclosed\nsegment: V\n")
        for args in self._commands("bad.yaml"):
            result = self.refused(*args)
            self.assertIn("not valid YAML", result.output)

    def test_empty_file(self):
        self.write("empty.yaml", "")
        for args in self._commands("empty.yaml"):
            result = self.refused(*args)
            self.assertIn("empty", result.output)

    def test_top_level_not_a_mapping(self):
        self.write("list.yaml", "- a\n- b\n")
        for args in self._commands("list.yaml"):
            result = self.refused(*args)
            self.assertIn("key: value", result.output)


class TestUnquotedValuesAtRegister(_Project):
    """Item 2: listed in the normal refusal, not a traceback."""

    def setUp(self):
        super().setUp()
        self.demo()
        self.ok("blocks", "add", "block.yaml")

    def _unquoted(self, name="hyp_unquoted.yaml"):
        with open("hypothesis.yaml") as fh:
            text = fh.read()
        text = text.replace('literal: "0.05"', "literal: 0.05").replace(
            'expected_effect_size: "0.5"', "expected_effect_size: 0.5")
        return self.write(name, text)

    def test_register_lists_every_unquoted_decimal(self):
        result = self.refused("register", self._unquoted())
        self.assertIn("Registration REFUSED", result.output)
        self.assertIn("gate.criteria.g1.threshold.literal", result.output)
        self.assertIn("mechanism.expected_effect_size", result.output)
        self.assertIn('"0.05"', result.output)
        self.assertNotIn("Floats are forbidden", result.output)
        self.assertEqual(os.listdir(".proofhouse/registry"), [])

    def test_register_lists_an_unquoted_date(self):
        with open("hypothesis.yaml") as fh:
            text = fh.read()
        text = text.replace("schema_version: 3",
                            "schema_version: 3\ncreated_utc: 2026-01-01")
        result = self.refused("register", self.write("hyp_date.yaml", text))
        self.assertIn("created_utc", result.output)
        self.assertIn('"2026-01-01"', result.output)

    def test_amend_lists_unquoted_decimals(self):
        self.ok("register", "hypothesis.yaml")
        with open("hypothesis.yaml") as fh:
            entry = yaml.safe_load(fh)
        entry["id"] = "H-2026-DEMO2"
        entry["depends_on"] = ["H-2026-DEMO"]
        entry["gate"]["criteria"]["g1"]["threshold"]["literal"] = 0.01
        with open("succ.yaml", "w") as fh:
            yaml.safe_dump(entry, fh)
        result = self.refused("amend", "H-2026-DEMO", "succ.yaml",
                              "--rationale", "r", "--impact", "i")
        self.assertIn("gate.criteria.g1.threshold.literal", result.output)
        self.assertIn('"0.01"', result.output)


class TestBlocksAdd(_Project):
    """Item 3: required fields, dates as text, tolerant display."""

    def test_missing_required_fields_are_all_listed(self):
        self.write("bare.yaml", "id: demo-bare\nsegment: V\n")
        result = self.refused("blocks", "add", "bare.yaml")
        self.assertIn("start", result.output)
        self.assertIn("end", result.output)
        self.ok("blocks", "list")
        self.assertIn("No blocks registered",
                      self.run_cli("blocks", "list").output)

    def test_unquoted_dates_store_the_same_block_as_quoted(self):
        self.demo()
        with open("block.yaml") as fh:
            text = fh.read()
        self.write("unquoted.yaml", text.replace('"', ""))
        self.ok("blocks", "add", "unquoted.yaml")
        with open(".proofhouse/blocks/blocks.yaml") as fh:
            unquoted_store = fh.read()
        os.remove(".proofhouse/blocks/blocks.yaml")
        self.ok("blocks", "add", "block.yaml")
        with open(".proofhouse/blocks/blocks.yaml") as fh:
            quoted_store = fh.read()
        self.assertEqual(unquoted_store, quoted_store)
        self.assertIn("2024-01-01 → 2024-02-29",
                      self.ok("blocks", "list").output)

    def test_a_block_already_stored_with_dates_does_not_crash_readers(self):
        # What `blocks add` wrote for an unquoted file before this fix.
        with open(".proofhouse/blocks/blocks.yaml", "w") as fh:
            yaml.dump({"schema_version": 1, "blocks": [
                {"id": "old-dates", "segment": "V",
                 "start": dt.date(2024, 1, 1), "end": dt.date(2024, 2, 29),
                 "completed_at": dt.date(2024, 3, 15),
                 "data_complete": True, "consumed_by": []},
                {"id": "old-bare", "segment": "V", "consumed_by": []},
            ]}, fh, default_flow_style=False)
        with open(".proofhouse/blocks/blocks.yaml") as fh:
            before = fh.read()
        listed = self.ok("blocks", "list").output
        self.assertIn("old-dates  V  2024-01-01 → 2024-02-29", listed)
        self.assertIn("old-bare", listed)
        self.ok("status")
        result = self.run_cli("verify")
        self.assertNotIn("Traceback", result.output)
        self.assertIsInstance(result.exception, (SystemExit, type(None)))
        with open(".proofhouse/blocks/blocks.yaml") as fh:
            self.assertEqual(fh.read(), before)


class TestVersionAndHelp(_Project):
    """Items 4 and 5."""

    def test_version(self):
        result = self.ok("--version")
        self.assertIn(proofhouse.__version__, result.output)

    def test_version_matches_pyproject(self):
        with open(os.path.join(REPO, "pyproject.toml")) as fh:
            lines = [l for l in fh if l.startswith("version")]
        self.assertEqual(lines, ['version = "{}"\n'.format(
            proofhouse.__version__)])

    def test_init_help_names_the_directory(self):
        result = self.ok("init", "--help")
        self.assertIn(".proofhouse/", result.output)


class TestStatusBlockLine(_Project):
    """Item 7a: the status line says whether a block is spent."""

    def test_spent_block_reads_as_spent(self):
        self.demo()
        self.ok("blocks", "add", "block.yaml")
        line = [l for l in self.ok("status").output.splitlines()
                if "demo-2024-01" in l]
        self.assertEqual(len(line), 1)
        self.assertIn("unspent", line[0])
        self.assertNotIn("status=available", line[0])
        self.ok("register", "hypothesis.yaml")
        self.assertEqual(self.run_eval(), 0)
        line = [l for l in self.ok("status").output.splitlines()
                if "demo-2024-01" in l]
        self.assertEqual(len(line), 1)
        self.assertIn("SPENT", line[0])
        self.assertIn("H-2026-DEMO", line[0])
        self.assertNotIn("available", line[0])

    def test_incomplete_block_still_says_incomplete(self):
        self.write("b.yaml", "id: inc\nsegment: R\nstart: '2024-01-01'\n"
                             "end: '2024-02-29'\ndata_complete: false\n")
        self.ok("blocks", "add", "b.yaml")
        self.assertIn("INCOMPLETE", self.ok("status").output)


class TestGateLineThreshold(_Project):
    """Item 9: the literal threshold is shown as the entry wrote it."""

    def test_literal_threshold_as_written(self):
        result = self.demo_through_gate()
        line = [l for l in result.output.splitlines()
                if l.strip().startswith("g1")][0]
        self.assertIn("> 0.05 ", line)
        self.assertNotIn("0.050000000000000003", line)
        # The statistic's digits are untouched, and the ledger row still
        # records the canonical threshold.
        self.assertIn("-0.027586206896551779", line)
        with open(".proofhouse/ledger/ledger.jsonl") as fh:
            self.assertIn('"threshold":"0.050000000000000003"', fh.read())

    def test_report_shows_the_same_threshold_as_the_gate(self):
        self.demo_through_gate()
        result = self.ok("report", "H-2026-DEMO")
        line = [l for l in result.output.splitlines()
                if l.strip().startswith("g1")][0]
        self.assertIn("> 0.05 ", line)
        self.assertNotIn("0.050000000000000003", line)
        self.assertIn("-0.027586206896551779", line)
        self.assertIn("BOUND", result.output)


class TestSecondEvalSuggestion(_Project):
    """Item 6a: the refusal of a second eval suggests only what works."""

    def _successor(self):
        with open("hypothesis.yaml") as fh:
            entry = yaml.safe_load(fh)
        entry["id"] = "H-2026-DEMO2"
        entry["depends_on"] = ["H-2026-DEMO"]
        entry["validation_blocks"] = []
        entry["gate"]["criteria"]["g1"]["threshold"]["literal"] = "0.00"
        with open("successor.yaml", "w") as fh:
            yaml.safe_dump(entry, fh)

    def test_after_an_amendment_no_refused_replay_is_suggested(self):
        self.demo_through_gate()
        self._successor()
        self.ok("amend", "H-2026-DEMO", "successor.yaml",
                "--rationale", "saw it", "--impact", "none")
        self.assertEqual(self.run_eval(), 1)
        message = self.last_eval_output
        self.assertIn("REFUSED", message)
        # The replay is refused after an amendment, so it must not be
        # offered. Whatever is offered must work.
        self.assertNotIn("--replay", message)
        self.assertIn("proofhouse report H-2026-DEMO", message)
        self.assertEqual(self.run_cli("gate", "H-2026-DEMO",
                                      "--replay").exit_code, 1)
        self.ok("report", "H-2026-DEMO")

    def test_before_any_gate_the_suggestion_is_to_gate(self):
        self.demo()
        self.ok("blocks", "add", "block.yaml")
        self.ok("register", "hypothesis.yaml")
        self.assertEqual(self.run_eval(), 0)
        self.assertEqual(self.run_eval(), 1)
        message = self.last_eval_output
        self.assertNotIn("--replay", message)
        self.assertIn("proofhouse gate H-2026-DEMO", message)
        result = self.run_cli("gate", "H-2026-DEMO")
        self.assertEqual(result.exit_code, 1, result.output)
        self.assertIn("verdict: FAIL", result.output)

    def test_after_a_gate_with_no_amendment_the_suggestion_works(self):
        self.demo_through_gate()
        self.assertEqual(self.run_eval(), 1)
        message = self.last_eval_output
        self.assertIn("proofhouse report H-2026-DEMO", message)
        self.ok("report", "H-2026-DEMO")


class TestReportNamesTheSideThatMoved(_Project):
    """Item 6b: a hand-edited entry is not blamed on the gate engine."""

    def test_hand_edited_entry(self):
        self.demo_through_gate()
        path = ".proofhouse/registry/H-2026-DEMO.yaml"
        with open(path) as fh:
            text = fh.read()
        self.assertIn("literal: '0.05'", text)
        with open(path, "w") as fh:
            fh.write(text.replace("literal: '0.05'", "literal: '-0.5'"))
        result = self.refused("report", "H-2026-DEMO")
        # Since the December 2026 integrity fixes the edited file is refused
        # when the entry is read, before any verdict is recomputed, and the
        # refusal names the entry and its file.
        self.assertIn("H-2026-DEMO", result.output)
        self.assertIn("no longer matches the hash it was registered with",
                      result.output)
        self.assertNotIn("GATE ENGINE", result.output)


if __name__ == "__main__":
    unittest.main()
