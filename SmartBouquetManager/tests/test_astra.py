import unittest
import tempfile
import zipfile
from pathlib import Path
from astra import catalog, match, read_xlsx, transponders
class AstraTests(unittest.TestCase):
    def test_import(self):
        headers=["Name","Orb Pos.","Frequenz","Pol.","SR","Qualität","Paket / frei empfangbar","Verschlüsselungssystem"]
        row=["Test HD","19.2°E","10994","h","22000","hd","Frei empfangbar","none"]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.xlsx"
            def line(values):
                return "<row>"+"".join(f'<c r="{chr(65+i)}1" t="inlineStr"><is><t>{v}</t></is></c>' for i,v in enumerate(values))+"</row>"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("xl/worksheets/sheet1.xml",'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+line(headers)+line(row)+'</sheetData></worksheet>')
            channel=list(catalog(read_xlsx(p)))[0]
            self.assertTrue(channel["fta"])
            self.assertEqual(channel["frequency"],10994)
    def test_matching(self):
        ch=dict(name="Test HD",frequency=10994,polarization="H",rate=22000)
        ref="1:0:19:1:2:3:C00000:0:0:0:"
        tp={(0xc00000,2,3):(10994,"H",22000)}
        self.assertEqual(match(ch,{ref:"Test HD"},tp)["reference"],ref)
        self.assertEqual(match(ch,{ref:"Other HD"},tp)["status"],"unmatched")
        self.assertEqual(match(ch,{ref:"Test HD",ref.replace(":1:2:",":4:2:"):"Test HD"},tp)["status"],"ambiguous")
    def test_transponder(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"lamedb"
            p.write_text("eDVB services /4/\ntransponders\n00c00000:0002:0003\n\ts 10994000:22000000:0:3:192:0\n/\nend\n")
            # orbital position follows FEC in the v4 satellite record
            self.assertEqual(transponders(p)[(0xc00000,2,3)],(10994,"H",22000))
