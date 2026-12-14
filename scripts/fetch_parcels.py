"""Download owner records for every parcel in the Gulf Shores and Orange Beach
parcel layers (public ArcGIS feature services) into data/parcels.json.

Run once per snapshot. No geometry is downloaded."""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (lead-desk parcel snapshot)"}

LAYERS = {
    "gulf_shores": {
        "url": "https://services2.arcgis.com/d53H8HWVL7iicQLS/arcgis/rest/services/Parcels_GS/FeatureServer/0",
        "fields": "PIN,PID,Account,Name,Address1,Address2,Address3,City,State,Zip1,PreviousOw,TotTrueVal,TotAcres,HomesteadY,SubName,PropCl,PropSubCl,LANDUSETYP,ImpType,FULL_ADDRE,COMMUNITY,ZIP,Flood_Zones_Comb,UploadDate,LotDim",
    },
    "orange_beach": {
        "url": "https://services6.arcgis.com/Nx0Kxzo2nhFhIbCV/arcgis/rest/services/Parcel_export_2023_Dec/FeatureServer/0",
        "fields": "PIN,PID,acctNum,Owner,MailAdd1,MailAdd2,MailAdd3,MailCity,MailState,MailZip1,PreviousOw,TTV,CImpValue,CLandValue,DeededAcre,CalcAcres,exemption,Subdivis_1,Subdivisio,PropertyCl,PropertySu,ImpDescrip,SitusAddNu,SitusAddNa,SitusAddCi,LegalDescr,DeedBook,DeedPage,DeedRecord,DeedSigned,ZoningCode,TaxYearDue,TotalTaxDu",
    },
}

def get(url, params):
    q = urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{url}/query?{q}", headers=UA), timeout=90) as r:
                return json.load(r)
        except Exception as e:  # retry transient errors
            print("  retry", attempt, e, file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("query failed")

out = {}
for key, cfg in LAYERS.items():
    rows, offset = [], 0
    while True:
        d = get(cfg["url"], {"where": "1=1", "outFields": cfg["fields"], "returnGeometry": "false", "returnCentroid": "true", "outSR": "4326",
                             "orderByFields": "PIN", "resultOffset": offset, "resultRecordCount": 2000, "f": "json"})
        feats = d.get("features", [])
        rows += [dict(f["attributes"], _lon=round((f.get("centroid") or {}).get("x", 0), 5), _lat=round((f.get("centroid") or {}).get("y", 0), 5)) for f in feats]
        print(key, len(rows))
        if not feats or not d.get("exceededTransferLimit") and len(feats) < 2000:
            break
        offset += len(feats)
    out[key] = rows

(ROOT / "data").mkdir(exist_ok=True)
(ROOT / "data" / "parcels.json").write_text(json.dumps(out))
print("wrote data/parcels.json")
