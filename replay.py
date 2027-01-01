"""Compare the pinned directory walk on fresh synthetic text only."""
import argparse
from contextlib import chdir
from hashlib import sha256
import math
from pathlib import Path
import tempfile

ORIGINAL = "f50aa58832f8e843571411762c0e0fcaa44f2a99766b457e6e8e17b2c9145fba"
CHANGED = "9a0586c6228081a840f90cd1c429279ee4afbcf7c4d82d939908fdfc638c613f"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="Scratch tree containing token_meter/cli.py")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions to run the checks")
    root = args.tree.resolve()
    raw = (root / "token_meter/cli.py").read_bytes().replace(b"\r\n", b"\n")
    digest = sha256(raw).hexdigest()
    fixed = digest == CHANGED
    if not fixed and digest != ORIGINAL:
        raise SystemExit("Supply the pinned revision or the exact patch")
    source = "\n".join(raw.decode().splitlines()[14:53 if fixed else 52])
    namespace = {"math": math, "Path": Path}
    exec(compile(source, "reviewed walk and estimate", "exec"), namespace)
    collect = namespace["collect_text"]
    estimate = namespace["estimate_tokens"]
    if not callable(collect) or not callable(estimate):
        raise TypeError("Missing functions")

    def result(path: Path):
        pair = collect(path)
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise AssertionError("Expected text and count")
        text, count = pair
        assert "excluded" not in text
        return count, estimate(text)

    # Deliberately use an absolute path and a relative path to the same directory.
    with tempfile.TemporaryDirectory(dir=root) as temp:
        home = Path(temp)
        project = home / "build" / "prompts"
        (project / "nested").mkdir(parents=True)
        (project / "a.txt").write_text("first short example", encoding="utf8")
        (project / "nested/b.txt").write_text("second short example", encoding="utf8")
        (project / "node_modules").mkdir()
        (project / "node_modules/ignored.txt").write_text("excluded", encoding="utf8")
        with chdir(project.parent):
            relative = result(Path("prompts"))
            absolute = result(project)
            assert relative[0] == 2
            assert absolute == (relative if fixed else (0, 0))
            assert result(project / "a.txt")[0] == 1

        with chdir(home):
            chosen = Path("dist")
            chosen.mkdir()
            (chosen / "data.txt").write_text("keep", encoding="utf8")
            assert result(chosen)[0] == int(fixed)
            group = Path("regular")
            group.mkdir()
            (group / "build").write_text("keep", encoding="utf8")
            (group / "dist").mkdir()
            (group / "dist/generated.txt").write_text("excluded", encoding="utf8")
            assert result(group)[0] == int(fixed)
            (group / "ok.txt").write_text("keep", encoding="utf8")
            assert result(group)[0] == 1 + int(fixed)
        print("patched:", fixed, "relative(files, estimate):", relative,
              "absolute(files, estimate):", absolute)


if __name__ == "__main__":
    main()
