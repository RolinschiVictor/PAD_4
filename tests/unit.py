"""Run the five Lab 4 unit tests and print each Surefire result."""

import argparse
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "smart-proxy/target/surefire-reports/TEST-com.lab3.proxy.shard.Lab4UnitTest.xml"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven", default="mvn")
    parser.add_argument("--test", help="Run the named method in Lab4UnitTest.")
    args = parser.parse_args()
    selector = f"Lab4UnitTest#{args.test}" if args.test else "Lab4UnitTest"
    expected_count = 1 if args.test else 5
    REPORT.unlink(missing_ok=True)
    run = subprocess.run([
        args.maven, "-B", "-ntp", "-pl", "smart-proxy", "-am", f"-Dtest={selector}",
        "-Dsurefire.failIfNoSpecifiedTests=false", "test",
    ], cwd=ROOT)
    tests = ET.parse(REPORT).findall("testcase") if REPORT.exists() else []
    results = []
    labels = {"failure": "FAIL", "error": "ERROR", "skipped": "SKIPPED"}
    for case in tests:
        result = next((labels[node.tag] for node in case if node.tag in labels), "PASS")
        results.append(result)
        print(f"{result} {case.attrib['name']}")
    if len(results) != expected_count:
        print(f"Expected {expected_count} Lab 4 unit tests, found {len(results)}.")
    return run.returncode or int(results != ["PASS"] * expected_count)


if __name__ == "__main__":
    raise SystemExit(main())
