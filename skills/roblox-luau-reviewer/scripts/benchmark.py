#!/usr/bin/env python3
"""Measure the scanner on labelled scripts: how many planted problems it finds, and how many
Critical, High, or Medium leads it raises on safe code.

Usage: python3 benchmark.py            (run from anywhere)
bad/ files carry "-- EXPECT ID" on the first lines; good/ files must stay quiet.
Exit code 1 when a planted problem is missed or a good file raises a Critical or High lead.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_luau  # noqa: E402

CASES = Path(__file__).resolve().parent.parent / "evals" / "benchmark"


def leads_by_file(folder: Path) -> dict:
    found = defaultdict(list)
    for _, file, line, rule, severity, message in scan_luau.scan_all(sorted(folder.glob("*.luau"))):
        found[Path(file).name].append((rule, severity, line, message))
    return found


def main() -> int:
    missed, planted = [], 0
    bad = leads_by_file(CASES / "bad")
    for path in sorted((CASES / "bad").glob("*.luau")):
        for rule in re.findall(r"-- EXPECT ([A-Z]+-\d+)", path.read_text()):
            planted += 1
            if rule not in {lead[0] for lead in bad[path.name]}:
                missed.append(f"{path.name}: {rule}")
    good = leads_by_file(CASES / "good")
    count = len(list((CASES / "good").glob("*.luau")))
    alarms = [(name, *lead) for name, leads in good.items() for lead in leads if lead[1] != "Low"]
    serious = [alarm for alarm in alarms if alarm[2] in ("Critical", "High")]
    print(f"found {planted - len(missed)} of {planted} planted problems; {len(alarms)} false alarms in {count} safe files ({len(serious)} serious)")
    for item in missed:
        print(f"  MISSED {item}")
    for name, rule, severity, line, message in alarms:
        print(f"  FALSE {name}:{line} {rule} [{severity}] {message[:90]}")
    return 1 if missed or serious else 0


if __name__ == "__main__":
    sys.exit(main())
