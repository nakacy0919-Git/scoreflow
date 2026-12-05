"""ScoreFlow: local PDF generation, optical mark recognition and scoring."""
import csv
import hashlib
import json
import math
from pathlib import Path

import cv2
import fitz
import numpy as np
import precision

DPI = precision.DPI


def default_exam():
    return {"layout_version": 2, "date": "", "subject": "英語", "title": "定期考査", "orientation": "portrait",
            "shape": "circle", "questions": [
                {"section": "大問1", "choices": 4, "required": 1, "key": [],
                 "points": 1, "mode": "exact", "partial": 0.5} for _ in range(100)]}


def labels(n):
    return [str(i+1) for i in range(n)]


def validate(exam, keys=False):
    qs = exam["questions"]
    if not 1 <= len(qs) <= 100:
        raise ValueError("問題数は1〜100問です。")
    if len(dict.fromkeys(q["section"] for q in qs)) > 8:
        raise ValueError("大問は最大8個です。")
    if exam["orientation"] not in ("portrait", "landscape") or exam["shape"] not in ("circle", "vertical", "horizontal"):
        raise ValueError("用紙設定が不正です。")
    for i, q in enumerate(qs, 1):
        if not 2 <= q["choices"] <= 10 or not 1 <= q["required"] <= q["choices"]:
            raise ValueError(f"第{i}問：選択肢数または選択数が不正です。")
        if q["mode"] not in ("exact", "partial") or not all(math.isfinite(float(q[k])) and float(q[k]) >= 0 for k in ("points", "partial")):
            raise ValueError(f"第{i}問：配点が不正です。")
        if keys and (len(q["key"]) != q["required"] or len(set(q["key"])) != q["required"] or not set(q["key"]) <= set(labels(q["choices"]))):
            raise ValueError(f"第{i}問：模範解答を設定してください。")


def grade_question(q, selected):
    selected, correct = set(selected), set(q["key"])
    if selected == correct and len(correct) == q["required"]:
        return float(q["points"])
    if len(selected) > q["required"] or q["mode"] == "exact":
        return 0.0
    # Extra incorrect selections receive no credit when over the permitted count.
    return min(float(q["points"]), len(selected & correct) * float(q["partial"]))


def fingerprint(exam):
    obj = [exam["date"], exam["subject"], exam["title"], exam["orientation"], exam["shape"],
           [[q["section"], q["choices"], q["required"]] for q in exam["questions"]]]
    if exam.get("layout_version",1) >= 2:
        obj.append(exam["layout_version"])
    digest = hashlib.sha256(json.dumps(obj, ensure_ascii=False).encode()).digest()
    return [(b >> k) & 1 for b in digest[:3] for k in range(7, -1, -1)]


def layout(exam):
    validate(exam)
    w, h = (595.28, 841.89) if exam["orientation"] == "portrait" else (841.89, 595.28)
    sections = list(dict.fromkeys(q["section"] for q in exam["questions"]))
    n = len(exam["questions"])
    cols = 3 if exam["orientation"] == "portrait" else 4
    rows = math.ceil(n / cols)
    row_h = min(21, (h-200)/rows)
    col_w = (w-56)/cols
    rx, ry = {"circle": (3.5, 3.5), "vertical": (2.7, 4.4),
              "horizontal": (4.7, 2.8)}[exam["shape"]]
    markers = [(18,18),(w-18,18),(w-18,h-18),(18,h-18)]
    ids = [[(66+j*18, 102+i*11.5, rx, ry) for j in range(10)] for i in range(5)]
    questions = []
    for i,q in enumerate(exam["questions"]):
        col, row = divmod(i, rows)
        x, y = 28+col*col_w, 180+row*row_h
        spacing = min(19, (col_w-47)/max(1,q["choices"]))
        bubbles = [(x+31+j*spacing,y,rx,ry) for j in range(q["choices"])]
        questions.append({"x":x,"y":y,"bubbles":bubbles,"score":(x+col_w-12,y),
                          "row_h":row_h})
    bw = (w-56)/(len(sections)+1)
    boxes = [(28+i*bw, 58, 28+(i+1)*bw-3, 82) for i in range(len(sections)+1)]
    v2=exam.get("layout_version",1)>=2
    side_marks=[(x,float(y)) for y in np.linspace(173,h-43,6) for x in (14,w-14)] if v2 else []
    calibration=[(269,148),(284,148)] if v2 else []
    return {"side_marks":side_marks,"calibration":calibration,"w":w,"h":h,"markers":markers,"ids":ids,"questions":questions,
            "sections":sections,"boxes":boxes,"name":(260,97,w-28,132),
            "code":(w-28-24*5,147)}


def txt(page, x, y, text, size=9, color=(0,0,0)):
    page.insert_text((x,y), str(text), fontsize=size, fontname="japan", color=color)


def bubble(page, b, filled=False):
    x,y,rx,ry = b
    page.draw_oval(fitz.Rect(x-rx,y-ry,x+rx,y+ry), color=(0,0,0),
                   fill=(0,0,0) if filled else None,width=.55)


def make_sheet(exam, path, answer_key=False, student=None):
    validate(exam, keys=answer_key)
    l = layout(exam)
    doc = fitz.open()
    p = doc.new_page(width=l["w"], height=l["h"])
    for i,(x,y) in enumerate(l["markers"]):
        r = 6.5 if i==0 else 4.5
        p.draw_rect(fitz.Rect(x-r,y-r,x+r,y+r),color=(0,0,0),fill=(0,0,0),width=0)
    for x,y in l["side_marks"]:
        p.draw_rect(fitz.Rect(x-2,y-2,x+2,y+2),color=(0,0,0),fill=(0,0,0),width=0)
    for i,(x,y) in enumerate(l["calibration"]):
        p.draw_rect(fitz.Rect(x-3,y-3,x+3,y+3),color=(0,0,0),fill=(0,0,0) if i==0 else (1,1,1),width=.4)
    txt(p,32,35,exam["title"][:36],15)
    txt(p,32,49,f'{exam["date"]}   {exam["subject"][:30]}',9)
    for section, box in zip(l["sections"]+["合計"],l["boxes"]):
        p.draw_rect(fitz.Rect(*box),color=(0,0,0),width=.6)
        txt(p,box[0]+3,box[1]+8,section[:10],6.5)
    for j in range(10):
        txt(p,64+j*18,91,str(j),7)
    for i,row in enumerate(l["ids"]):
        txt(p,28,row[0][1]+2.5,["学年","組 十","組 一","番 十","番 一"][i],7)
        for j,b in enumerate(row):
            bubble(p,b,student is not None and len(student)==5 and str(j)==student[i])
    p.draw_rect(fitz.Rect(*l["name"]),color=(0,0,0),width=.6)
    txt(p,264,106,"氏名",7)
    txt(p,28,163,"濃く塗りつぶしてください。数字は各行1つ。括弧内は選択する数。",7.5)
    if answer_key:
        txt(p,264,126,"模範解答",11)
    x,y = l["code"]
    for j,bit in enumerate(fingerprint(exam)):
        if bit:
            p.draw_rect(fitz.Rect(x+j*5,y,x+j*5+4,y+5),color=(0,0,0),fill=(0,0,0),width=0)
    for i,(q,a) in enumerate(zip(exam["questions"],l["questions"])):
        txt(p,a["x"],a["y"]+3,str(i+1)+(f"({q['required']})" if q["required"]>1 else ""),6.5)
        for j,b in enumerate(a["bubbles"]):
            bubble(p,b,answer_key and str(j+1) in q["key"])
            # Digit above the bubble; omit on tightly packed rows only if needed.
            txt(p,b[0]-2,a["y"]-5.5,str(j+1),5.5)
    doc.save(str(path),garbage=4,deflate=True)
    doc.close()


def render(page, dpi=DPI):
    pix = page.get_pixmap(dpi=dpi,colorspace=fitz.csGRAY,alpha=False)
    return np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width).copy()


def find_markers(img,l):
    h,w = img.shape
    found, sizes = [], []
    for x,y in l["markers"]:
        ex,ey = x/l["w"]*w,y/l["h"]*h
        sx,sy = int(w*.09),int(h*.09)
        x0,y0 = max(0,int(ex)-sx),max(0,int(ey)-sy)
        roi = img[y0:min(h,int(ey)+sy),x0:min(w,int(ex)+sx)]
        _,bw = cv2.threshold(roi,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
        contours,_ = cv2.findContours(bw,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        candidates = []
        scale = min(w/l["w"],h/l["h"])
        for c in contours:
            xx,yy,ww,hh = cv2.boundingRect(c)
            if not (5*scale <= ww <= 20*scale and 5*scale <= hh <= 20*scale):
                continue
            if not .65 <= ww/hh <= 1.5 or cv2.contourArea(c)/(ww*hh)<.73:
                continue
            cx,cy = x0+xx+ww/2,y0+yy+hh/2
            candidates.append((math.hypot(cx-ex,cy-ey),cx,cy,math.sqrt(ww*hh)))
        if not candidates:
            raise ValueError("位置合わせマークを検出できません")
        _,cx,cy,s = min(candidates)
        found.append((cx,cy)); sizes.append(s)
    if sizes[0] < 1.18*max(sizes[1:]):
        raise ValueError("用紙の向きまたは位置マークが不正です")
    return np.float32(found)


def normalize(img,exam,dpi=DPI):
    l = layout(exam)
    s=dpi/72
    target=np.float32([(x*s,y*s) for x,y in l["markers"]])
    for k in range(4):
        rotated=np.ascontiguousarray(np.rot90(img,k))
        if abs((rotated.shape[1]/rotated.shape[0])/(l["w"]/l["h"])-1)>.2:
            continue
        try:
            src=find_markers(rotated,l)
            matrix=cv2.getPerspectiveTransform(src,target)
            normalized=cv2.warpPerspective(rotated,matrix,(round(l["w"]*s),round(l["h"]*s)),borderValue=255)
            x,y=l["code"]
            actual=[int(np.mean(normalized[round((y+1)*s):round((y+4)*s),round((x+j*5+1)*s):round((x+j*5+3)*s)])<130) for j in range(24)]
            if actual==fingerprint(exam):
                normalized=precision.local_registration(normalized,l,dpi)
                precision.calibration(normalized,l,dpi)
                return normalized
        except (ValueError,cv2.error):
            continue
    raise ValueError("位置補正または用紙ID照合に失敗しました。試験設定・用紙・向きを確認してください。")


def read_marks(img,bubbles,threshold=None):
    # Legacy public helper retained; fixed threshold is intentionally unused.
    black=float(np.percentile(img,1))
    white=float(np.percentile(img,90))
    if white-black<90:
        black=0
    selected,uncertain,_=precision.read_group(img,bubbles,black,white)
    return selected,uncertain


def recognize(img,exam,roster=None):
    l=layout(exam)
    black,white=precision.calibration(img,l)
    ident=[]; flags=[]; reviews=[]
    for i,row in enumerate(l["ids"]):
        marks,uncertain,evidence=precision.read_group(img,row,black,white)
        ident.append(str(marks[0]) if len(marks)==1 else "?")
        if len(marks)!=1 or uncertain:
            flags.append(f"番号欄 {i+1}")
            reviews.append({"kind":"id","index":i,"evidence":evidence,"selected":marks})
    student="".join(ident)
    if student[0]=="0" or student[-2:]=="00":
        flags.append("学年・出席番号の範囲")
    answers=[]
    for i,(q,a) in enumerate(zip(exam["questions"],l["questions"])):
        marks,uncertain,evidence=precision.read_group(img,a["bubbles"],black,white)
        answers.append([str(j+1) for j in marks])
        if uncertain or len(marks)>q["required"]:
            flags.append(f"第{i+1}問")
            reviews.append({"kind":"question","index":i,"evidence":evidence,"selected":marks})
    return {"id":student,"name":(roster or {}).get(student,""),"answers":answers,
            "flags":flags,"reviews":reviews,"approved":not flags}


def totals(exam,result):
    scores=[grade_question(q,a) for q,a in zip(exam["questions"],result["answers"])]
    sections={s:0.0 for s in layout(exam)["sections"]}
    for q,v in zip(exam["questions"],scores):
        sections[q["section"]]+=v
    return scores,sections,sum(scores)


def export_pdf(exam,result,image_path,path):
    if not result["approved"]:
        raise ValueError("未確認の答案は出力できません")
    l=layout(exam)
    doc=fitz.open()
    p=doc.new_page(width=l["w"],height=l["h"])
    p.insert_image(p.rect,filename=str(image_path))
    red=(.78,.08,.12)
    scores,sections,total=totals(exam,result)
    for v,box in zip(list(sections.values())+[total],l["boxes"]):
        txt(p,box[0]+4,box[3]-3,f"{v:g}",12,red)
    for q,a,v in zip(exam["questions"],l["questions"],scores):
        x,y=a["score"]
        txt(p,x-5,y+2.5,f"{v:g}",6.5,red)
    if result["name"]:
        txt(p,l["name"][0]+5,l["name"][3]+9,result["name"][:24],8,red)
    doc.save(str(path),garbage=4,deflate=True)
    doc.close()


def load_roster(path):
    with open(path,encoding="utf-8-sig",newline="") as f:
        rows=csv.DictReader(f)
        if not {"grade","class","number","name"} <= set(rows.fieldnames or []):
            raise ValueError("CSVの列は grade,class,number,name としてください")
        result={}
        for r in rows:
            g,c,n=int(r["grade"]),int(r["class"]),int(r["number"])
            if not (1<=g<=9 and 0<=c<=99 and 1<=n<=99):
                raise ValueError("名簿の学年・組・番号が範囲外です")
            key=f"{g}{c:02d}{n:02d}"
            if key in result:
                raise ValueError("名簿に重複番号があります")
            result[key]=r["name"]
        return result
