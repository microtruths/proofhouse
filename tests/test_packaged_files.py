# tests/test_packaged_files.py — files a pip install carries, and the
# commands that read them: the failure catalog (`verify`), the starter
# templates (`template`) and artifact pins (`pin`).
"""
What these tests pin:

  * the packaged failure catalog is byte-identical to failure-catalog.md at
    the repository root, so the two cannot drift apart unnoticed;
  * `verify` looks for a catalog in this order: --catalog, the project
    root, the packaged copy. It says when it used the packaged copy, keeps
    the UNCHECKED note for an install with no catalog at all, and refuses a
    --catalog path that does not exist;
  * `pin` prints the path the eval will resolve: relative to the project
    root, or to the current directory with a note when there is no project;
  * `template` writes each starter file, refuses to overwrite, and the
    templates stay in step with the validator: the hypothesis template,
    with its FILL placeholders filled, registers against a block made from
    the block template, and the eval-script template compiles and records a
    run.
"""

import importlib.util
import os

import pytest
import yaml
from click.testing import CliRunner

import proofhouse.cli.main as main
from proofhouse.cli.main import _packaged_data_path, cli

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _runner():
    # Click before 8.2 mixes stderr into output unless told not to; 8.2
    # removed the option and always keeps result.stderr apart.
    try:
        return CliRunner(mix_stderr=False)
    except TypeError:
        return CliRunner()


def _ph(*args):
    return _runner().invoke(cli, list(args))


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _strings(obj):
    """Every string anywhere in a loaded YAML document."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            for s in _strings(key):
                yield s
            for s in _strings(value):
                yield s
    elif isinstance(obj, list):
        for value in obj:
            for s in _strings(value):
                yield s
    elif isinstance(obj, str):
        yield obj


# ---------------------------------------------------------------------------
# The failure catalog
# ---------------------------------------------------------------------------

def test_packaged_catalog_matches_the_repository_catalog():
    """Edit one copy without the other and this fails."""
    assert _read(_packaged_data_path("failure-catalog.md")) == _read(
        os.path.join(REPO, "failure-catalog.md")), (
        "proofhouse/data/failure-catalog.md and failure-catalog.md differ. "
        "Copy the edited one over the other.")


def _project_citing(tmp_path, monkeypatch, number):
    """A project with one registered entry that cites catalog #number."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("demo").exit_code == 0
    with open("hypothesis.yaml") as fh:
        text = fh.read()
    text = text.replace(
        "prior_art: []",
        "prior_art: [\"Same mistake as failure catalog #{}.\"]".format(number))
    with open("hypothesis.yaml", "w") as fh:
        fh.write(text)
    assert _ph("blocks", "add", "block.yaml").exit_code == 0
    result = _ph("register", "hypothesis.yaml")
    assert result.exit_code == 0, result.output


def test_verify_uses_the_packaged_catalog_and_says_so(tmp_path, monkeypatch):
    _project_citing(tmp_path, monkeypatch, 999)
    result = _ph("verify")
    # #999 is past the end of the real catalog, so it is an error: the
    # citation was checked, not left UNCHECKED.
    assert result.exit_code == 1, result.output
    assert "catalog: the copy that ships with proofhouse" in result.output
    assert "#999" in result.output
    assert "UNCHECKED" not in result.output


def test_verify_prefers_the_project_catalog(tmp_path, monkeypatch):
    _project_citing(tmp_path, monkeypatch, 999)
    with open("failure-catalog.md", "w") as fh:
        fh.write("## 999. A project's own entry\n")
    result = _ph("verify")
    assert result.exit_code == 0, result.output
    assert "catalog:" not in result.output
    assert "UNCHECKED" not in result.output


def test_verify_prefers_the_catalog_option(tmp_path, monkeypatch):
    _project_citing(tmp_path, monkeypatch, 999)
    with open("failure-catalog.md", "w") as fh:
        fh.write("## 999. A project's own entry\n")
    with open("short.md", "w") as fh:
        fh.write("## 1. Only one entry\n")
    result = _ph("verify", "--catalog", "short.md")
    assert result.exit_code == 1, result.output
    assert "#999" in result.output


def test_verify_refuses_a_catalog_path_that_does_not_exist(tmp_path,
                                                          monkeypatch):
    _project_citing(tmp_path, monkeypatch, 1)
    result = _ph("verify", "--catalog", "missing.md")
    assert result.exit_code == 1
    assert "No failure catalog at missing.md. Nothing was checked." \
        in result.stderr
    assert "verify: OK" not in result.output


def test_verify_without_any_catalog_says_unchecked(tmp_path, monkeypatch):
    _project_citing(tmp_path, monkeypatch, 999)
    real = main._packaged_data_path
    monkeypatch.setattr(
        main, "_packaged_data_path",
        lambda *parts: (os.path.join(str(tmp_path), "absent.md")
                        if parts == ("failure-catalog.md",) else real(*parts)))
    result = _ph("verify")
    assert result.exit_code == 0, result.output
    assert "UNCHECKED" in result.output
    assert "catalog: the copy" not in result.output


# ---------------------------------------------------------------------------
# proofhouse pin
# ---------------------------------------------------------------------------

def _pin_output(result):
    assert result.exit_code == 0, (result.output, result.stderr)
    return yaml.safe_load(result.stdout)["implementation"]


def test_pin_is_relative_to_the_project_root(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "model.py").write_text("x = 1\n")
    from proofhouse.core.artifact_pin import compute_artifact_hash
    expected = compute_artifact_hash(str(tmp_path / "code" / "model.py"))

    result = _ph("pin", "code/model.py")
    assert _pin_output(result) == {"path": "code/model.py",
                                   "sha256": expected}
    assert result.stderr == ""
    assert result.stdout.startswith("implementation:\n  path: code/model.py\n")

    # From a subdirectory, the path is still relative to the root.
    monkeypatch.chdir(str(tmp_path / "code"))
    assert _pin_output(_ph("pin", "model.py"))["path"] == "code/model.py"


def test_pin_without_a_project_notes_it(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    (tmp_path / "model.py").write_text("x = 1\n")
    result = _ph("pin", "model.py")
    assert _pin_output(result)["path"] == "model.py"
    assert "no .proofhouse/" in result.stderr


def test_pin_outside_the_project_uses_the_full_path(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (tmp_path / "model.py").write_text("x = 1\n")
    monkeypatch.chdir(str(project))
    assert _ph("init").exit_code == 0
    result = _ph("pin", "../model.py")
    assert _pin_output(result)["path"] == os.path.realpath(
        str(tmp_path / "model.py"))
    assert "outside" in result.stderr


def test_pin_of_a_missing_file_is_one_line_and_exit_1(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    result = _ph("pin", "nope.py")
    assert result.exit_code == 1
    assert result.stderr.strip() == "Error: No such file: nope.py"
    assert result.stdout == ""


def test_pin_of_a_directory_says_it_is_a_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    (tmp_path / "adir").mkdir()
    result = _ph("pin", "adir")
    assert result.exit_code == 1
    assert "adir is a directory" in result.stderr
    assert "No such file" not in result.stderr
    assert result.stdout == ""


# ---------------------------------------------------------------------------
# proofhouse template
# ---------------------------------------------------------------------------

def test_each_template_is_written_and_never_overwritten(tmp_path,
                                                       monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    for kind, name in (("hypothesis", "hypothesis.yaml"),
                       ("block", "block.yaml"),
                       ("eval-script", "run_eval.py")):
        result = _ph("template", kind)
        assert result.exit_code == 0, result.output
        packaged = os.path.join("templates", name)
        assert (tmp_path / name).read_bytes() == _read(
            _packaged_data_path(packaged))

        (tmp_path / name).write_text("mine\n")
        again = _ph("template", kind)
        assert again.exit_code == 1
        assert "already exists. Nothing was written." in again.stderr
        assert (tmp_path / name).read_text() == "mine\n"

    result = _ph("template", "block", "--out", "dev_block.yaml")
    assert result.exit_code == 0, result.output
    assert (tmp_path / "dev_block.yaml").is_file()


def test_unknown_template_kind_is_refused(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    result = _ph("template", "nope")
    assert result.exit_code != 0
    assert os.listdir(str(tmp_path)) == []


def test_filled_templates_register(tmp_path, monkeypatch):
    """The hypothesis template, filled in, registers against the block
    template, filled in, and its power check fills. If either template
    drifts out of step with the validator, this fails."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("template", "block").exit_code == 0
    assert _ph("template", "hypothesis").exit_code == 0

    with open("block.yaml") as fh:
        block = yaml.safe_load(fh)
    block.update({
        "id": "scores-2026-11",
        "start": "2026-11-01",
        "end": "2026-11-30",
        "completed_at": "2026-12-01",
        "sources": ["scores.csv"],
    })
    assert not [s for s in _strings(block) if "FILL" in s]
    with open("block.yaml", "w") as fh:
        yaml.safe_dump(block, fh, default_flow_style=False)
    result = _ph("blocks", "add", "block.yaml")
    assert result.exit_code == 0, result.output

    (tmp_path / "model.py").write_text("def run(data, parameters):\n"
                                       "    return [], []\n")
    pin = yaml.safe_load(_ph("pin", "model.py").stdout)["implementation"]

    with open("hypothesis.yaml") as fh:
        entry = yaml.safe_load(fh)
    entry["id"] = "H-2026-TEMPLATE"
    entry["mechanism"].update({
        "class": "ab-test",
        "claim": "Variant B scores higher than variant A on held-out items.",
        "expected_effect_size": "0.2",
        "expected_decay": "Not applicable to a fixed test set.",
    })
    entry["signal"].update({
        "inputs": ["score_a", "score_b"],
        "transform": "B minus A per item; paired t of the differences.",
        "frequency": "per-item",
        "implementation": pin,
    })
    entry["universe"].update({
        "id": "variants",
        "venues": ["synthetic"],
        "instruments": "Scores for A and B on 100 held-out items.",
    })
    entry["gate"].update({
        "statistic": "paired_t",
        "benchmark": "variant-a",
        "benchmark_justification": "A is what is in use now.",
        "benchmark_sensitivity": ["variant-a", "zero-difference"],
        "on_pass": "B may replace A.",
        "on_fail": "Keep A. The held-out block is spent.",
    })
    entry["gate"]["criteria"]["g1"]["threshold"]["literal"] = "2.0"
    entry.update({
        "fdr_method_justification": "One entry on one held-out block.",
        "pass_licenses": "Saying B scored higher than A on these items.",
        "pass_does_not_establish": "That B is better anywhere else.",
        "validation_blocks": ["scores-2026-11"],
    })
    entry["power_check"]["inputs"].update({
        "effect_ratio": "0.2",
        "clustering_unit": "one test item",
    })
    leftover = [s for s in _strings(entry) if "FILL" in s]
    assert leftover == [], (
        "The hypothesis template has a FILL this test does not fill: {}. "
        "Fill it here too.".format(leftover))
    with open("hypothesis.yaml", "w") as fh:
        yaml.safe_dump(entry, fh, default_flow_style=False)

    result = _ph("register", "hypothesis.yaml")
    assert result.exit_code == 0, (result.output, result.stderr)
    assert "Registered: H-2026-TEMPLATE" in result.output

    result = _ph("fill", "H-2026-TEMPLATE", "power_check")
    assert result.exit_code == 0, (result.output, result.stderr)
    assert "power_events" in result.output


def test_the_optional_trading_fields_are_really_optional():
    """The template says feasibility, costs, live_gate and counterparty may
    be left out. It leaves them out (as comments), so registering it in the
    test above proves the claim; this checks they are still left out."""
    with open(_packaged_data_path("templates", "hypothesis.yaml")) as fh:
        entry = yaml.safe_load(fh)
    for key in ("feasibility", "costs", "live_gate"):
        assert key not in entry, key
    assert "counterparty" not in entry["mechanism"]
    assert "created_utc" not in entry
    assert "registered_utc" not in entry


def test_eval_script_template_compiles():
    path = _packaged_data_path("templates", "run_eval.py")
    with open(path) as fh:
        compile(fh.read(), path, "exec")


def test_eval_script_template_records_a_run(tmp_path, monkeypatch, capsys):
    """Filled in for the quick start's entry and data, the template script
    records the same run the quick start's own script does."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("demo").exit_code == 0
    assert _ph("blocks", "add", "block.yaml").exit_code == 0
    assert _ph("explore", "--universe", "demo").exit_code == 0
    assert _ph("register", "hypothesis.yaml").exit_code == 0

    assert _ph("template", "eval-script", "--out", "my_eval.py").exit_code == 0
    text = (tmp_path / "my_eval.py").read_text()
    text = text.replace('"FILL-entry-id"', '"H-2026-DEMO"').replace(
        '"FILL-data-file.csv"', '"returns.csv"')
    (tmp_path / "my_eval.py").write_text(text)

    spec = importlib.util.spec_from_file_location(
        "template_eval", str(tmp_path / "my_eval.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main() == 0
    out = capsys.readouterr().out
    assert "panel_ic = -0.0275862" in out
    assert "scoring     : artifact" in out



@pytest.mark.parametrize("which", ["template", "quickstart"])
@pytest.mark.parametrize("problem", ["missing", "directory"])
def test_eval_scripts_report_a_bad_data_file_in_one_line(
        tmp_path, monkeypatch, capsys, which, problem):
    """A data file that cannot be read is a plain message and exit 1 from
    the starter script and the quick start's, not a traceback, and nothing
    is spent."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("demo").exit_code == 0
    assert _ph("blocks", "add", "block.yaml").exit_code == 0
    assert _ph("register", "hypothesis.yaml").exit_code == 0

    if which == "template":
        assert _ph("template", "eval-script", "--out",
                   "my_eval.py").exit_code == 0
        text = (tmp_path / "my_eval.py").read_text()
        text = text.replace('"FILL-entry-id"', '"H-2026-DEMO"').replace(
            '"FILL-data-file.csv"', '"returns.csv"')
        (tmp_path / "my_eval.py").write_text(text)
        script = tmp_path / "my_eval.py"
    else:
        script = tmp_path / "run_eval.py"

    (tmp_path / "returns.csv").unlink()
    if problem == "directory":
        (tmp_path / "returns.csv").mkdir()

    spec = importlib.util.spec_from_file_location(
        "bad_data_eval", str(script))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main() == 1
    out = capsys.readouterr().out
    assert "returns.csv" in out
    assert "Nothing was spent or recorded" in out
    status = _ph("status").stdout
    assert "unspent" in status
