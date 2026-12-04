"""Offline ASTRA XLSX import and conservative Enigma2 matching."""
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC",s).casefold() if c.isalnum())
def read_xlsx(path):
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 32*1024*1024:
            raise ValueError("XLSX zu groß")
        def xml(name):
            raw=z.read(name)
            if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                raise ValueError("XML-Deklaration nicht erlaubt")
            return ET.fromstring(raw)
        strings=[]
        if "xl/sharedStrings.xml" in z.namelist():
            strings=["".join(t.text or "" for t in s.iter(NS+"t")) for s in xml("xl/sharedStrings.xml").iter(NS+"si")]
        for row in xml("xl/worksheets/sheet1.xml").iter(NS+"row"):
            cells={}
            for c in row.findall(NS+"c"):
                key=re.match(r"[A-Z]+",c.attrib.get("r",""))
                if not key: continue
                v=c.findtext(NS+"v","")
                if c.attrib.get("t")=="s": v=strings[int(v)]
                elif c.attrib.get("t")=="inlineStr": v="".join(t.text or "" for t in c.iter(NS+"t"))
                cells[key.group()]=v.strip()
            yield cells

ALIASES={"name":("Name","Sender","Channel"),"position":("Orb Pos.","Orbitalposition","Orbital position"),"frequency":("Frequenz","Frequenz (MHz)","Frequency"),"polarization":("Pol.","Polarisation","Polarization"),"rate":("SR","Symbolrate","Symbol rate"),"quality":("Qualität","Quality"),"access":("Paket / frei empfangbar","Pay model","Zugang"),"encryption":("Verschlüsselungssystem","Encryption"),"language":("Sprache","Language"),"genre":("Genre",),"country":("Herkunftsländer","Herkunftsland","Country of origin")}
def catalog(rows):
    mapping=None
    for row in rows:
        if mapping is None:
            mapping={k:col for k,aliases in ALIASES.items() for col,value in row.items() if norm(value) in {norm(a) for a in aliases}}
            if not {"name","position","frequency","polarization","rate","quality","access"} <= mapping.keys():
                mapping=None
            continue
        r={k:row.get(col,"") for k,col in mapping.items()}
        if not r["name"] or norm(r["position"]) not in ("192e","192ost"): continue
        try:
            r["frequency"]=int(float(r["frequency"]))
            r["rate"]=int(float(r["rate"]))
        except ValueError: continue
        r["polarization"]=r["polarization"].upper()
        if r["polarization"] not in ("H","V"): continue
        r["quality"]=r["quality"].upper()
        r["fta"]=norm(r["access"]) in ("freiempfangbar","free","freetoair") and norm(r.get("encryption","")) in ("none","keine","unverschlüsselt","")
        yield r
    if mapping is None: raise ValueError("ASTRA-Spalten nicht erkannt")

def transponders(path):
    lines=path.read_text(encoding="utf-8",errors="replace").splitlines()
    start=lines.index("transponders")+1
    end=lines.index("end",start)
    result={}
    key=None
    for line in lines[start:end]:
        if re.fullmatch(r"[0-9a-fA-F]+:[0-9a-fA-F]+:[0-9a-fA-F]+",line.strip()):
            key=tuple(int(x,16) for x in line.strip().split(":"))
        elif key and line.strip().startswith("s "):
            f=line.strip()[2:].split(":")
            if len(f)>=5 and int(f[4])==192 and f[2] in ("0","1"):
                result[key]=(int(f[0])/1000, "H" if f[2]=="0" else "V",int(f[1])/1000)
        elif line.strip()=="/": key=None
    return result

def match(channel, services, trans):
    candidates=[]
    for ref,name in services.items():
        f=ref.split(":")
        key=tuple(int(f[i],16) for i in (6,4,5))
        tp=trans.get(key)
        if tp and abs(tp[0]-channel["frequency"])<=2 and tp[1]==channel["polarization"] and abs(tp[2]-channel["rate"])<=5 and norm(name)==norm(channel["name"]):
            candidates.append(ref)
    return {"status":"matched" if len(candidates)==1 else "ambiguous" if candidates else "unmatched","reference":candidates[0] if len(candidates)==1 else None,"candidates":candidates}

def main():
    import argparse,json
    from app import read_services,render_bouquet
    parser=argparse.ArgumentParser()
    parser.add_argument("xlsx",type=Path)
    parser.add_argument("--lamedb",type=Path,default=Path("/etc/enigma2/lamedb"))
    parser.add_argument("--fta-hd",action="store_true",help="Nur freie HD/UHD-Sender")
    parser.add_argument("--german",action="store_true",help="Nur deutschsprachige Sender (kein Herkunftslandfilter)")
    parser.add_argument("--bouquet",action="store_true",help="Nur eindeutige Treffer als Bouquet auf stdout")
    args=parser.parse_args()
    services=read_services(args.lamedb)
    tp=transponders(args.lamedb)
    rows=[dict(r,**match(r,services,tp)) for r in catalog(read_xlsx(args.xlsx)) if (not args.fta_hd or r["fta"] and r["quality"] in ("HD","UHD")) and (not args.german or "deutsch" in r.get("language","").casefold() or "german" in r.get("language","").casefold())]
    if args.bouquet:
        print(render_bouquet("ASTRA Auswahl",[r["reference"] for r in rows if r["status"]=="matched"],services),end="")
    else: print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
