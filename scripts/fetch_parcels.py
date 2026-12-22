"""Download owner records for every parcel in the Gulf Shores and Orange Beach
parcel layers (public ArcGIS feature services) into data/parcels.json.

Run once per snapshot. No geometry is downloaded."""
import json, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (lead-desk parcel snapshot)"}
PAGE = 2000

# SubLot and the legal text carry the unit or lot number: every unit in a condo shares one street address.
LAYERS = {
    "gulf_shores": {
        "url": "https://services2.arcgis.com/d53H8HWVL7iicQLS/arcgis/rest/services/Parcels_GS/FeatureServer/0",
        "fields": "PIN,PID,Account,Name,Address1,Address2,Address3,City,State,Zip1,PreviousOw,TotTrueVal,TotAcres,HomesteadY,SubName,SubLot,SubBlock,LGL0070001,PropCl,PropSubCl,LANDUSETYP,ImpType,FULL_ADDRE,COMMUNITY,ZIP,Flood_Zones_Comb,UploadDate,LotDim",
    },
    "orange_beach": {
        "url": "https://services6.arcgis.com/Nx0Kxzo2nhFhIbCV/arcgis/rest/services/Parcel_export_2023_Dec/FeatureServer/0",
        "fields": "PIN,PID,acctNum,Owner,MailAdd1,MailAdd2,MailAdd3,MailCity,MailState,MailZip1,PreviousOw,TTV,CImpValue,CLandValue,DeededAcre,CalcAcres,exemption,Subdivis_1,Subdivisio,SubLot,SubBlock,PropertyCl,PropertySu,ImpDescrip,SitusAddNu,SitusAddNa,SitusAddCi,LegalDescr,DeedBook,DeedPage,DeedRecord,DeedSigned,ZoningCode,TaxYearDue,TotalTaxDu",
    },
}


def get(url, params):
    q = urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{url}/query?{q}", headers=UA), timeout=90) as r:
                d = json.load(r)
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:  # retry transient errors
            print("  retry", attempt, e, file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("query failed")


def page(cfg, offset):
    d = get(cfg["url"], {"where": "1=1", "outFields": cfg["fields"], "returnGeometry": "false", "returnCentroid": "true", "outSR": "4326",
                         "orderByFields": "PIN", "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})
    return [dict(f["attributes"], _lon=round((f.get("centroid") or {}).get("x", 0), 5), _lat=round((f.get("centroid") or {}).get("y", 0), 5))
            for f in d.get("features", [])]


def main():
    out = {}
    with ThreadPoolExecutor(4) as ex:           # four requests at a time across both layers
        jobs = {}
        for key, cfg in LAYERS.items():
            total = get(cfg["url"], {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
            jobs[key] = (total, [ex.submit(page, cfg, o) for o in range(0, total, PAGE)])
        for key, (total, fs) in jobs.items():
            out[key] = [r for f in fs for r in f.result()]
            print(key, len(out[key]), "of", total)
            if len(out[key]) != total:
                raise SystemExit(f"{key}: expected {total} parcels, got {len(out[key])}. Nothing written.")
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "parcels.json").write_text(json.dumps(out), encoding="utf-8")
    print("wrote data/parcels.json")


if __name__ == "__main__":
    main()
