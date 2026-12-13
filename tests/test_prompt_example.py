# tests/test_prompt_example.py — the prompt-comparison example, end to end
"""
Runs the prompts example the way its README does, through the real code
paths: the CLI for init, demo, blocks, explore, register, fill, gate and
verify, and the scripts `proofhouse demo --example prompts` copies into the
directory for the rest.

The README quotes the numbers asserted here. If one of these assertions
changes, the README is wrong too.
"""

import importlib.util
import os

import yaml
from click.testing import CliRunner

from proofhouse.cli.main import cli

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = os.path.join(REPO, "proofhouse", "data", "examples", "prompts")
ENTRY_ID = "H-2026-PROMPT"


def _load_script(path):
    """Import a script by path, as a fresh module."""
    name = "prompt_example_" + os.path.basename(path)[:-3]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ph(*args):
    return CliRunner().invoke(cli, list(args))


def test_packaged_data_matches_the_generator():
    make_data = _load_script(os.path.join(EXAMPLE, "make_data.py"))
    for name, text in make_data.build().items():
        with open(os.path.join(EXAMPLE, name), newline="") as f:
            assert f.read() == text, "{} differs from make_data.py".format(name)


def test_demo_refuses_to_overwrite(tmp_path, monkeypatch):
    monkeypatch.chdir(str(tmp_path))
    (tmp_path / "run_eval.py").write_text("# mine\n")
    result = _ph("demo", "--example", "prompts")
    assert result.exit_code == 1
    assert "Refusing to overwrite" in result.output
    assert "run_eval.py" in result.output
    assert (tmp_path / "run_eval.py").read_text() == "# mine\n"
    # Nothing else was written either.
    assert sorted(os.listdir(str(tmp_path))) == ["run_eval.py"]


def test_make_data_check_works_in_the_demo_directory(tmp_path, monkeypatch,
                                                     capsys):
    """The copied generator checks the copied data, from wherever it runs."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("demo", "--example", "prompts").exit_code == 0
    make_data = _load_script(str(tmp_path / "make_data.py"))
    monkeypatch.chdir("/")
    assert make_data.main(["--check"]) == 0
    assert "Both files match the generator." in capsys.readouterr().out


def test_walkthrough_end_to_end(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(str(tmp_path))

    assert _ph("init").exit_code == 0
    result = _ph("demo", "--example", "prompts")
    assert result.exit_code == 0, result.output
    assert "Pinned prompt_compare.py as sha256:" in result.output

    for block_file in ("dev_block.yaml", "test_block.yaml"):
        result = _ph("blocks", "add", block_file)
        assert result.exit_code == 0, result.output

    # The development-set comparison the README quotes.
    explore_dev = _load_script(str(tmp_path / "explore_dev.py"))
    assert explore_dev.main() == 0
    dev_out = capsys.readouterr().out
    assert "B1           200          +0.0167      1.71" in dev_out
    assert "B2           200          +0.0450      4.62" in dev_out
    assert "B3           200          +0.0170      1.73" in dev_out

    # Three candidates tried, three explore rows, trial count 3.
    for n, name in enumerate(["B1", "B2", "B3"], start=1):
        result = _ph("explore", "--universe", "prompts",
                     "--blocks-touched", "prompts-dev-2026-10",
                     "--outcome", "{} vs A on dev".format(name))
        assert result.exit_code == 0, result.output
        assert "Trial count: {}".format(n) in result.output

    result = _ph("register", "hypothesis.yaml")
    assert result.exit_code == 0, result.output
    assert "Registered: {}".format(ENTRY_ID) in result.output

    result = _ph("fill", ENTRY_ID, "power_check")
    assert result.exit_code == 0, result.output
    assert "value : 0.578" in result.output

    # The one measurement on the held-out set.
    run_eval = _load_script(str(tmp_path / "run_eval.py"))
    assert run_eval.main() == 0
    eval_out = capsys.readouterr().out
    assert "mean B - A  : +0.0276" in eval_out
    assert "paired_t = 2.6587" in eval_out
    assert "p_value     : 0.0042 (one-sided)" in eval_out
    assert "trial_count : 3" in eval_out
    assert "scoring     : artifact" in eval_out

    manifests = os.path.join(str(tmp_path), ".proofhouse", "manifests")
    names = [n for n in os.listdir(manifests) if n.endswith(".yaml")]
    assert len(names) == 1
    with open(os.path.join(manifests, names[0])) as f:
        recorded = yaml.safe_load(f)["result"]
    assert recorded["statistic"] == "paired_t"
    assert round(float(recorded["value"]), 4) == 2.6587
    assert recorded["trial_count"] == 3
    assert recorded["n_effective"] == 200

    # The registered gate: t > 2.0. The verdict is PASS.
    result = _ph("gate", ENTRY_ID)
    assert result.exit_code == 0, result.output
    assert "verdict: PASS" in result.output

    # A second measurement of the held-out set is refused, and spends
    # nothing: the ledger does not grow.
    ledger_path = os.path.join(str(tmp_path), ".proofhouse", "ledger",
                               "ledger.jsonl")
    with open(ledger_path) as f:
        rows_before = f.read()
    assert run_eval.main() == 1
    again = capsys.readouterr().out
    assert again.startswith("REFUSED: Entry {} already recorded eval run".format(
        ENTRY_ID))
    with open(ledger_path) as f:
        assert f.read() == rows_before

    # No --catalog and no catalog in the project: verify reads the copy that
    # ships with the package, says so, and checks citations.
    result = _ph("verify")
    assert result.exit_code == 0, result.output
    assert "0 error(s), 1 warning(s), 0 unverifiable" in result.output
    assert "catalog: the copy that ships with proofhouse" in result.output
    assert "UNCHECKED" not in result.output
