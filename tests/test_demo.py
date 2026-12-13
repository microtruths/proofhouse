# tests/test_demo.py — `proofhouse demo` and the quick start it sets up
"""
The worked examples ship inside the package, under proofhouse/data/examples/,
and `proofhouse demo` writes one into the current directory. What these
tests pin:

  * every example folder has an example.yaml naming files that exist, a
    template with both pin placeholders, and an artifact to pin, so adding
    an example needs no code change and cannot half-work;
  * `demo --list` lists every example;
  * `demo` refuses, writing nothing, when a file it would write is already
    there, when the example name is unknown, and when the directory sits
    below a project root (the example's scripts run from the root);
  * the quick start runs end to end with the numbers the README quotes:
    power 0.073 flagged, panel_ic -0.0276, verdict FAIL, verify 0 errors
    and 1 warning with no UNCHECKED note.
"""

import importlib.util
import os

import yaml
from click.testing import CliRunner

from proofhouse.cli.main import _examples_dir, cli

ENTRY_ID = "H-2026-DEMO"


def _ph(*args):
    return CliRunner().invoke(cli, list(args))


def _example_names():
    return sorted(name for name in os.listdir(_examples_dir())
                  if os.path.isfile(os.path.join(_examples_dir(), name,
                                                 "example.yaml")))


def _load_script(path):
    spec = importlib.util.spec_from_file_location(
        "demo_" + os.path.basename(path)[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_two_examples_ship():
    assert _example_names() == ["prompts", "quickstart"]


def test_every_example_description_is_complete():
    for name in _example_names():
        folder = os.path.join(_examples_dir(), name)
        with open(os.path.join(folder, "example.yaml")) as fh:
            spec = yaml.safe_load(fh)
        assert spec.get("description"), name
        assert spec.get("next"), name
        for filename in spec["files"]:
            assert os.path.isfile(os.path.join(folder, filename)), (
                name, filename)
        assert spec["pin"] in spec["files"], name
        assert spec["writes"] not in spec["files"], name
        assert os.path.isfile(os.path.join(folder, "README.md")), name
        with open(os.path.join(folder, spec["template"])) as fh:
            template = fh.read()
        assert "path: PIN_PATH" in template, name
        assert "sha256: PIN_SHA256" in template, name


def test_list_shows_every_example(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    result = _ph("demo", "--list")
    assert result.exit_code == 0, result.output
    for name in _example_names():
        assert name in result.output
    assert os.listdir(str(tmp_path)) == []


def test_unknown_example_is_refused(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    result = _ph("demo", "--example", "nope")
    assert result.exit_code == 1
    assert "No example called 'nope'" in result.output
    assert "prompts, quickstart" in result.output
    assert os.listdir(str(tmp_path)) == []


def test_refuses_to_overwrite_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    (tmp_path / "hypothesis.yaml").write_text("mine\n")
    result = _ph("demo")
    assert result.exit_code == 1
    assert "Refusing to overwrite files already here: hypothesis.yaml" \
        in result.output
    assert sorted(os.listdir(str(tmp_path))) == ["hypothesis.yaml"]
    assert (tmp_path / "hypothesis.yaml").read_text() == "mine\n"


def test_refuses_below_a_project_root(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    sub = tmp_path / "sub"
    sub.mkdir()
    monkeypatch.chdir(str(sub))
    result = _ph("demo")
    assert result.exit_code == 1
    assert "inside the proofhouse project" in result.output
    assert os.listdir(str(sub)) == []


def test_demo_writes_files_and_the_pin(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    result = _ph("demo")
    assert result.exit_code == 0, result.output
    # Before init, the output says to run it.
    assert "run `proofhouse init` here first" in result.output
    assert "proofhouse blocks add block.yaml" in result.output
    for name in ("toy_strategy.py", "returns.csv", "block.yaml",
                 "run_eval.py", "hypothesis.yaml"):
        assert (tmp_path / name).is_file(), name
    # Copied byte for byte.
    folder = os.path.join(_examples_dir(), "quickstart")
    for name in ("toy_strategy.py", "returns.csv"):
        with open(os.path.join(folder, name), "rb") as fh:
            assert (tmp_path / name).read_bytes() == fh.read(), name
    with open(str(tmp_path / "hypothesis.yaml")) as fh:
        entry = yaml.safe_load(fh)
    pin = entry["signal"]["implementation"]
    assert pin["path"] == "toy_strategy.py"
    from proofhouse.core.artifact_pin import compute_artifact_hash
    assert pin["sha256"] == compute_artifact_hash(
        str(tmp_path / "toy_strategy.py"))
    assert pin["sha256"] in result.output


def test_quickstart_end_to_end(tmp_path, monkeypatch, capsys):
    """The README's quick start, command for command."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    result = _ph("demo")
    assert result.exit_code == 0, result.output
    assert "Next:" in result.output

    assert _ph("blocks", "add", "block.yaml").exit_code == 0
    assert "Trial count: 1" in _ph("explore", "--universe", "demo").output
    result = _ph("register", "hypothesis.yaml")
    assert result.exit_code == 0, result.output

    result = _ph("fill", ENTRY_ID, "power_check")
    assert result.exit_code == 0, result.output
    assert "value : 0.073" in result.output
    assert "FLAGGED" in result.output

    run_eval = _load_script(str(tmp_path / "run_eval.py"))
    assert run_eval.main() == 0
    out = capsys.readouterr().out
    assert "panel_ic = -0.0276" in out
    assert "p_value     : 0.58" in out
    assert "scoring     : artifact" in out

    result = _ph("gate", ENTRY_ID)
    assert result.exit_code == 1, result.output
    assert "verdict: FAIL" in result.output

    result = _ph("report", ENTRY_ID)
    assert result.exit_code == 0, result.output
    assert "BOUND" in result.output

    result = _ph("verify")
    assert result.exit_code == 0, result.output
    assert "0 error(s), 1 warning(s), 0 unverifiable" in result.output
    assert "HOLDOUT" in result.output
    assert "catalog: the copy that ships with proofhouse" in result.output
    assert "UNCHECKED" not in result.output

    # A second eval is refused before anything is spent.
    assert run_eval.main() == 1
    assert capsys.readouterr().out.startswith("REFUSED:")
