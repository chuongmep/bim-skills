# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check an issue folder against the document register before a transmittal goes out.

Finds register lines without a file, files not on the register, two files (two
revisions) of one document, a revision in the file name that differs from the register,
formats on the register that are missing from the folder, one document on several register
lines that disagree or repeat, register lines without a number, empty (0-byte) files, Windows
copies (``name (1).pdf``), and register lines with suitability ``S0`` (work in progress,
never issued) or, with ``--allowed-status``, any code outside the project list.

File names are matched by document number: ``<document_number>`` optionally followed by
a separator and the revision (``PRJ01-ABC-ZZ-01-DR-A-0001.pdf``,
``PRJ01-ABC-ZZ-01-DR-A-0001-P02.pdf``, ``..._P02.pdf``, ``... [P02].pdf``). A name without a
revision is valid (ISO 19650 names keep it as metadata): those files are counted in a note on
stderr, because their revision was not compared. Use ``--require-revision`` when the project
puts the revision in the file name. The register is a
CSV with at least ``document_number`` and ``revision``; an optional ``format`` column
lists the expected extensions (``pdf``, ``pdf;dwg``) and an optional ``status_code`` column
the suitability code (checked against ``--allowed-status``). See
assets/document-register.csv. The register may be UTF-8 (BOM optional), UTF-16 with BOM or
cp1252.

``--manifest out.csv`` writes every file in the folder with its size and SHA-256 checksum
(and the document number it matched): attach it to the transmittal as proof of exactly
which bytes were issued.

Examples::

    uv run scripts/check_issue_set.py issue-folder/ document-register.csv
    uv run scripts/check_issue_set.py issue-folder/ register.csv --format json
    uv run scripts/check_issue_set.py issue-folder/ register.csv --allowed-status S1 S2 S3 S4 A1 A2
    uv run scripts/check_issue_set.py issue-folder/ register.csv --manifest transmittal-manifest.csv

Exit codes: 0 folder and register match, 1 problems found, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

SEPARATORS = re.compile(r"^[\s_\-.\[(]+|[\s\])]+$")
IGNORED = {"thumbs.db", ".ds_store", "desktop.ini"}
COPY_SUFFIX = re.compile(r"\s\((\d+)\)$")  # Explorer's "name (1).pdf"
NEVER_ISSUED = {"S0"}


class InputError(Exception):
    """Reported on stderr with exit code 2."""


def read_text(path: Path) -> str:
    """UTF-8 (BOM optional), UTF-16 with BOM, else cp1252; NFC-normalised."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise InputError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


def read_register(path: Path) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(read_text(path)))
    fields = [f.strip().lower() for f in reader.fieldnames or []]
    if "document_number" not in fields or "revision" not in fields:
        raise InputError(f"{path}: needs the columns document_number and revision")
    rows = []
    for raw in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if any(row.values()):
            rows.append(row | {"_line": str(reader.line_num)})
    return rows


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_manifest(folder: Path, register: list[dict[str, str]], out: Path) -> int:
    """File, size and SHA-256 of every file in the folder; returns the number of files."""
    numbers = sorted({r["document_number"] for r in register} - {""}, key=len, reverse=True)
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name.lower() not in IGNORED)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "bytes", "sha256", "document_number"])
        for path in files:
            number, _ = match(path.stem, numbers)
            writer.writerow(
                [path.relative_to(folder).as_posix(), path.stat().st_size, sha256(path), number or ""]
            )
    return len(files)


def match(stem: str, numbers: list[str]) -> tuple[str | None, str]:
    """(document number, revision suffix) for a file stem; longest number wins."""
    stem = unicodedata.normalize("NFC", stem)
    for number in numbers:  # sorted longest first
        if stem.upper().startswith(number.upper()):
            rest = stem[len(number) :]
            if rest and rest[0].isalnum():
                continue  # "...-0001" must not match "...-00012"
            return number, SEPARATORS.sub("", rest)
    return None, ""


def formats(row: dict[str, str]) -> list[str]:
    return [e.strip().lower().lstrip(".") for e in re.split(r"[;,/ ]+", row.get("format", "")) if e.strip()]


def merge_register(register: list[dict[str, str]]) -> tuple[dict[str, dict[str, str]], list[dict[str, str]]]:
    """One row per document number, and the problems of the register itself.

    Lines that split one document by format (same revision) are one document. When lines
    disagree or repeat they are reported, and the last revision is used.
    """
    merged: dict[str, dict[str, str]] = {}
    spelling: dict[str, str] = {}
    problems = []
    for row in register:
        number = row["document_number"]
        if not number:
            text = f"register line {row['_line']} has no document_number"
            problems.append({"problem": text, "document": "", "file": ""})
            continue
        number = spelling.setdefault(number.upper(), number)
        before = merged.get(number)
        merged[number] = dict(row)
        if before is None:
            continue
        old, new = formats(before), formats(row)
        revisions = [before["revision"], row["revision"]]
        if revisions[0].upper() != revisions[1].upper() or not (old and new) or set(old) & set(new):
            text = f"several register lines (revisions {', '.join(r or '-' for r in revisions)})"
            problems.append({"problem": text, "document": number, "file": ""})
        merged[number]["format"] = ";".join(old + new)
    return merged, problems


def check(
    folder: Path,
    register: list[dict[str, str]],
    allowed_status: list[str] | None = None,
    require_revision: bool = False,
    notes: list[str] | None = None,
) -> list[dict[str, str]]:
    """The problems; what could not be compared is appended to ``notes``."""
    by_number, problems = merge_register(register)
    numbers = sorted(by_number, key=len, reverse=True)
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name.lower() not in IGNORED)
    no_revision = 0
    found: dict[str, list[tuple[Path, str]]] = defaultdict(list)
    allowed = {s.upper() for s in allowed_status or []}
    for row in register:
        if not row["document_number"]:
            continue
        code = row.get("status_code", "").upper()
        if code in NEVER_ISSUED:
            problems.append(
                {
                    "problem": f"status {code} is work in progress, not for issue",
                    "document": row["document_number"],
                    "file": "",
                }
            )
        elif allowed and code not in allowed:
            problems.append(
                {
                    "problem": f"status {code or '(empty)'} not in the allowed list",
                    "document": row["document_number"],
                    "file": "",
                }
            )
    for path in files:
        if path.stat().st_size == 0:
            problems.append(
                {"problem": "empty file (0 bytes)", "document": "", "file": str(path.relative_to(folder))}
            )
        copy = COPY_SUFFIX.search(path.stem)
        if copy:
            problems.append(
                {
                    "problem": f"duplicate copy (' ({copy.group(1)})' suffix)",
                    "document": "",
                    "file": str(path.relative_to(folder)),
                }
            )
            continue
        number, revision = match(path.stem, numbers)
        if number is None:
            problems.append(
                {"problem": "not on register", "document": "", "file": str(path.relative_to(folder))}
            )
            continue
        found[number].append((path, revision))
    for number, row in by_number.items():
        hits = found.get(number, [])
        rel = lambda p: str(p.relative_to(folder))  # noqa: E731
        if not hits:
            problems.append({"problem": "missing file", "document": number, "file": ""})
            continue
        revisions = {rev for _, rev in hits if rev}
        if len(revisions) > 1:
            problems.append(
                {
                    "problem": f"several revisions in the set: {', '.join(sorted(revisions))}",
                    "document": number,
                    "file": "; ".join(rel(p) for p, _ in hits),
                }
            )
        for path, rev in hits:
            register_rev = row.get("revision", "")
            if not register_rev:
                if rev:
                    problems.append(
                        {
                            "problem": f"revision {rev} in file name, register has no revision",
                            "document": number,
                            "file": rel(path),
                        }
                    )
            elif not rev:
                no_revision += 1
                if not require_revision:
                    continue
                problems.append(
                    {
                        "problem": f"revision missing in file name, register says {register_rev}",
                        "document": number,
                        "file": rel(path),
                    }
                )
            elif rev.upper() != register_rev.upper():
                problems.append(
                    {
                        "problem": f"revision {rev} in file name, register says {register_rev}",
                        "document": number,
                        "file": rel(path),
                    }
                )
        present = {p.suffix.lower().lstrip(".") for p, _ in hits}
        for ext in dict.fromkeys(formats(row)):
            if ext not in present:
                problems.append({"problem": f"no .{ext} file", "document": number, "file": ""})
        per_ext: dict[str, list[Path]] = defaultdict(list)
        for path, _ in hits:
            per_ext[path.suffix.lower()].append(path)
        for ext, paths in per_ext.items():
            if len(paths) > 1 and len(revisions) <= 1:
                problems.append(
                    {
                        "problem": f"{len(paths)} {ext} files for one document",
                        "document": number,
                        "file": "; ".join(rel(p) for p in paths),
                    }
                )
    blank = [number for number, row in by_number.items() if not row["revision"]]
    if notes is not None:
        if no_revision and not require_revision:
            notes.append(
                f"{no_revision} file name(s) carry no revision, so it was not compared with the register "
                "(check the CDE metadata or title block; --require-revision makes this a problem)"
            )
        if blank:
            notes.append(f"{len(blank)} register line(s) have no revision: {', '.join(blank)}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="the folder of files to issue")
    parser.add_argument("register", type=Path, help="document register CSV")
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    parser.add_argument(
        "--manifest",
        type=Path,
        help="write file, bytes, SHA-256 and document number of every file to this CSV",
    )
    parser.add_argument(
        "--allowed-status",
        nargs="+",
        metavar="CODE",
        help="suitability codes allowed in this issue (register column status_code); S0 is always flagged",
    )
    parser.add_argument(
        "--require-revision",
        action="store_true",
        help="a file name without the revision is a problem (default: a note, the revision is metadata)",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.folder.is_dir():
        print(f"error: {args.folder} is not a folder", file=sys.stderr)
        return 2
    try:
        register = read_register(args.register)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not register:
        print(f"error: {args.register} has no document rows", file=sys.stderr)
        return 2
    notes: list[str] = []
    problems = check(args.folder, register, args.allowed_status, args.require_revision, notes)
    for note in notes:
        print(f"note: {note}", file=sys.stderr)
    if args.manifest:
        count = write_manifest(args.folder, register, args.manifest)
        print(f"wrote {args.manifest} ({count} file(s) with SHA-256)", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(problems, indent=2))
    elif args.format == "csv":
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=["problem", "document", "file"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(problems)
        print(out.getvalue(), end="")
    elif problems:
        for p in problems:
            print(f"{p['problem']:<45} {p['document']:<32} {p['file']}")
        print(f"\n{len(problems)} problem(s) in {len(register)} register line(s)")
    else:
        print(f"OK: {len(register)} register line(s) match the folder")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
