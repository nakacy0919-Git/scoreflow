"""Conservative, local OMR. Metrics are evidence scores, not probabilities."""
import cv2
import numpy as np

DPI = 300


def patch(img, x, y, rx, ry, scale=1.4):
    x0, x1 = max(0,int(x-rx*scale)), min(img.shape[1],int(x+rx*scale+1))
    y0, y1 = max(0,int(y-ry*scale)), min(img.shape[0],int(y+ry*scale+1))
    yy, xx = np.ogrid[y0:y1,x0:x1]
    dx, dy = (xx-x)/rx, (yy-y)/ry
    return img[y0:y1,x0:x1].astype(np.float32), dx, dy, dx*dx+dy*dy


def sample_rect(img,x,y,half,dpi=DPI):
    s=dpi/72
    return img[round((y-half)*s):round((y+half)*s),
               round((x-half)*s):round((x+half)*s)]


def calibration(img, layout, dpi=DPI):
    # The centers of the four solid registration squares are reference black.
    black=float(np.median([np.median(sample_rect(img,x,y,2,dpi)) for x,y in layout["markers"]]))
    # Blank paper outside the printed content is the reference white.
    white=float(np.percentile(img[::8,::8],90))
    if white-black<90:
        raise ValueError("用紙のコントラスト不足：グレースケールで再スキャンしてください")
    if layout.get("calibration"):
        bx,by=layout["calibration"][0]
        wx,wy=layout["calibration"][1]
        b=float(np.median(sample_rect(img,bx,by,2,dpi)))
        w=float(np.median(sample_rect(img,wx,wy,2,dpi)))
        if w-b<90 or abs(b-black)>45 or abs(w-white)>45:
            raise ValueError("濃淡基準マークが不鮮明です")
        black=(black+b)/2; white=(white+w)/2
    return black,white


def local_registration(img, layout, dpi=DPI):
    """Correct row-dependent translation/skew using paired side fiducials.
    Missing/implausible fiducials fail closed instead of silently grading."""
    anchors=layout.get("side_marks",[])
    if not anchors:
        return img
    s=dpi/72
    shifts=[[],[]]
    for i,(x,y) in enumerate(anchors):
        cx,cy=x*s,y*s
        radius=round(4.5*s)
        x0,y0=round(cx)-radius,round(cy)-radius
        roi=img[y0:y0+2*radius+1,x0:x0+2*radius+1]
        if roi.size==0:
            raise ValueError("ブロック補正マークが範囲外です")
        _,bw=cv2.threshold(roi,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
        contours,_=cv2.findContours(bw,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        matches=[]
        for c in contours:
            a,b,w,h=cv2.boundingRect(c)
            if not (2.6*s<=w<=6.0*s and 2.6*s<=h<=6.0*s):
                continue
            if cv2.contourArea(c)/(w*h)<.65:
                continue
            dx=x0+a+(w-1)/2-cx;dy=y0+b+(h-1)/2-cy
            if abs(dx)<=2.5*s and abs(dy)<=2.5*s:
                matches.append((dx*dx+dy*dy,dx,dy))
        if len(matches)!=1:
            raise ValueError("ブロック補正マークが不鮮明です")
        _,dx,dy=matches[0]
        shifts[i%2].append((cy,dx,dy))
    h,w=img.shape
    yy=np.arange(h,dtype=np.float32)
    xx=np.arange(w,dtype=np.float32)
    blend=np.clip((xx-14*s)/(w-28*s),0,1)[None,:]
    offsets=[]
    for dim in (1,2):
        left,right=[np.interp(yy,[0]+[p[0] for p in a]+[h-1],
                                      [0]+[p[dim] for p in a]+[0]).astype(np.float32)[:,None] for a in shifts]
        offsets.append(left*(1-blend)+right*blend)
    if max(float(np.max(np.abs(a))) for a in offsets)<.25:
        return img
    return cv2.remap(img,xx[None,:]+offsets[0],yy[:,None]+offsets[1],
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=255)


def mark_evidence(img,bubble,black,white,dpi=DPI):
    s=dpi/72
    x,y,rx,ry=[v*s for v in bubble]
    p,dx,dy,r2=patch(img,x,y,rx,ry)
    interior=r2<=.70**2
    rim=(r2>=.85**2)&(r2<=1.15**2)
    nearby=(r2>=1.18**2)&(r2<=1.38**2)
    if not interior.any() or not rim.any() or not nearby.any():
        return {"state":"review","reason":"位置範囲外"}
    local=float(np.percentile(p[nearby],85))
    # Local white adapts to shadows; limit the adjustment so dirty paper
    # cannot turn real pencil marks into a confident blank.
    local=float(np.clip(local,white-35,min(255,white+12)))
    ink=np.clip((local-p)/max(80,local-black),0,1)
    v=ink[interior]
    coverage=float(np.mean(v>=.30))
    strong=float(np.mean(v>=.52))
    mean=float(v.mean())
    faint=float(np.mean(v>=.13))
    ring=float(np.mean(ink[rim]>=.30))
    quadrants=[]
    for sx,sy in ((1,1),(1,-1),(-1,1),(-1,-1)):
        q=interior&(dx*sx>=0)&(dy*sy>=0)
        quadrants.append(float(np.mean(ink[q]>=.30)) if q.any() else 0)
    spread=sum(q>=.35 for q in quadrants)
    # Three complementary measurements; agreement is not statistical independence.
    if ring<.08:
        state,reason="review","輪郭不鮮明・位置ずれ"
    elif coverage>=.65 and strong>=.40 and mean>=.42 and spread>=3:
        state,reason="marked","濃度・面積・分布が一致"
    elif coverage<.04 and strong<.015 and mean<.035 and faint<.10:
        state,reason="blank","空欄"
    else:
        state,reason="review","薄いマーク・消し跡・部分塗り"
    return {"state":state,"reason":reason,"coverage":round(coverage,3),
            "strong":round(strong,3),"mean":round(mean,3),"faint":round(faint,3),
            "ring":round(ring,3),"spread":spread}


def read_group(img,bubbles,black,white,dpi=DPI):
    evidence=[mark_evidence(img,b,black,white,dpi) for b in bubbles]
    selected=[i for i,e in enumerate(evidence) if e["state"]=="marked"]
    uncertain=any(e["state"]=="review" for e in evidence)
    return selected,uncertain,evidence
