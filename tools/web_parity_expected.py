"""Generate expected checker results (CPython) for the web parity run.

Usage: python3 tools/web_parity_expected.py > /tmp/dwccheck-expected.json
The Node script tools/web_parity.mjs runs the same files through the
browser package (docs/py/, via Pyodide) and compares exactly.

Corpus: the repo's example files, plus two generated inputs written to
/tmp/dwccheck-parity/ — a TSV occurrence file and a small Darwin Core
Archive (zip with meta.xml, a core file and one occurrence extension) —
so the archive path the web checker offers is parity-covered too.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dwccheck import core  # noqa: E402

GEN = Path("/tmp/dwccheck-parity")
GEN.mkdir(parents=True, exist_ok=True)

HEADER = ("occurrenceID,basisOfRecord,scientificName,eventDate,"
          "decimalLatitude,decimalLongitude,countryCode")
ROWS = [
    "urn:x:1,PreservedSpecimen,Quercus robur,2019-05-14,48.8566,2.3522,FR",
    "urn:x:2,sighting,Panthera leo,2021-02-30,-1.4061,36.9541,KE",
    "urn:x:2,PreservedSpecimen,Panthera leo,2021-08-03,-1.4061,36.9541,KE",
]
tsv = (GEN / "occurrences.tsv")
tsv.write_text("\t".join(HEADER.split(",")) + "\n"
               + "\n".join("\t".join(r.split(",")) for r in ROWS) + "\n",
               encoding="utf-8")

META = """<?xml version="1.0" encoding="UTF-8"?>
<archive xmlns="http://rs.tdwg.org/dwc/text/">
  <core encoding="UTF-8" linesTerminatedBy="\\n" fieldsTerminatedBy=","
        fieldsEnclosedBy="&quot;" ignoreHeaderLines="1"
        rowType="http://rs.tdwg.org/dwc/terms/Occurrence">
    <files><location>occurrence.txt</location></files>
    <id index="0"/>
    <field index="1" term="http://rs.tdwg.org/dwc/terms/basisOfRecord"/>
    <field index="2" term="http://rs.tdwg.org/dwc/terms/scientificName"/>
    <field index="3" term="http://rs.tdwg.org/dwc/terms/eventDate"/>
    <field index="4" term="http://rs.tdwg.org/dwc/terms/decimalLatitude"/>
    <field index="5" term="http://rs.tdwg.org/dwc/terms/decimalLongitude"/>
    <field index="6" term="http://rs.tdwg.org/dwc/terms/countryCode"/>
  </core>
  <extension encoding="UTF-8" linesTerminatedBy="\\n" fieldsTerminatedBy=","
        fieldsEnclosedBy="&quot;" ignoreHeaderLines="1"
        rowType="http://rs.tdwg.org/dwc/terms/Occurrence">
    <files><location>extra.txt</location></files>
    <coreid index="0"/>
    <field index="1" term="http://rs.tdwg.org/dwc/terms/scientificName"/>
    <field index="2" term="http://rs.tdwg.org/dwc/terms/eventDate"/>
  </extension>
</archive>
"""
core_txt = HEADER + "\n" + "\n".join(ROWS) + "\n"
ext_txt = ("occurrenceID,scientificName,eventDate\n"
           "urn:x:1,Quercus robur,2019-05-14\n"
           "urn:x:9,Unknown species,not-a-date\n")
archive = GEN / "dwca.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("meta.xml", META)
    zf.writestr("occurrence.txt", core_txt)
    zf.writestr("extra.txt", ext_txt)

files = sorted(str(p) for p in Path("examples").glob("*.csv")) + [str(tsv), str(archive)]
out = []
for name in files:
    try:
        result = core.check_file(name)
        out.append({
            "file": name,
            "rows": result["rows"],
            "summary": result["summary"],
            "findings": [[f.row, f.flag, f.severity, f.term, f.value,
                          f.message, f.source] for f in result["findings"]],
        })
    except core.DwcError as exc:
        out.append({"file": name, "error": str(exc)})
print(json.dumps(out))
