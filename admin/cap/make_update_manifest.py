#!/usr/bin/env python3
"""Generate notification-only Nextcloud CAP update manifest for a verified GitHub release."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

def manifest(upstream: str, cap_build: int) -> bytes:
    if not re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{1,2}", upstream, re.ASCII):
        raise ValueError("expected an upstream version like 35.0.6")
    if any(int(x) > 99 for x in upstream.split(".")) or not 1 <= cap_build <= 99999:
        raise ValueError("invalid CAP build")
    root = ET.Element("owncloudclient")
    ET.SubElement(root, "version").text = f"{upstream}.{cap_build}"
    ET.SubElement(root, "versionstring").text = f"Nextcloud CAP Edition {upstream}-cap.{cap_build}"
    ET.SubElement(root, "web").text = "https://github.com/capskov/desktop/releases"
    ET.SubElement(root, "downloadurl")
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream")
    parser.add_argument("cap_build", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(manifest(args.upstream, args.cap_build))
