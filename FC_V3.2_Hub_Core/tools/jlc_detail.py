"""Live JLC stock/price for LCSC codes. Usage: python3 jlc_detail.py C123 C456 ..."""
import json, sys, urllib.request
URL = "https://cart.jlcpcb.com/shoppingCart/smtGood/getComponentDetail?componentCode={}"
for code in sys.argv[1:]:
    req = urllib.request.Request(URL.format(code), headers={"User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=20)).get("data") or {}
    price = (d.get("prices") or [{}])[0].get("productPrice")
    print("\t".join(str(x) for x in (code, d.get("componentBrandEn"), d.get("componentModelEn"),
          {"base": "Basic", "expand": "Ext"}.get(d.get("componentLibraryType"), d.get("componentLibraryType")),
          d.get("stockCount"), price, d.get("componentSpecificationEn"), (d.get("describe") or "")[:70])))
