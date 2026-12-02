"""Render editable Graphviz diagrams and check public prose and relative links."""
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET


def main():
    root=Path(__file__).resolve().parents[1]
    docs=root/"docs"
    for dot in sorted((docs/"diagrams").glob("*.dot")):
        rendered=dot.with_suffix(".svg")
        subprocess.run(["dot","-Tsvg",str(dot),"-o",str(rendered)],check=True)
        image=ET.parse(rendered).getroot()
        if not image.tag.endswith("svg") or not image.attrib.get("viewBox"):
            raise ValueError(f"malformed diagram {rendered.name}")
    for doc in [root/"README.md",*docs.rglob("*.md")]:
        source=doc.read_text()
        if any(c in source for c in ("\u2014",)):
            raise ValueError(f"forbidden punctuation in {doc.name}")
        for href in re.findall(r"\]\(([^) ]+)\)", source):
            if "://" in href or href.startswith("#"):
                continue
            if not (doc.parent/href.split("#")[0]).exists():
                raise ValueError(f"broken relative link in {doc.name}: {href}")
    print("Rendered and validated",len(list((docs/"diagrams").glob("*.svg"))),"diagrams")


if __name__=="__main__":
    main()
