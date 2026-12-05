import tempfile
import unittest
from pathlib import Path

import cv2
import fitz
import numpy as np
import core


class CoreTests(unittest.TestCase):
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

if __name__=="__main__":
    unittest.main()
