"""Usage: python scan_cli.py data/sample.pdf [--json out.json]"""
import json
import sys

from app.scanner import scan_pdf

ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    findings = scan_pdf(sys.argv[1])
    findings.sort(key=lambda f: (ORDER[f.risk], f.page))
    print(f"\nSafeDoc AI scan: {sys.argv[1]}")
    print(f"Total findings: {len(findings)}\n")
    for f in findings:
        print(f"  Page {f.page:<3} {f.risk:<9} {f.category:<15} {f.masked}")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        with open(out, "w") as fh:
            json.dump([f.to_dict() for f in findings], fh, indent=2)
        print(f"\nSaved masked report to {out}")


if __name__ == "__main__":
    main()
