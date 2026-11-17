"""Print ref pin -> net from a kicadxml netlist. Usage: pins.py netlist.xml REF [REF...]"""
import sys, xml.etree.ElementTree as ET
t = ET.parse(sys.argv[1]); refs = set(sys.argv[2:])
rows = []
for n in t.iter("net"):
    for nd in n.iter("node"):
        if nd.get("ref") in refs:
            rows.append((nd.get("ref"), nd.get("pin"), nd.get("pinfunction") or "", n.get("name")))
for r in sorted(rows, key=lambda r: (r[0], int(r[1]) if r[1].isdigit() else 999)): print("\t".join(r))
