"""Command-line interface for dwccheck.

Subcommands:
  dwccheck check FILE [--format text|json|csv|html]
      Pre-flight check a Darwin Core occurrence file (CSV or TSV)
      or a Darwin Core Archive (.zip with meta.xml — its core
      occurrence file is checked) before upload to GBIF. Findings
      are printed with GBIF's own
      flag names (see `dwccheck flags`). Exit code 0 means no errors
      (warnings may still be present); 1 means at least one error was
      found; 2 means the file could not be checked at all.
  dwccheck flags
      List every flag this tool can emit, with GBIF's definition.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys

from . import __version__
from . import core
from .core import DwcError
from .report import build_html_report


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dwccheck",
        description="Pre-flight check a Darwin Core occurrence file "
                    "(CSV/TSV, or a Darwin Core Archive .zip) locally, "
                    "before upload to GBIF. Reports "
                    "the subset of GBIF's occurrence-issue flags that "
                    "can be decided from the file alone. Everything "
                    "runs offline; your file never leaves your machine.")
    sub = parser.add_subparsers(dest="command")
    chk = sub.add_parser(
        "check", help="check one occurrence file (CSV or TSV) or a "
                      "Darwin Core Archive (.zip)")
    chk.add_argument("file", help="the occurrence file or archive "
                                  "to check")
    chk.add_argument("--format", default="text",
                     choices=("text", "json", "csv", "html"),
                     help="report format (default: text); html writes "
                          "one self-contained shareable report page")
    sub.add_parser(
        "flags", help="list the flags dwccheck can emit, with "
                      "GBIF's definitions")
    return parser


def _finding_line(f):
    where = f"row {f.row}" if f.row else "file"
    term = f" [{f.term}]" if f.term else ""
    return f"{where}: {f.flag}{term} — {f.message}"


def _format_text(result):
    findings = result["findings"]
    summary = result["summary"]
    lines = []
    lines.append(f"file: {result['file']}")
    details = []
    if "archive" in result:
        info = result["archive"]
        details = info.get("extension_details", [])
        lines.append(f"archive core: {info['core']} "
                     "(Darwin Core Archive)")
        checked = [d["location"] for d in details]
        ext_sources = []
        for f in findings:
            if f.source and f.source not in ext_sources:
                ext_sources.append(f.source)
        if checked:
            lines.append("archive extensions checked: "
                         + ", ".join(checked))
        not_checked = [x for x in info["extensions"]
                       if x not in checked and x not in ext_sources]
        if not_checked:
            lines.append("archive extensions (not checked): "
                         + ", ".join(not_checked))
    lines.append(f"rows checked: {result['rows']} data rows, "
                 f"{len(result['columns'])} columns")
    core_findings = [f for f in findings if not f.source]
    if core_findings:
        lines.append("")
        for f in core_findings:
            lines.append(_finding_line(f))
    details_by_location = {d["location"]: d for d in details}
    sources = [d["location"] for d in details]
    for f in findings:
        if f.source and f.source not in sources:
            sources.append(f.source)
    for source in sources:
        lines.append("")
        lines.append(f"file: {result['file']} → {source}")
        detail = details_by_location.get(source)
        if detail is not None:
            lines.append(f"rows checked: {detail['rows']} data rows, "
                         f"{len(detail['columns'])} columns")
        for f in findings:
            if f.source == source:
                lines.append(_finding_line(f))
    if findings:
        lines.append("")
    lines.append(f"summary: {summary['errors']} error(s), "
                 f"{summary['warnings']} warning(s)")
    lines.append("result: FAIL — fix the errors before uploading to GBIF."
                 if summary["errors"]
                 else "result: PASS — no errors found."
                 if not findings else
                 "result: PASS — no errors (warnings above).")
    return "\n".join(lines)


def _format_json(result):
    payload = {
        "file": result["file"],
        "rows": result["rows"],
        **({"archive": result["archive"]} if "archive" in result
           else {}),
        "columns": result["columns"],
        "findings": [f.as_dict() for f in result["findings"]],
        "summary": result["summary"],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _format_csv(result):
    buf = io.StringIO()
    writer = csv.writer(buf)
    with_source = any(f.source for f in result["findings"])
    header = ["row", "flag", "severity", "term", "value", "message"]
    if with_source:
        header.append("source")
    writer.writerow(header)
    for f in result["findings"]:
        row = [f.row, f.flag, f.severity, f.term, f.value, f.message]
        if with_source:
            row.append(f.source)
        writer.writerow(row)
    return buf.getvalue().rstrip("\n")


def _format_html(result):
    summary = result["summary"]
    findings = [
        (f.severity,
         f.flag + (f" [{f.term}]" if f.term else ""),
         (f"row {f.row}: " if f.row else "file: ") + f.message
         + (f" (in {f.source})" if f.source else ""))
        for f in result["findings"]
    ]
    try:
        with open(result["file"], encoding="utf-8", errors="replace") as fh:
            artefact = fh.read(20000)
    except OSError:
        artefact = "(could not re-read the checked file)"
    verdict = "FAIL" if summary["errors"] else "PASS"
    return build_html_report(
        tool="dwccheck", version=__version__,
        repo_url="https://github.com/RakTikoo/dwccheck",
        verdict_label=verdict,
        verdict_class="invalid" if summary["errors"] else "valid",
        summary=(f"Checked {result['file']}: {result['rows']} data rows, "
                 f"{len(result['columns'])} columns — {summary['errors']} "
                 f"error(s), {summary['warnings']} warning(s)."),
        findings=findings,
        artefact_label="File checked",
        artefact_text=artefact)


def cmd_check(args):
    result = core.check_file(args.file)
    if args.format == "html":
        print(_format_html(result))
    elif args.format == "json":
        print(_format_json(result))
    elif args.format == "csv":
        print(_format_csv(result))
    else:
        print(_format_text(result))
    return 1 if result["summary"]["errors"] else 0


def cmd_flags(_args):
    for entry in core.flag_definitions():
        print(f"{entry['flag']} ({entry['severity']}, {entry['origin']})")
        print(f"    {entry['definition']}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return 2
    try:
        if args.command == "check":
            return cmd_check(args)
        if args.command == "flags":
            return cmd_flags(args)
    except DwcError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # user errors must never show a traceback
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
