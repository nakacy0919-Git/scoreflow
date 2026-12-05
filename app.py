"""ScoreFlow desktop prototype. All student files remain local."""
import base64
import io
import csv
import json
import queue
import re
import tempfile
import threading
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog

import cv2
import fitz
from PIL import Image, ImageTk, ImageOps
import core

BG="#fffaf4"; NAVY="#253e48"; TEAL="#217f75"; WHITE="#ffffff"
PEACH="#ffe6d5"; LINE="#ead8c9"; MUTED="#526c70"
FONT=("Yu Gothic UI",11)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ScoreFlow v0.3 | Warm Edition")
        self.geometry("1180x790"); self.minsize(1020,680)
        self.configure(bg=BG)
        self.header_icon=None
        try:
            icon_path=Path(__file__).resolve().parent/"assets"/"scoreflow-icon.webp.b64"
            icon_data=base64.b64decode(icon_path.read_text(encoding="ascii").strip(),validate=True)
            with Image.open(io.BytesIO(icon_data)) as im:
                icon=im.convert("RGBA")
            self.window_icon=ImageTk.PhotoImage(icon)
            self.iconphoto(True,self.window_icon)
            self.header_icon=ImageTk.PhotoImage(icon.resize((68,68),Image.Resampling.LANCZOS))
        except (OSError,ValueError,tk.TclError):
            pass
        self.exam=core.default_exam(); self.exam["date"]=date.today().isoformat()
        self.roster={}; self.results=[]; self.work=None; self.busy=False
        self.events=queue.Queue()
        self.protocol("WM_DELETE_WINDOW",self.close)
        style=ttk.Style(self); style.theme_use("clam")
        style.configure(".",font=FONT,background=BG,foreground=NAVY)
        style.configure("TButton",padding=(12,8),background="#f3eee7",bordercolor=LINE,font=("Yu Gothic UI",10,"bold"))
        style.map("TButton",background=[("active","#ffe5ce"),("pressed","#f1d4bd")])
        style.configure("TFrame",background=BG)
        style.configure("TLabel",background=BG)
        style.configure("TEntry",fieldbackground=WHITE,padding=5)
        style.configure("TCombobox",fieldbackground=WHITE,padding=5)
        style.configure("TNotebook",background=BG,borderwidth=1,bordercolor=LINE)
        style.configure("Horizontal.TProgressbar",background=TEAL,troughcolor="#f2e8da",bordercolor=LINE)
        style.configure("Accent.TButton",background=TEAL,foreground=WHITE)
        style.map("Accent.TButton",background=[("active","#126b68"),("disabled","#aab9c4")])
        style.configure("Treeview",rowheight=32,background=WHITE,fieldbackground=WHITE,bordercolor=LINE)
        style.map("Treeview",background=[("selected","#d2ede7")],foreground=[("selected",NAVY)])
        style.configure("Treeview.Heading",font=("Yu Gothic UI",10,"bold"),padding=7,background="#f8e8d8",foreground=NAVY)
        style.configure("TNotebook.Tab",padding=(24,10),font=("Yu Gothic UI",11,"bold"),background="#f4e5d7")
        style.map("TNotebook.Tab",background=[("selected",BG),("active",PEACH)],foreground=[("selected",TEAL)])
        # The approved art is bundled, never fetched at runtime.
        self.backdrop=tk.Canvas(self,bg=BG,highlightthickness=0,bd=0)
        self.backdrop.place(x=0,y=0,relwidth=1,relheight=1)
        self.bg_source=None;self.bg_photo=None;self.bg_job=None
        try:
            path=Path(__file__).resolve().parent/"assets"/"scoreflow-background.webp.b64"
            raw=base64.b64decode(path.read_text(encoding="ascii").strip(),validate=True)
            with Image.open(io.BytesIO(raw)) as im:
                self.bg_source=im.convert("RGB")
        except (OSError,ValueError):
            # Keep the application usable even if the asset is missing.
            pass
        self.backdrop.bind("<Configure>",self.schedule_background)
        self.tabs=ttk.Notebook(self)
        self.tabs.pack(fill="both",expand=True,padx=34,pady=(114,32))
        self.setup=ttk.Frame(self.tabs,padding=14); self.batch=ttk.Frame(self.tabs,padding=14)
        self.tabs.add(self.setup,text="01  試験・模範解答")
        self.tabs.add(self.batch,text="02  一括採点・PDF出力")
        self.build_setup(); self.build_batch(); self.refresh_questions()
        self.after(100,self.poll)

    def schedule_background(self,event=None):
        if self.bg_job is not None:self.after_cancel(self.bg_job)
        self.bg_job=self.after(45,self.paint_background)

    def paint_background(self):
        self.bg_job=None
        canvas=self.backdrop;w=max(1,canvas.winfo_width());h=max(1,canvas.winfo_height())
        canvas.delete("all")
        if self.bg_source is not None:
            image=ImageOps.fit(self.bg_source,(w,h),Image.Resampling.LANCZOS)
            self.bg_photo=ImageTk.PhotoImage(image)
            canvas.create_image(0,0,image=self.bg_photo,anchor="nw")
        # A light header panel preserves contrast across the artwork.
        canvas.create_rectangle(34,18,min(w-34,585),98,fill="#fffaf4",outline=LINE)
        if self.header_icon is not None:
            canvas.create_image(44,24,image=self.header_icon,anchor="nw")
        title_x=124 if self.header_icon is not None else 52
        canvas.create_text(title_x,37,text="ScoreFlow",font=("Segoe UI",26,"bold"),fill=NAVY,anchor="nw")
        canvas.create_text(title_x+2,77,text="SMART GRADING  /  PRECISION EDITION",font=("Segoe UI",10,"bold"),fill=TEAL,anchor="w")
        canvas.create_text(w-38,34,text="LOCAL  •  OFFLINE",font=("Segoe UI",12,"bold"),fill=NAVY,anchor="ne")
        canvas.create_text(w-38,59,text="答案・成績はPC内で処理",font=("Yu Gothic UI",10),fill=NAVY,anchor="ne")
        canvas.create_text(w/2,h-15,text="ScoreFlow v0.3   |   ローカル採点アプリ",font=("Segoe UI",9),fill=NAVY)

    def close(self):
        if self.busy:
            messagebox.showinfo("処理中","処理完了後に終了してください。"); return
        if self.work: self.work.cleanup()
        self.destroy()

    def button(self,parent,text,command,accent=False,**kw):
        b=ttk.Button(parent,text=text,command=command,style="Accent.TButton" if accent else "TButton")
        b.pack(**kw); return b

    def build_setup(self):
        top=ttk.Frame(self.setup); top.pack(fill="x")
        self.meta={}
        for i,(key,title) in enumerate([("date","試験日（YYYY-MM-DD）"),("subject","科目"),("title","試験名")]):
            panel=ttk.Frame(top); panel.pack(side="left",fill="x",expand=True,padx=5)
            ttk.Label(panel,text=title).pack(anchor="w")
            v=tk.StringVar(value=self.exam[key]); self.meta[key]=v
            ttk.Entry(panel,textvariable=v).pack(fill="x",pady=(4,8))
        line=ttk.Frame(self.setup); line.pack(fill="x",pady=6)
        ttk.Label(line,text="用紙方向").pack(side="left")
        self.orientation=tk.StringVar(value="A4 縦")
        ttk.Combobox(line,textvariable=self.orientation,values=["A4 縦","A4 横"],state="readonly",width=9).pack(side="left",padx=7)
        ttk.Label(line,text="マーク形状").pack(side="left",padx=(14,0))
        self.shape=tk.StringVar(value="円形")
        ttk.Combobox(line,textvariable=self.shape,values=["円形","縦長楕円","横長楕円"],state="readonly",width=10).pack(side="left",padx=7)
        self.button(line,"問題数・選択肢設定",self.configure_count,side="right")
        tools=ttk.Frame(self.setup); tools.pack(fill="x",pady=8)
        self.button(tools,"模範解答を編集",self.edit_question,True,side="left",padx=(0,5))
        self.button(tools,"範囲一括設定",self.edit_range,side="left",padx=5)
        self.button(tools,"正答一括入力",self.paste_keys,side="left",padx=5)
        self.button(tools,"設定を開く",self.load_exam,side="right",padx=5)
        self.button(tools,"設定を保存",self.save_exam,side="right",padx=5)
        frame=ttk.Frame(self.setup); frame.pack(fill="both",expand=True)
        self.qtree=ttk.Treeview(frame,columns=("num","section","choices","required","key","points","mode","partial"),show="headings",selectmode="browse")
        for c,t,w in zip(self.qtree["columns"],["番号","大問","選択肢数","選択数","模範解答","満点","採点方式","部分点/正解"],[55,110,80,75,120,70,130,110]):
            self.qtree.heading(c,text=t); self.qtree.column(c,width=w,anchor="center")
        sc=ttk.Scrollbar(frame,orient="vertical",command=self.qtree.yview); self.qtree.configure(yscrollcommand=sc.set)
        self.qtree.pack(side="left",fill="both",expand=True); sc.pack(side="right",fill="y")
        self.qtree.bind("<Double-1>",lambda e:self.edit_question())
        bottom=ttk.Frame(self.setup); bottom.pack(fill="x",pady=(12,0))
        self.total_label=ttk.Label(bottom,text="",font=("Yu Gothic UI",13,"bold")); self.total_label.pack(side="left")
        self.button(bottom,"白紙マークシート PDF",lambda:self.sheet(False),True,side="right",padx=5)
        self.button(bottom,"模範解答 PDF",lambda:self.sheet(True),side="right",padx=5)
        self.button(bottom,"用紙プレビュー",self.preview_sheet,side="right",padx=5)

    def sync(self,keys=False):
        for k,v in self.meta.items(): self.exam[k]=v.get().strip()
        self.exam["orientation"]="portrait" if self.orientation.get()=="A4 縦" else "landscape"
        self.exam["shape"]={"円形":"circle","縦長楕円":"vertical","横長楕円":"horizontal"}[self.shape.get()]
        date.fromisoformat(self.exam["date"])
        if not self.exam["subject"] or not self.exam["title"]: raise ValueError("科目・試験名を入力してください。")
        core.validate(self.exam,keys)

    def guard(self):
        if self.busy:
            messagebox.showwarning("処理中","処理完了後に操作してください。"); return False
        if self.results:
            if not messagebox.askyesno("採点結果","設定を変えると現在の採点結果を破棄します。出力済みですか？"): return False
            self.clear_results()
        return True

    def refresh_questions(self):
        self.qtree.delete(*self.qtree.get_children())
        for i,q in enumerate(self.exam["questions"]):
            self.qtree.insert("","end",iid=str(i),values=(i+1,q["section"],q["choices"],q["required"]," / ".join(q["key"]) or "未設定",q["points"],"完全一致" if q["mode"]=="exact" else "部分点",q["partial"]))
        n=len(self.exam["questions"]); k=sum(bool(q["key"]) for q in self.exam["questions"])
        self.total_label.config(text=f"{n}問  |  {sum(q['points'] for q in self.exam['questions']):g}点満点  |  正答登録 {k}/{n}")

    def dialog(self,title):
        win=tk.Toplevel(self); win.title(title); win.transient(self); win.grab_set()
        win.configure(bg=BG); win.resizable(True,True)
        f=ttk.Frame(win,padding=20); f.pack(fill="both",expand=True)
        return win,f

    def configure_count(self):
        if not self.guard(): return
        n=simpledialog.askinteger("問題数","問題数（1〜100）",initialvalue=len(self.exam["questions"]),minvalue=1,maxvalue=100,parent=self)
        if n is None:return
        c=simpledialog.askinteger("選択肢数","新規問題の選択肢数（2〜10）",initialvalue=4,minvalue=2,maxvalue=10,parent=self)
        if c is None:return
        old=self.exam["questions"]
        self.exam["questions"]=old[:n]+[{"section":"大問1","choices":c,"required":1,"key":[],"points":1,"mode":"exact","partial":.5} for _ in range(max(0,n-len(old)))]
        if messagebox.askyesno("選択肢","既存問題にも同じ選択肢数を適用しますか？"):
            for q in self.exam["questions"]:
                q["choices"]=c; q["required"]=min(q["required"],c)
                if len(q["key"])!=q["required"] or not set(q["key"])<=set(core.labels(c)):q["key"]=[]
        self.refresh_questions()

    def edit_question(self):
        selection=self.qtree.selection()
        if not selection: messagebox.showinfo("問題を選択","一覧から編集する問題を選択してください。"); return
        if not self.guard():return
        i=int(selection[0]); q=self.exam["questions"][i]
        self.rule_dialog(i,i,q,True)

    def edit_range(self):
        if not self.guard():return
        start=simpledialog.askinteger("範囲","開始問題番号",minvalue=1,maxvalue=len(self.exam["questions"]),parent=self)
        if start is None:return
        end=simpledialog.askinteger("範囲","終了問題番号",minvalue=start,maxvalue=len(self.exam["questions"]),parent=self)
        if end is None:return
        self.rule_dialog(start-1,end-1,self.exam["questions"][start-1],False)

    def rule_dialog(self,start,end,q,edit_key):
        win,f=self.dialog(f"第{start+1}問"+(f"〜第{end+1}問" if end!=start else "")+" 設定")
        values={}
        for k,title in [("section","大問名"),("choices","選択肢数（2〜10）"),("required","正答の選択数"),("points","満点"),("partial","正解1つあたりの部分点")]:
            ttk.Label(f,text=title).pack(anchor="w")
            v=tk.StringVar(value=str(q[k]));values[k]=v
            ttk.Entry(f,textvariable=v,width=32).pack(fill="x",pady=(2,8))
        mode=tk.StringVar(value="完全一致" if q["mode"]=="exact" else "部分点")
        ttk.Combobox(f,textvariable=mode,values=["完全一致","部分点"],state="readonly").pack(fill="x",pady=6)
        checks=[]
        if edit_key:
            ttk.Label(f,text="模範解答（正答をクリック）").pack(anchor="w",pady=6)
            marks=ttk.Frame(f);marks.pack(fill="x")
            for j in range(10):
                v=tk.BooleanVar(value=str(j+1) in q["key"]);checks.append(v)
                ttk.Checkbutton(marks,text=str(j+1),variable=v).grid(row=j//5,column=j%5,padx=4,pady=4)
        def save():
            try:
                rule={k:values[k].get().strip() for k in values}
                if not rule["section"]:raise ValueError("大問名を入力してください")
                for k in ("choices","required"):rule[k]=int(rule[k])
                for k in ("points","partial"):rule[k]=float(rule[k])
                rule["mode"]="exact" if mode.get()=="完全一致" else "partial"
                new=json.loads(json.dumps(self.exam))
                for i in range(start,end+1):
                    old=new["questions"][i]["key"]
                    key=[str(j+1) for j,v in enumerate(checks) if v.get()] if edit_key else old
                    if edit_key and (len(key)!=rule["required"] or not set(key)<=set(core.labels(rule["choices"]))):
                        raise ValueError("正答の数・番号を確認してください")
                    if not edit_key and (len(key)!=rule["required"] or not set(key)<=set(core.labels(rule["choices"]))):key=[]
                    new["questions"][i]={**rule,"key":key}
                core.validate(new);self.exam=new; self.refresh_questions();win.destroy()
            except Exception as e:messagebox.showerror("設定エラー",str(e),parent=win)
        self.button(f,"設定を確定",save,True,fill="x",pady=(10,0))

    def paste_keys(self):
        if not self.guard():return
        win,f=self.dialog("模範解答 一括入力")
        ttk.Label(f,text="1行に1問の正答。複数選択は 2,4 のように入力。全問題分を入力してください。").pack(anchor="w")
        t=tk.Text(f,width=50,height=22,font=FONT);t.pack(fill="both",expand=True,pady=8)
        t.insert("1.0","\n".join(",".join(q["key"]) for q in self.exam["questions"]))
        def save():
            try:
                lines=t.get("1.0","end-1c").split("\n")
                if len(lines)!=len(self.exam["questions"]):raise ValueError("行数が問題数と一致しません")
                new=json.loads(json.dumps(self.exam))
                for q,line in zip(new["questions"],lines):
                    q["key"]=[x for x in re.split(r"[,、\s]+",line.strip()) if x]
                core.validate(new,True);self.exam=new;self.refresh_questions();win.destroy()
            except Exception as e:messagebox.showerror("入力エラー",str(e),parent=win)
        self.button(f,"正答を登録",save,True,fill="x")

    def save_exam(self):
        try:
            self.sync();p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("ScoreFlow設定","*.json")])
            if p:Path(p).write_text(json.dumps(self.exam,ensure_ascii=False,indent=2),encoding="utf-8")
        except Exception as e:messagebox.showerror("保存エラー",str(e))

    def load_exam(self):
        if not self.guard():return
        p=filedialog.askopenfilename(filetypes=[("ScoreFlow設定","*.json")])
        if not p:return
        try:
            x=json.loads(Path(p).read_text(encoding="utf-8"));core.validate(x)
            date.fromisoformat(x["date"])
            for k,v in self.meta.items():v.set(x[k])
            self.orientation.set("A4 縦" if x["orientation"]=="portrait" else "A4 横")
            self.shape.set({"circle":"円形","vertical":"縦長楕円","horizontal":"横長楕円"}[x["shape"]])
            self.exam=x;self.refresh_questions()
        except Exception as e:messagebox.showerror("読込エラー",str(e))

    def preview_sheet(self):
        try:
            self.sync()
            with tempfile.TemporaryDirectory(prefix="scoreflow-preview-") as tmp:
                path=Path(tmp)/"preview.pdf"
                core.make_sheet(self.exam,path)
                with fitz.open(path) as doc:
                    pix=doc[0].get_pixmap(matrix=fitz.Matrix(1.2,1.2),alpha=False)
                    im=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
            win,f=self.dialog("印刷用マークシート プレビュー")
            sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
            im.thumbnail((max(300,sw-120),max(300,sh-190)),Image.Resampling.LANCZOS)
            photo=ImageTk.PhotoImage(im)
            label=ttk.Label(f,image=photo);label.image=photo;label.pack()
            self.button(f,"閉じる",win.destroy,True,fill="x",pady=(8,0))
        except Exception as e:messagebox.showerror("プレビューエラー",str(e))

    def sheet(self,key):
        try:
            self.sync(key);p=filedialog.asksaveasfilename(defaultextension=".pdf",initialfile="answer-key.pdf" if key else "answer-sheet.pdf",filetypes=[("PDF","*.pdf")])
            if p:core.make_sheet(self.exam,p,key);messagebox.showinfo("PDF作成完了",p)
        except Exception as e:messagebox.showerror("PDF作成エラー",str(e))

    def build_batch(self):
        top=ttk.Frame(self.batch);top.pack(fill="x")
        self.button(top,"名簿CSVを読み込む",self.roster_load,side="left")
        self.button(top,"答案PDFを一括採点",self.start_batch,True,side="left",padx=8)
        self.button(top,"個別PDFを出力",self.export,True,side="right")
        self.button(top,"答案を確認・修正",self.review,side="right",padx=8)
        self.button(top,"次の要確認",self.next_review,side="right")
        self.status=ttk.Label(self.batch,text="試験設定と模範解答を登録してください。")
        self.status.pack(anchor="w",pady=(12,4))
        self.progress=ttk.Progressbar(self.batch,mode="determinate");self.progress.pack(fill="x",pady=(0,10))
        f=ttk.Frame(self.batch);f.pack(fill="both",expand=True)
        self.rtree=ttk.Treeview(f,columns=("page","id","name","score","status"),show="headings",selectmode="browse")
        for c,t,w in zip(self.rtree["columns"],["ページ","学年・組・番号","氏名","合計点","確認状況"],[90,160,200,100,300]):
            self.rtree.heading(c,text=t);self.rtree.column(c,width=w,anchor="center" if c!="status" else "w")
        sc=ttk.Scrollbar(f,orient="vertical",command=self.rtree.yview);self.rtree.configure(yscrollcommand=sc.set)
        self.rtree.pack(side="left",fill="both",expand=True);sc.pack(side="right",fill="y")
        self.rtree.tag_configure("warn",foreground="#ab4b17")
        self.rtree.bind("<Double-1>",lambda e:self.review())

    def roster_load(self):
        if not self.guard():return
        p=filedialog.askopenfilename(filetypes=[("名簿 CSV","*.csv")])
        if not p:return
        try:self.roster=core.load_roster(p);self.status.config(text=f"名簿 {len(self.roster)}名 読み込み完了")
        except Exception as e:messagebox.showerror("名簿エラー",str(e))

    def clear_results(self):
        self.results=[];self.rtree.delete(*self.rtree.get_children())
        if self.work:self.work.cleanup();self.work=None

    def start_batch(self):
        if not self.guard():return
        try:self.sync(True)
        except Exception as e:messagebox.showerror("試験設定",str(e));return
        paths=filedialog.askopenfilenames(filetypes=[("PDF","*.pdf")])
        if not paths:return
        self.clear_results();self.work=tempfile.TemporaryDirectory(prefix="scoreflow-")
        self.batch_exam=json.loads(json.dumps(self.exam));self.busy=True
        self.tabs.tab(self.setup,state="disabled")
        self.progress["value"]=0
        threading.Thread(target=self.scan_worker,args=(paths,self.batch_exam,dict(self.roster),Path(self.work.name)),daemon=True).start()

    def scan_worker(self,paths,exam,roster,folder):
        docs=[];i=0
        try:
            for path in paths:docs.append(fitz.open(path))
            total=sum(len(d) for d in docs)
            self.events.put(("total",total))
            for doc in docs:
                for page in doc:
                    i+=1;imgpath=folder/f"{i:05}.png"
                    try:
                        img=core.render(page)
                        normal=core.normalize(img,exam)
                        if not cv2.imwrite(str(imgpath),normal):raise OSError("一時画像を保存できません")
                        r=core.recognize(normal,exam,roster)
                        if roster and r["id"] not in roster:
                            r["flags"].append("名簿照合");r["approved"]=False
                        r.update({"page":i,"image":str(imgpath)})
                    except Exception as e:
                        r={"page":i,"id":"","name":"","answers":[],"flags":[str(e)],"approved":False,"error":True}
                    self.events.put(("result",r))
        except Exception as e:self.events.put(("error",str(e)))
        finally:
            for doc in docs:doc.close()
            self.events.put(("done",None))

    def poll(self):
        try:
            for _ in range(40):
                kind,data=self.events.get_nowait()
                if kind=="total":self.progress["maximum"]=max(1,data);self.status.config(text=f"{data}ページを処理中")
                elif kind=="result":
                    self.results.append(data);self.update_row(len(self.results)-1);self.progress["value"]=len(self.results)
                    self.status.config(text=f"採点処理中 {len(self.results)}/{int(self.progress['maximum'])}")
                elif kind=="error":messagebox.showerror("処理エラー",data)
                elif kind=="done":
                    self.busy=False;self.tabs.tab(self.setup,state="normal");self.check_duplicates();self.summary()
                elif kind=="export_done":
                    self.busy=False;self.tabs.tab(self.setup,state="normal")
                    self.summary();messagebox.showinfo("PDF出力",data)
        except queue.Empty:pass
        self.after(100,self.poll)

    def check_duplicates(self):
        ids={}
        for i,r in enumerate(self.results):
            if not r.get("error") and re.fullmatch(r"\d{5}",r["id"]):ids.setdefault(r["id"],[]).append(i)
        for group in ids.values():
            if len(group)>1:
                for i in group:
                    r=self.results[i]
                    if "番号重複" not in r["flags"]:r["flags"].append("番号重複")
                    r["approved"]=False;self.update_row(i)

    def update_row(self,i):
        r=self.results[i]
        score="—" if r.get("error") else f"{core.totals(self.batch_exam,r)[2]:g}"
        state="確認済み" if r["approved"] else " / ".join(r["flags"]) or "要確認"
        vals=(r["page"],r["id"],r["name"],score,state)
        if self.rtree.exists(str(i)):self.rtree.item(str(i),values=vals,tags=() if r["approved"] else ("warn",))
        else:self.rtree.insert("","end",iid=str(i),values=vals,tags=() if r["approved"] else ("warn",))

    def summary(self):
        n=len(self.results);ok=sum(r["approved"] for r in self.results)
        self.status.config(text=f"{n}ページ  |  確認済み {ok}  |  要確認 {n-ok}")

    def next_review(self):
        if self.busy:return
        pending=[i for i,r in enumerate(self.results) if not r["approved"]]
        if not pending:
            messagebox.showinfo("確認状況","要確認の答案はありません。");return
        selected=self.rtree.selection()
        current=int(selected[0]) if selected else -1
        index=next((i for i in pending if i>current),pending[0])
        self.rtree.selection_set(str(index));self.rtree.focus(str(index));self.rtree.see(str(index))
        self.review()

    def review(self):
        if self.busy:return
        sel=self.rtree.selection()
        if not sel:return
        i=int(sel[0]);r=self.results[i]
        if r.get("error"):
            messagebox.showwarning("再スキャンが必要","用紙照合に失敗しました。設定を確認して再スキャンしてください。\n"+str(r["flags"]));return
        win,f=self.dialog(f"答案 {r['page']} 確認")
        win.geometry("1040x700")
        left=ttk.Frame(f);left.pack(side="left",fill="both",expand=True)
        right=ttk.Frame(f);right.pack(side="right",fill="both",expand=True,padx=(12,0))
        img=Image.open(r["image"]);img.thumbnail((520,590))
        photo=ImageTk.PhotoImage(img);label=ttk.Label(left,image=photo);label.image=photo;label.pack()
        ttk.Label(right,text="番号（学年1桁＋組2桁＋出席番号2桁）").pack(anchor="w")
        ident=tk.StringVar(value=r["id"]);ttk.Entry(right,textvariable=ident).pack(fill="x")
        ttk.Label(right,text="氏名（名簿照合または手入力）").pack(anchor="w",pady=(6,0))
        name=tk.StringVar(value=r["name"]);ttk.Entry(right,textvariable=name).pack(fill="x")
        def lookup():
            if ident.get() in self.roster:name.set(self.roster[ident.get()])
        self.button(right,"名簿から氏名を取得",lookup,fill="x",pady=4)
        ttk.Label(right,text="解答：1行に1問、複数選択は 2,4。空欄は未回答。").pack(anchor="w",pady=5)
        t=tk.Text(right,height=17,width=32,font=FONT);t.pack(fill="both",expand=True)
        t.insert("1.0","\n".join(",".join(x) for x in r["answers"]))
        ttk.Label(right,text="要確認: "+", ".join(r["flags"]),wraplength=420).pack(anchor="w",pady=5)
        if r.get("reviews"):
            def inspect_marks():
                popup=tk.Toplevel(win);popup.title("要確認マーク 拡大表示")
                popup.transient(win);popup.geometry("780x460")
                panel=ttk.Frame(popup,padding=12);panel.pack(fill="both",expand=True)
                index=tk.IntVar(value=0)
                heading=ttk.Label(panel,text="",font=("Yu Gothic UI",13,"bold"));heading.pack(anchor="w")
                image_label=ttk.Label(panel);image_label.pack(pady=10)
                detail=ttk.Label(panel,text="",wraplength=740,justify="left");detail.pack(anchor="w")
                answer=ttk.Entry(panel,width=30);answer.pack(anchor="w",pady=8)
                ttk.Label(panel,text="確定する数字をカンマ区切りで入力（未回答は空欄）").pack(anchor="w")
                lay=core.layout(self.batch_exam)
                def show():
                    review=r["reviews"][index.get()]
                    is_id=review["kind"]=="id";j=review["index"]
                    bubbles=lay["ids"][j] if is_id else lay["questions"][j]["bubbles"]
                    heading.config(text=f"{index.get()+1}/{len(r['reviews'])}  "+(f"番号欄 {j+1}" if is_id else f"第{j+1}問"))
                    s=core.DPI/72
                    x0=min(b[0]-b[2] for b in bubbles)-4
                    x1=max(b[0]+b[2] for b in bubbles)+4
                    y=bubbles[0][1]
                    with Image.open(r["image"]) as src:
                        crop=src.crop(tuple(round(v*s) for v in (x0,y-9,x1,y+8)))
                    crop=crop.resize((min(720,crop.width*2),max(55,crop.height*2)),Image.Resampling.NEAREST)
                    ph=ImageTk.PhotoImage(crop);image_label.config(image=ph);image_label.image=ph
                    lines=[]
                    for k,e in enumerate(review["evidence"]):
                        if e["state"]!="blank":
                            lines.append(f"{k if is_id else k+1}: {e['reason']} / 面積 {e.get('coverage',0)*100:.0f}% / 濃度 {e.get('mean',0)*100:.0f}%")
                    detail.config(text="\n".join(lines) or "明瞭なマークがありません")
                    answer.delete(0,"end")
                    if is_id:
                        val=ident.get()
                        answer.insert(0,val[j] if len(val)==5 and val[j].isdigit() else "")
                    else:
                        answer.insert(0,t.get(f"{j+1}.0",f"{j+1}.end"))
                def apply():
                    review=r["reviews"][index.get()];j=review["index"];val=answer.get().strip()
                    if review["kind"]=="id":
                        if not re.fullmatch(r"[0-9]",val):
                            messagebox.showerror("入力","番号欄は数字1つを入力してください",parent=popup);return
                        old=list(ident.get().ljust(5,"?")[:5]);old[j]=val;ident.set("".join(old));lookup()
                    else:
                        marks=[x for x in re.split(r"[,、\s]+",val) if x]
                        q=self.batch_exam["questions"][j]
                        if len(set(marks))!=len(marks) or not set(marks)<=set(core.labels(q["choices"])):
                            messagebox.showerror("入力","選択肢番号を確認してください",parent=popup);return
                        t.delete(f"{j+1}.0",f"{j+1}.end");t.insert(f"{j+1}.0",",".join(marks))
                    if index.get()+1<len(r["reviews"]):
                        index.set(index.get()+1);show()
                    else:popup.destroy()
                nav=ttk.Frame(panel);nav.pack(fill="x",pady=10)
                self.button(nav,"前へ",lambda:(index.set(max(0,index.get()-1)),show()),side="left")
                self.button(nav,"次へ",lambda:(index.set(min(len(r["reviews"])-1,index.get()+1)),show()),side="left",padx=4)
                self.button(nav,"修正を反映・次へ",apply,True,side="right")
                popup.grab_set()
                popup.bind("<Destroy>",lambda e:win.grab_set() if e.widget==popup and win.winfo_exists() else None)
                show()
            self.button(right,"要確認マークを拡大して確認",inspect_marks,True,fill="x",pady=4)
        def approve():
            try:
                sid=ident.get().strip()
                if not re.fullmatch(r"[1-9]\d{4}",sid) or sid[-2:]=="00":raise ValueError("番号を5桁で入力してください")
                if any(j!=i and other["id"]==sid for j,other in enumerate(self.results)):raise ValueError("番号が重複しています")
                lines=t.get("1.0","end-1c").split("\n")
                if len(lines)!=len(self.batch_exam["questions"]):raise ValueError("行数が問題数と異なります")
                answers=[]
                for q,line in zip(self.batch_exam["questions"],lines):
                    a=[x for x in re.split(r"[,、\s]+",line.strip()) if x]
                    if len(set(a))!=len(a) or not set(a)<=set(core.labels(q["choices"])):raise ValueError("選択肢番号が不正です")
                    answers.append(a)
                r.update(id=sid,name=name.get().strip() or self.roster.get(sid,""),answers=answers,flags=[],reviews=[],approved=True)
                self.update_row(i);self.summary();win.destroy()
            except Exception as e:messagebox.showerror("確認エラー",str(e),parent=win)
        self.button(right,"確認・採点を確定",approve,True,fill="x",pady=7)

    def export(self):
        if self.busy:return
        if not self.results:messagebox.showinfo("出力","先に答案を読み込んでください");return
        self.check_duplicates()
        pending=sum(not r["approved"] for r in self.results)
        if pending:
            messagebox.showwarning("未確認答案",f"{pending}件が未確認です。修正または再スキャン後に出力してください。");return
        path=filedialog.askdirectory(title="採点済みPDFの保存先")
        if not path:return
        self.busy=True;self.tabs.tab(self.setup,state="disabled")
        threading.Thread(target=self.export_worker,args=(Path(path),),daemon=True).start()

    def export_worker(self,folder):
        count=0
        try:
            # Create a fresh subfolder so existing output is never overwritten.
            out=Path(tempfile.mkdtemp(prefix="ScoreFlow-",dir=folder))
            for r in self.results:
                name=re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",r["name"]).strip(" .")[:50]
                filename=r["id"]+("_"+name if name else "")+".pdf"
                core.export_pdf(self.batch_exam,r,r["image"],out/filename)
                count+=1
            sections=core.layout(self.batch_exam)["sections"]
            with (out/"results.csv").open("w",encoding="utf-8-sig",newline="") as f:
                writer=csv.writer(f);writer.writerow(["学年","組","番号","氏名",*sections,"合計"])
                for r in self.results:
                    _,s,total=core.totals(self.batch_exam,r)
                    name=r["name"]
                    if name.startswith(("=","+","-","@","\t","\r")):name="'"+name
                    writer.writerow([r["id"][0],r["id"][1:3],r["id"][3:5],name,*s.values(),total])
            self.events.put(("export_done",f"{count}人分のPDFと成績CSVを保存しました。\n{out}"))
        except Exception as e:self.events.put(("export_done",f"出力中断（{count}件保存済み）: {e}"))


if __name__=="__main__":
    App().mainloop()
