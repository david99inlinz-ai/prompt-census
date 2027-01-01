# Prompt Census

See which files a directory estimate actually covered. Prompt Census starts at
the path you selected, prunes ignored child folders, and reports incomplete
reads separately. A parent directory named `build` cannot turn a populated
project into a zero-file result.

Python 3.11+ with the standard library. The CLI reads one explicit local path,
writes JSON to stdout and makes no network requests. It does not send prompts
or look up prices.

## Try it

Run from this checkout:

```sh
python prompt_census.py examples
python prompt_census.py examples --summary --chars-per-token 3
python -m unittest test_prompt_census
```

The first two commands count the same two files. The divisor changes only
the rough token estimate. `--summary` omits file names and lists of paths.
By default, paths in the JSON are relative to the selection and can disclose
local names. Neither mode prints file contents.

## Reading the result

- `complete` means at least one regular file was fully decoded and no problems
  occurred, subject to the documented directory exclusions. A readable empty
  file is valid. An empty or entirely ignored directory is incomplete.
- `entries` gives per-file counts. `skipped_directories` identifies intentional
  exclusions. `problems` identifies unreadable files, invalid UTF-8, NUL bytes,
  links, reparse points and other unsupported entries. No bytes from a failed
  file are counted. An incomplete result contains partial totals.
- `bytes` counts the raw UTF-8 file bytes, including a leading UTF-8 BOM.
  `characters` counts decoded Unicode code points after removing that BOM.
  CRLF remains two code points. `words` counts whitespace-separated runs per
  file. Text is decoded incrementally in 64 KiB blocks.
- `estimated_tokens` is the sum of per-file character counts divided by the
  chosen positive integer and rounded up per file. The default divisor is 4.
  This heuristic is not a tokenizer or a billing calculation. It can differ
  substantially for code, CJK text, punctuation and different models. It
  excludes filenames, separators, chat templates and other prompt overhead.

Exit 0 is a complete inventory. Exit 1 is incomplete and includes a JSON
report. Exit 2 indicates a bad argument or unavailable root. A missing path
is never interpreted as text to estimate.

## Selection rules

A selected file is read directly. A selected directory is entered even when
it is named `build` or `dist`. Under that root, exact directory names
`.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `dist` and `build`
are pruned. A file named `build` is still a file. There is no automatic
.gitignore processing. Use an ordinary, stable local directory containing
only material you intend to count. This is a coverage inventory, not a
format detector. Some binary data can look like valid text.

```python
from pathlib import Path
from prompt_census import scan

report = scan(Path("examples"))
assert report["complete"] and report["files"] == 2
print(report["characters"], report["estimated_tokens"])
```

[Original path discrepancy and optional patch](REPLAY.md) · [License](LICENSE) · [Attribution](NOTICE)
