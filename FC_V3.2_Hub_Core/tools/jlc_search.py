"""JLC parts keyword search. Usage: python3 jlc_search.py "keyword" [pages] [minstock]"""
import json, sys, urllib.request
URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2"
kw, pages, minstock = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1, int(sys.argv[3]) if len(sys.argv) > 3 else 0
rows = []
for p in range(1, pages + 1):
    body = json.dumps({"currentPage": p, "pageSize": 50, "keyword": kw, "searchType": 2}).encode()
    req = urllib.request.Request(URL, body, {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    lst = json.load(urllib.request.urlopen(req, timeout=30))["data"]["componentPageInfo"]["list"] or []
    rows += lst
    if len(lst) < 50: break
for c in sorted(rows, key=lambda c: -(c.get("stockCount") or 0)):
    if (c.get("stockCount") or 0) < minstock: continue
    pr = (c.get("componentPrices") or [{}])[0].get("productPrice")
    print("\t".join(str(x) for x in (c.get("componentCode"), {"base": "Basic", "expand": "Ext"}.get(c.get("componentLibraryType")),
          c.get("stockCount"), pr, c.get("componentModelEn"), c.get("componentBrandEn"), c.get("componentSpecificationEn"), (c.get("describe") or "")[:80])))
