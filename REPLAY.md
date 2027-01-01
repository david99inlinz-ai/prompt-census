# Same files, different paths

The [pinned Token Meter collector](https://github.com/RodolfoNavarro4251/token-meter/blob/d55139cecfa82d2c9f217255fb368527e9344b79/token_meter/cli.py#L34-L52)
uses all components of a path when checking for ignored directory names.
This includes ancestors outside the user's selection and the file name itself.

From the directory `build`, consider selecting `prompts` and then selecting its
absolute path. Both refer to the same two text files. The fixture also includes
an excluded child folder named `node_modules`.

| Selected path | Original files / estimate | Patched files / estimate |
| --- | ---: | ---: |
| Relative path to prompts | 2 / 9 | 2 / 9 |
| Absolute path containing the build ancestor | 0 / 0 | 2 / 9 |

Those estimates come from the original formula on both sides of the
comparison. The standalone tool uses its own documented divisor and reports
10 for the same two strings without trailing line breaks. The example files
in this repository have one trailing LF each and give 11 with the default
divisor. **File coverage** is the regression measured here.

The [patch](root-scope.patch) checks only parent directories strictly below
the selection. Explicitly selected roots called `dist` and regular files
called `build` also work. The patch keeps upstream handling of encoding errors
and its recursive traversal. The independent tool prunes excluded directories
and marks decoding and I/O errors as incomplete.

## Reproduce on synthetic files

Use Python 3.11+ with Git. Place only the original `token_meter/cli.py`
from [commit d55139cecfa82d2c9f217255fb368527e9344b79](https://github.com/RodolfoNavarro4251/token-meter/commit/d55139cecfa82d2c9f217255fb368527e9344b79) at its relative path under a fresh
scratch directory. Use LF endings. Run from the Prompt Census checkout.
This example is for a POSIX shell:

```sh
set -e
root=/path/to/disposable-tree
patch_file="$PWD/root-scope.patch"
python replay.py "$root"
git -C "$root" -c core.autocrlf=false apply --check "$patch_file"
git -C "$root" -c core.autocrlf=false apply "$patch_file"
trap 'git -C "$root" -c core.autocrlf=false apply --reverse "$patch_file"' EXIT
python replay.py "$root"
```

The replay verifies the full source SHA-256 after normalizing CRLF to LF.
It evaluates lines 15–52 (15–53 after patching) in isolation. Only the
ignore list, estimator and collector are selected. It does not invoke the
upstream CLI, price table, billing APIs or model endpoints.

- Original `f50aa58832f8e843571411762c0e0fcaa44f2a99766b457e6e8e17b2c9145fba`
- Patched `9a0586c6228081a840f90cd1c429279ee4afbcf7c4d82d939908fdfc638c613f`

The original hash was checked again after reversing the local patch.
