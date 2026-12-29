"""Refresh cumulative PyPI downloads from Pepy's public exact-count SVG badges."""
from datetime import datetime, timezone
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

PACKAGES = [
    "trainlens",
    "astscribe",
    "lastlight",
    "lispyn",
    "emdashify",
    "context-dedup",
    "evidenceflow",
    "rag-chunk-audit",
    "embedding-drift-lite",
    "parametricbench",
    "promptshield-llm",
    "metaclean-vlm",
    "visual-patch-audit",
    "vlm-occlusion",
    "vlm-prior-probe",
    "matplotlib-dark",
    "egypttranslit",
    "text-to-music-prompt-structurer",
    "maverick-ai",
    "portable-llm-context",
    "boxtrail",
    "nexo-agent-protocol",
    "spectralaudit",
    "openai-image-token-counter",
    "scriptobello",
]
NEW_PACKAGES = {"scriptobello"}
ROOT = Path(__file__).resolve().parents[1]
START = "<!-- PYPI-DOWNLOADS:START -->"
END = "<!-- PYPI-DOWNLOADS:END -->"


def downloads(package):
    query = urlencode({"period": "total", "units": "none", "left_text": "Downloads"})
    url = f"https://api.pepy.tech/personalized-badge/{package}?{query}"
    for attempt in range(3):
        try:
            request = Request(url, headers={"User-Agent": "edujbarrios-profile-stats/1.0"})
            with urlopen(request, timeout=25) as response:
                svg = ET.fromstring(response.read(65536))
            if svg.tag.split("}")[-1] != "svg":
                raise ValueError("Expected SVG badge")
            values = set()
            for node in svg.iter():
                if node.tag.split("}")[-1] != "text":
                    continue
                value = "".join(node.itertext()).strip()
                if re.fullmatch(r"[0-9]+(?:[, ]?[0-9]{3})*", value):
                    values.add(int(value.replace(",", "").replace(" ", "")))
            if len(values) != 1:
                raise ValueError(f"Expected one exact download count; got {values}")
            return values.pop()
        except (OSError, ValueError, ET.ParseError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def main():
    # Keep verified totals fail-closed. A new package that Pepy does not
    # recognize yet may be listed as pending, but never counted as zero.
    report_path = ROOT / "PYPI_DOWNLOADS.md"
    previous_report = report_path.read_text(encoding="utf-8")
    counts = {}
    pending = []
    for package in PACKAGES:
        try:
            counts[package] = downloads(package)
        except (OSError, ValueError, ET.ParseError) as exc:
            previously_verified = re.search(
                rf"^\| \[{re.escape(package)}\]\(https://pepy\.tech/projects/[^)]+\) \| [\d,]+ \|$",
                previous_report, re.MULTILINE,
            )
            if (package in NEW_PACKAGES and not previously_verified
                    and isinstance(exc, HTTPError) and exc.code == 404):
                pending.append(package)
                print(f"Pending Pepy data for {package}: HTTP 404")
                continue
            raise RuntimeError(f"Unable to verify Pepy downloads for {package}: {exc}") from exc
    total = sum(counts.values())
    if total <= 0:
        raise ValueError("Unexpected zero total")
    date = datetime.now(timezone.utc).date().isoformat()
    path = ROOT / "README.md"
    readme = path.read_text(encoding="utf-8")
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("Missing or duplicate README markers")
    section = (
        START + "\n<p align=\"center\">\n"
        f'  Creator and maintainer of open-source tools with <strong>{total:,} cumulative PyPI downloads</strong> '
        'across ' + str(len(counts)) + ' packages, according to <a href="https://pepy.tech/">pepy.tech</a>. '
        '<a href="https://github.com/edujbarrios/edujbarrios/blob/main/PYPI_DOWNLOADS.md">Statistics</a>.'
        + (' Awaiting verified Pepy data for ' + ', '.join(
            f'<a href="https://pepy.tech/projects/{name}">{name}</a>' for name in pending
        ) + '; not included in the total.' if pending else '')
        + "\n</p>\n" + END
    )
    before, remainder = readme.split(START, 1)
    _, after = remainder.split(END, 1)
    report = [
        "# PyPI download statistics", "",
        f"Snapshot: {date} UTC. Total: **{total:,}** across {len(counts)} packages.", "",
        "All-time download events reported by Pepy.tech, including automated downloads. Not unique users or confirmed usage.", "",
        "| Package | Downloads |", "| --- | ---: |",
    ]
    report.extend(f"| [{name}](https://pepy.tech/projects/{name}) | {count:,} |"
                  for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])))
    report.extend(f"| [{name}](https://pepy.tech/projects/{name}) | Pending (Pepy HTTP 404) |"
                  for name in pending)
    if pending:
        report.extend(["", "Pending packages are not included in the verified total."])
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    path.write_text(before + section + after, encoding="utf-8")
    print(f"Verified total: {total:,} downloads across {len(counts)} packages")


if __name__ == "__main__":
    main()
