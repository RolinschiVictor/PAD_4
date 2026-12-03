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
    args = parser.parse_args()
    REPORT.unlink(missing_ok=True)
    run = subprocess.run([
        args.maven, "-B", "-ntp", "-pl", "smart-proxy", "-am", "-Dtest=Lab4UnitTest",
        "-Dsurefire.failIfNoSpecifiedTests=false", "test",
    ], cwd=ROOT)
    tests = ET.parse(REPORT).findall("testcase") if REPORT.exists() else []
    results = []
    labels = {"failure": "FAIL", "error": "ERROR", "skipped": "SKIPPED"}
    for case in tests:
        result = next((labels[node.tag] for node in case if node.tag in labels), "PASS")
        results.append(result)
        print(f"{result} {case.attrib['name']}")
    if len(results) != 5:
        print(f"Expected 5 Lab 4 unit tests, found {len(results)}.")
    return run.returncode or int(results != ["PASS"] * 5)


if __name__ == "__main__":
    raise SystemExit(main())
