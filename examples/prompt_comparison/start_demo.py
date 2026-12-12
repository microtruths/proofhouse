"""Set up the prompt-comparison example in the current directory.

Copies the comparison artifact, both data files, both block files and the
two scripts here, then pins the artifact by hash into hypothesis.yaml.
After this, every step is a plain command you can read in the README.

Run it from an empty directory (not from inside examples/prompt_comparison):

    mkdir prompt-demo && cd prompt-demo
    python /path/to/proofhouse/examples/prompt_comparison/start_demo.py
"""

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COPIED = ["prompt_compare.py", "dev_scores.csv", "test_scores.csv",
          "dev_block.yaml", "test_block.yaml", "explore_dev.py",
          "run_eval.py"]
WRITTEN = "hypothesis.yaml"
TEMPLATE = "hypothesis.template.yaml"


def main():
    dest = os.getcwd()
    if os.path.abspath(dest) == HERE:
        print("Run this from an empty demo directory, not from inside "
              "examples/prompt_comparison.")
        return 1

    existing = [f for f in COPIED + [WRITTEN]
                if os.path.exists(os.path.join(dest, f))]
    if existing:
        print("Refusing to overwrite files already here: {}".format(
            ", ".join(existing)))
        print("Start the example in an empty directory.")
        return 1

    for name in COPIED:
        shutil.copyfile(os.path.join(HERE, name), os.path.join(dest, name))

    # The pin: path plus sha256 of the artifact as it is right now. The
    # runner refuses to execute any file whose hash differs from this.
    from proofhouse.core.artifact_pin import create_implementation_pin
    pin = create_implementation_pin("prompt_compare.py")

    with open(os.path.join(HERE, TEMPLATE)) as f:
        text = f.read()
    text = text.replace("PIN_PATH", pin["path"]).replace(
        "PIN_SHA256", pin["sha256"])
    with open(os.path.join(dest, WRITTEN), "w") as f:
        f.write(text)

    print("Example files written to {}".format(dest))
    for name in COPIED + [WRITTEN]:
        print("  {}".format(name))
    print("Pinned prompt_compare.py as {}".format(pin["sha256"]))
    print("\nNext (after `proofhouse init`, if you have not run it here yet):")
    print("  proofhouse blocks add dev_block.yaml")
    print("  proofhouse blocks add test_block.yaml")
    print("  python explore_dev.py")
    print("  proofhouse explore --universe prompts  (once per candidate)")
    print("  proofhouse register hypothesis.yaml")
    print("  proofhouse fill H-2026-PROMPT power_check")
    print("  python run_eval.py")
    print("  proofhouse gate H-2026-PROMPT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
