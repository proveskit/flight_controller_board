"""Put a Connector:TestPoint (TP44-TP47) on each SPARE_GPIO label of RP2350.kicad_sch. Usage: tp_spare.py <board_dir>"""
import re, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from sch import Sheet, at_of, fmt, new_uuid, unq
B = sys.argv[1]
root = Sheet(f"{B}/FC_V3.2_Hub_Core.kicad_sch")
sh = Sheet(f"{B}/RP2350.kicad_sch")
if not any(unq(s[1]) == "Connector:TestPoint" for s in sh.root.get("lib_symbols").all("symbol")):
    lt = root.src(root.lib_symbol("Connector:TestPoint"))
    ls = sh.root.get("lib_symbols")
    sh.queue(ls.end - 1, ls.end - 1, "\t" + lt + "\n\t")
u18 = sh.sym("U18"); path = unq(u18.get("instances").get("project").get("path")[1])
for n in sh.items("label"):
    m = re.match(r"SPARE_GPIO(\d+)_", unq(n[1]))
    if not m: continue
    x, y, _ = at_of(n); ref = f"TP{m.group(1)}"
    sh.append_top(f'''(symbol
		(lib_id "Connector:TestPoint")
		(at {fmt(x)} {fmt(y)} 0)
		(unit 1)
		(body_style 1)
		(exclude_from_sim no)
		(in_bom yes)
		(on_board yes)
		(in_pos_files yes)
		(dnp no)
		(uuid "{new_uuid()}")
		(property "Reference" "{ref}"
			(at {fmt(x + 2)} {fmt(y - 4)} 0)
			(effects
				(font
					(size 1.27 1.27)
				)
				(justify left)
			)
		)
		(property "Value" "TestPoint"
			(at {fmt(x + 2)} {fmt(y - 2)} 0)
			(hide yes)
			(effects
				(font
					(size 1.27 1.27)
				)
			)
		)
		(property "Footprint" "TestPoint:TestPoint_Pad_D1.0mm"
			(at {fmt(x)} {fmt(y)} 0)
			(hide yes)
			(effects
				(font
					(size 1.27 1.27)
				)
			)
		)
		(pin "1"
			(uuid "{new_uuid()}")
		)
		(instances
			(project "FC_V3.2_Hub_Core"
				(path "{path}"
					(reference "{ref}")
					(unit 1)
				)
			)
		)
	)''')
sh.commit(); print("ok")
