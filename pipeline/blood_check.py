"""Run FreeFrame's optional Blood media checks in a disposable workspace."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.0.27"
REVISION = "1040d0f8c26e9f0783842ace4a436ffaced83796"
COMPILER = ROOT / "envs" / f"blood-{VERSION}" / "bin" / ("blood.exe" if os.name == "nt" else "blood")
SOURCE = ROOT / "work" / "_research" / "repos" / "anomalyco_blood"
PACKAGE = ROOT / "experiments" / "blood" / "freeframe"
WORKSPACE = 'Workspace { members: ["std", "pkg/timeline", "pkg/color", "freeframe"] }\n'


def run_checks(compiler, source, workspace):
    env = dict(os.environ, BLOOD_JOBS="1", BLOOD_CACHE_MAX_GB="1",
               BLOOD_CACHE_DIR=str(workspace.parent / f"freeframe-blood-{VERSION}-cache"))
    version = subprocess.check_output([compiler, "--version"], cwd=workspace, env=env, text=True).strip()
    if version.split()[:2] != ["blood", VERSION]:
        raise ValueError(f"Expected Blood {VERSION}, found {version}")
    print(version, flush=True)

    # Read the exact upstream tree, ignoring local edits and unrelated files.
    archive = workspace / "packages.zip"
    subprocess.run(["git", "-C", source, "archive", "--format=zip", "-o", archive,
                    REVISION, "std", "pkg/timeline", "pkg/color"], check=True)
    with zipfile.ZipFile(archive) as packages:
        packages.extractall(workspace)
    (workspace / "workspace.blood").write_text(WORKSPACE, encoding="utf-8")
    target = workspace / "freeframe"
    target.mkdir()
    for path in PACKAGE.glob("*.blood"):
        (target / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    for command in (["check"], ["test", "--engine", "vm"], ["lint"]):
        subprocess.run([compiler, *command, "freeframe"], cwd=workspace, env=env, check=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in {"prepare", "prepbench"}:
        import blood_prepare
        return blood_prepare.main(argv)
    if argv and argv[0] in {"freeze", "revise", "rebench"}:
        import blood_revision
        return blood_revision.main(argv)
    if argv and argv[0] in {"compare", "bench"}:
        import blood_compare
        raise SystemExit(blood_compare.main(argv))
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Use compare or bench to check revisions. Use freeze, revise or rebench for partial rendering. "
        "Use prepare or prepbench to process camera footage."))
    parser.add_argument("--compiler", type=Path, default=COMPILER, help="Blood 0.0.27 executable")
    parser.add_argument("--source", type=Path, default=SOURCE, help="Local Blood Git repository")
    args = parser.parse_args(argv)
    if not args.compiler.is_file():
        parser.error(f"Missing compiler at {args.compiler}. See experiments/blood/README.md")
    if not args.source.is_dir():
        parser.error(f"Missing source at {args.source}. See experiments/blood/README.md")
    try:
        with tempfile.TemporaryDirectory(prefix="freeframe-blood-") as scratch:
            run_checks(args.compiler.resolve(), args.source.resolve(), Path(scratch))
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Blood check failed. {error}\n")


if __name__ == "__main__":
    main()
