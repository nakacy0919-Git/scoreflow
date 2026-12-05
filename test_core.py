import base64
import hashlib
import io
import tempfile
import unittest
from pathlib import Path

import cv2
import fitz
import numpy as np
from PIL import Image
import core
import precision


class CoreTests(unittest.TestCase):
    def test_bundled_background(self):
        path=Path(__file__).resolve().parent/"assets"/"scoreflow-background.webp.b64"
        data=base64.b64decode(path.read_text(encoding="ascii").strip(),validate=True)
        self.assertEqual(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest(),"689a761a05c592ebc66a17a3ddb6aa3035da381b")
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.size,(840,473))
            im.load()

    def test_partial(self):
        q={"key":["2","4"],"required":2,"points":4,"mode":"exact","partial":2}
        self.assertEqual(core.grade_question(q,["4","2"]),4)
        self.assertEqual(core.grade_question(q,["2"]),0)
        q["mode"]="partial"
        self.assertEqual(core.grade_question(q,["2","3"]),2)
        self.assertEqual(core.grade_question(q,["2","4","1"]),0)
        self.assertEqual(core.grade_question(q,[]),0)

    def test_roundtrip(self):
        for orientation in ("portrait","landscape"):
            for shape in ("circle","vertical","horizontal"):
                with self.subTest(orientation=orientation,shape=shape), tempfile.TemporaryDirectory() as tmp:
                    p=Path(tmp)
                    exam=core.default_exam()
                    exam.update(date="2026-12-05",orientation=orientation,shape=shape)
                    for i,q in enumerate(exam["questions"]):
                        q.update(section=f"大問{i//25+1}",choices=10 if i%5==0 else 4,
                                 required=2 if i==20 else 1,key=["2","4"] if i==20 else ["2"])
                    core.make_sheet(exam,p/"test.pdf",True,"30215")
                    with fitz.open(p/"test.pdf") as doc:
                        img=core.render(doc[0])
                    normal=core.normalize(np.rot90(img,2),exam)
                    result=core.recognize(normal,exam,{"30215":"テスト生徒"})
                    self.assertEqual(result["id"],"30215")
                    self.assertEqual(result["flags"],[])
                    self.assertEqual(core.totals(exam,result)[2],100)
                    self.assertEqual(len(core.totals(exam,result)[1]),4)
                    cv2.imwrite(str(p/"page.png"),normal)
                    core.export_pdf(exam,result,p/"page.png",p/"graded.pdf")
                    with fitz.open(p/"graded.pdf") as doc:
                        self.assertEqual(len(doc),1)
                    wrong=dict(exam,subject="数学")
                    with self.assertRaises(ValueError):
                        core.normalize(img,wrong)

    def test_degraded_and_uncertain(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            exam=core.default_exam()
            exam.update(date="2026-12-05")
            for q in exam["questions"]:q["key"]=["2"]
            core.make_sheet(exam,p/"test.pdf",True,"30215")
            with fitz.open(p/"test.pdf") as doc:img=core.render(doc[0])
            h,w=img.shape
            # Simulated scanner: lower contrast, uneven illumination, mild skew.
            darker=np.clip(img.astype(np.float32)*.76+28+np.linspace(0,18,w)[None,:],0,255).astype(np.uint8)
            warped=cv2.warpAffine(darker,cv2.getRotationMatrix2D((w/2,h/2),.6,.98),(w,h),borderValue=240)
            normal=core.normalize(warped,exam)
            result=core.recognize(normal,exam)
            self.assertEqual(result["id"],"30215")
            self.assertEqual(result["answers"],[["2"]]*100)
            self.assertEqual(result["flags"],[])
            # Faint gray inside a blank bubble must not silently become blank or marked.
            clean=core.normalize(img,exam)
            b=core.layout(exam)["questions"][20]["bubbles"][2]
            s=core.DPI/72
            x,y,rx,ry=[round(v*s) for v in b]
            cv2.ellipse(clean,(x,y),(round(rx*.64),round(ry*.64)),0,0,360,205,-1)
            result=core.recognize(clean,exam)
            self.assertIn("第21問",result["flags"])
            self.assertFalse(result["approved"])
            self.assertEqual(result["answers"][20],["2"])
            self.assertTrue(any(r["index"]==20 for r in result["reviews"] if r["kind"]=="question"))
            # Remove one fiducial: reject rather than guess.
            broken=img.copy()
            x,y=core.layout(exam)["side_marks"][4]
            x,y=round(x*s),round(y*s)
            cv2.rectangle(broken,(x-15,y-15),(x+15,y+15),255,-1)
            with self.assertRaises(ValueError):core.normalize(broken,exam)

    def test_legacy_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            exam=core.default_exam();exam.pop("layout_version")
            for q in exam["questions"]:q["key"]=["1"]
            core.make_sheet(exam,p/"legacy.pdf",True,"30101")
            with fitz.open(p/"legacy.pdf") as doc:img=core.render(doc[0])
            r=core.recognize(core.normalize(img,exam),exam)
            self.assertEqual(r["id"],"30101")
            self.assertEqual(r["answers"],[["1"]]*100)
            self.assertEqual(r["flags"],[])

if __name__=="__main__":
    unittest.main()
