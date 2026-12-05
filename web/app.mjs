import * as pdfjs from "./vendor/pdf.mjs";
import {PDFDocument} from "./vendor/pdf-lib.esm.min.js";
import JSZip from "./vendor/jszip.min.js";
import * as omr from "./omr.mjs";
pdfjs.GlobalWorkerOptions.workerSrc=new URL("./vendor/pdf.worker.mjs",import.meta.url).href;
const $=id=>document.getElementById(id),clone=x=>JSON.parse(JSON.stringify(x)),el=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e};
const meta=["date","subject","title","orientation","shape"];
$("date").value=new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
let questions=Array.from({length:100},()=>omr.defaultQuestion()),results=[],batchExam=null,roster=Object.create(null),busy=false,modalURL=null;
function exam(){return {version:"web1",...Object.fromEntries(meta.map(k=>[k,$(k).value])),questions:clone(questions)}}
function syncStats(){$("setupStats").textContent=questions.length+"問 · "+questions.reduce((s,q)=>s+q.points,0)+"点満点 · 正答登録 "+questions.filter(q=>q.key.length===q.required).length+"/"+questions.length}
function parseKey(s){return s.trim()?s.trim().split(/[,、\s]+/).map(Number):[]}
function field(value,type,handler,attrs={}){
 const input=el("input");input.type=type;input.value=value;Object.assign(input,attrs);input.addEventListener("change",()=>{handler(input.value);syncStats()});return input
}
function select(value,options,handler){const s=el("select");for(const [v,t] of options){const o=el("option",t);o.value=v;s.append(o)}s.value=value;s.addEventListener("change",()=>handler(s.value));return s}
function renderQuestions(){
 const body=$("questions");body.replaceChildren();
 questions.forEach((q,i)=>{const tr=el("tr");tr.append(el("td",i+1));const inputs=[field(q.section,"text",v=>q.section=v),field(q.choices,"number",v=>q.choices=Number(v),{min:2,max:10}),field(q.required,"number",v=>q.required=Number(v),{min:1,max:10}),field(q.key.join(","),"text",v=>q.key=parseKey(v),{placeholder:"2,4"}),field(q.points,"number",v=>q.points=Number(v),{min:0,step:.5}),select(q.mode,[["exact","完全一致"],["partial","部分点"]],v=>q.mode=v),field(q.partial,"number",v=>q.partial=Number(v),{min:0,step:.5})];
 inputs.forEach(inp=>{const td=el("td");td.append(inp);tr.append(td)});body.append(tr)});$("count").value=questions.length;syncStats()
}
function dialog(title){if(modalURL){URL.revokeObjectURL(modalURL);modalURL=null}$("modalTitle").textContent=title;$("modalBody").replaceChildren();if(!$("modal").open)$("modal").showModal();return $("modalBody")}
$("close").onclick=()=>$("modal").close();
$("modal").addEventListener("close",()=>{if(modalURL){URL.revokeObjectURL(modalURL);modalURL=null}});
function button(text,fn,primary=false){const b=el("button",text);if(primary)b.className="primary";b.onclick=fn;return b}
function label(text,input){const l=el("label",text);l.append(input);return l}
function report(e){console.error(e);alert(e.message||String(e))}
function action(id,fn){$(id).onclick=async()=>{if(busy)return;try{await fn()}catch(e){report(e)}}}
function download(blob,name){const a=el("a");const url=URL.createObjectURL(blob);a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),60000)}
function blobCanvas(c){return new Promise((resolve,reject)=>c.toBlob(b=>b?resolve(b):reject(Error("画像変換に失敗")),"image/png"))}
async function pdfCanvas(c,l){const d=await PDFDocument.create(),p=d.addPage([l.w,l.h]),im=await d.embedPng(await (await blobCanvas(c)).arrayBuffer());p.drawImage(im,{x:0,y:0,width:l.w,height:l.h});return d.save()}
function lock(value){busy=value;document.querySelectorAll("main button,main input,main select").forEach(x=>x.disabled=value)}
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>{if(busy)return;document.querySelectorAll("[data-tab]").forEach(x=>x.classList.toggle("active",x===b));$("setup").hidden=b.dataset.tab!=="setup";$("scan").hidden=b.dataset.tab!=="scan"});
action("resize",()=>{const n=Number($("count").value),c=Number($("choices").value);if(!Number.isInteger(n)||n<1||n>100||!Number.isInteger(c)||c<2||c>10)throw Error("問題数1〜100、選択肢2〜10");if(n<questions.length&&!confirm("末尾の問題を削除しますか？"))return;questions=questions.slice(0,n);while(questions.length<n)questions.push(omr.defaultQuestion(c));if(confirm("すべての問題の選択肢数を "+c+" にそろえますか？"))questions.forEach(q=>{q.choices=c;q.required=Math.min(c,q.required);q.key=q.key.filter(k=>k<=c)});renderQuestions()});
action("range",()=>{const body=dialog("範囲一括設定"),grid=el("div");grid.className="fields";const fields={};
 for(const [k,t,v,type] of [["start","開始",1,"number"],["end","終了",questions.length,"number"],["section","大問","大問1","text"],["choices","選択肢数",4,"number"],["required","正答選択数",1,"number"],["points","満点",1,"number"],["partial","部分点",.5,"number"]]){const i=el("input");i.type=type;i.value=v;fields[k]=i;grid.append(label(t,i))}
 const mode=select("exact",[["exact","完全一致"],["partial","部分点"]],()=>{});grid.append(label("採点方式",mode));body.append(grid,button("適用",()=>{try{const a=Number(fields.start.value),b=Number(fields.end.value);if(!Number.isInteger(a)||!Number.isInteger(b)||a<1||b<a||b>questions.length)throw Error("範囲を確認してください");const q={section:fields.section.value,choices:Number(fields.choices.value),required:Number(fields.required.value),points:Number(fields.points.value),partial:Number(fields.partial.value),mode:mode.value};const next=clone(questions);for(let i=a-1;i<b;i++){next[i]={...next[i],...q};if(next[i].key.length!==q.required||next[i].key.some(k=>k>q.choices))next[i].key=[]}omr.validate({...exam(),questions:next});questions=next;renderQuestions();$("modal").close()}catch(e){report(e)}},true))});
action("keys",()=>{const body=dialog("模範解答 一括入力"),t=el("textarea");t.rows=18;t.value=questions.map(q=>q.key.join(",")).join("\n");body.append(el("p","1行に1問。複数選択は 2,4 と入力。"),t,button("登録",()=>{try{const lines=t.value.split(/\r?\n/);if(lines.length!==questions.length)throw Error("問題数と行数が一致しません");const next=questions.map((q,i)=>({...q,key:parseKey(lines[i])}));omr.validate({...exam(),questions:next},true);questions=next;renderQuestions();$("modal").close()}catch(e){report(e)}},true))});
action("save",()=>{const e=exam();omr.validate(e);download(new Blob([JSON.stringify(e,null,2)],{type:"application/json"}),"scoreflow-exam.json")});
action("load",()=>$("configFile").click());$("configFile").onchange=async()=>{try{const file=$("configFile").files[0];if(!file)return;const e=JSON.parse(await file.text());if(e.version!=="web1")throw Error("Web版の設定ファイルを選択してください");omr.validate(e);for(const k of meta)$(k).value=e[k];questions=e.questions;renderQuestions()}catch(e){report(e)}finally{$("configFile").value=""}};
action("preview",async()=>{const c=await omr.sheet(exam());const b=dialog("印刷用マークシート");c.className="preview";b.append(c)});
for(const [id,key] of [["blank",false],["keypdf",true]])action(id,async()=>{const e=exam(),c=await omr.sheet(e,key);download(new Blob([await pdfCanvas(c,omr.layout(e))],{type:"application/pdf"}),key?"模範解答.pdf":"マークシート.pdf")});
function csvRows(s){let rows=[],row=[],v="",quoted=false;for(let i=0;i<s.length;i++){const c=s[i];if(c==='"'){if(quoted&&s[i+1]==='"'){v+='"';i++}else quoted=!quoted}else if(!quoted&&c===","){row.push(v);v=""}else if(!quoted&&c==="\n"){row.push(v.replace(/\r$/,""));rows.push(row);row=[];v=""}else v+=c}if(quoted)throw Error("CSVの引用符が閉じていません");if(v||row.length){row.push(v.replace(/\r$/,""));rows.push(row)}return rows}
async function getRoster(){const f=$("roster").files[0];if(!f)return Object.create(null);const rows=csvRows((await f.text()).replace(/^\ufeff/,"")),header=rows.shift()||[],idx=["grade","class","number","name"].map(x=>header.indexOf(x));if(idx.some(i=>i<0))throw Error("名簿CSVの列名を確認");const r=Object.create(null);for(const row of rows){if(row.every(x=>!x.trim()))continue;const [g,c,n]=idx.slice(0,3).map(i=>Number(row[i]));if(!Number.isInteger(g)||g<1||g>9||!Number.isInteger(c)||c<0||c>99||!Number.isInteger(n)||n<1||n>99)throw Error("名簿の番号が範囲外");const sid=""+g+String(c).padStart(2,"0")+String(n).padStart(2,"0");if(Object.hasOwn(r,sid))throw Error("名簿の番号重複");r[sid]=row[idx[3]]||""}return r}
function duplicates(){const ids=new Map();results.forEach(r=>{if(r.error||!r.id.includes("?")){if(!ids.has(r.id))ids.set(r.id,[]);ids.get(r.id).push(r)}});for(const a of ids.values())if(a.length>1)for(const r of a){if(r.error)continue;if(!r.flags.includes("番号重複"))r.flags.push("番号重複");r.approved=false}}
function renderResults(){const b=$("results");b.replaceChildren();results.forEach((r,i)=>{const tr=el("tr"),total=r.error?"—":omr.totals(batchExam,r.answers).total;for(const t of [r.page,r.id,r.name,total,r.approved?"確認済み":r.flags.join(" / ")])tr.append(el("td",t));tr.children[4].className=r.approved?"good":"warning";const td=el("td");td.append(button(r.error?"詳細":"確認",()=>review(i)));tr.append(td);b.append(tr)});const ok=results.filter(r=>r.approved).length;$("status").textContent=results.length+"ページ · 確認済み "+ok+" · 要確認 "+(results.length-ok)}
const yieldUI=()=>new Promise(r=>setTimeout(r,0));
action("start",async()=>{
 const e=exam();omr.validate(e,true);const files=[...$("files").files];if(!files.length)throw Error("答案PDFを選択してください");if(results.length&&!confirm("現在の結果を破棄しますか？"))return;
 roster=await getRoster();batchExam=e;results=[];lock(true);$("progress").max=1;$("progress").value=0;let page=0,completed=0;
 try{for(let fi=0;fi<files.length;fi++){
 const f=files[fi],doc=await pdfjs.getDocument({data:new Uint8Array(await f.arrayBuffer()),isEvalSupported:false,enableXfa:false,useSystemFonts:true}).promise;
 try{for(let j=1;j<=doc.numPages;j++){page++;$("status").textContent="採点中 "+(fi+1)+"/"+files.length+"ファイル · "+j+"/"+doc.numPages+"ページ";$("progress").value=(fi+(j-1)/doc.numPages)/files.length;await yieldUI();
 let p,c;try{p=await doc.getPage(j);const vp=p.getViewport({scale:omr.SCALE});if(vp.width*vp.height>24000000)throw Error("用紙が大きすぎます。A4にしてください");c=el("canvas");c.width=Math.ceil(vp.width);c.height=Math.ceil(vp.height);await p.render({canvasContext:c.getContext("2d",{willReadFrequently:true}),viewport:vp}).promise;
 const normalized=await omr.normalize(c,e),r=omr.recognize(normalized,e,roster);r.page=page;r.image=await blobCanvas(normalized.canvas);normalized.canvas.width=0;results.push(r);
 }catch(err){results.push({page,id:"",name:"",flags:[String(err.message||err)],approved:false,error:true})}finally{if(c)c.width=0;if(p)p.cleanup()}completed++;
 }}finally{await doc.destroy()}}
 }catch(err){alert("処理を中断しました: "+err.message);if(results.length)results.push({page:page+1,id:"",name:"",flags:["未処理ファイルがあります"],approved:false,error:true})}
 finally{lock(false);duplicates();renderResults();$("progress").value=1}
});
function review(i){if(busy)return;const r=results[i],body=dialog("答案 "+r.page+" の確認");if(r.error){body.append(el("p",r.flags.join(" / ")),el("p","再スキャンまたは試験設定を確認し、全体を再採点してください。"));return}
 const grid=el("div");grid.className="reviewgrid";const im=el("img");modalURL=URL.createObjectURL(r.image);im.src=modalURL;const right=el("div"),id=el("input"),name=el("input"),answers=el("textarea");id.value=r.id;name.value=r.name;answers.rows=16;answers.value=r.answers.map(a=>a.join(",")).join("\n");
 id.onchange=()=>{if(Object.hasOwn(roster,id.value))name.value=roster[id.value]};right.append(label("学年1桁・組2桁・番号2桁",id),label("氏名",name),label("解答（1行1問・複数はカンマ区切り）",answers));const warn=el("p",r.flags.join(" / "));warn.className="warning";right.append(warn);
 if(r.reviews?.length){const sel=el("select");for(let j=0;j<r.reviews.length;j++){const v=r.reviews[j],o=el("option",v.kind==="id"?"番号欄 "+(v.index+1):"第"+(v.index+1)+"問");o.value=j;sel.append(o)}const crop=el("canvas"),info=el("p"),update=()=>{const v=r.reviews[Number(sel.value)],l=omr.layout(batchExam),b=v.kind==="id"?l.ids[v.index]:l.questions[v.index].bubbles,x0=b[0][0]-b[0][2]-4,x1=b.at(-1)[0]+b.at(-1)[2]+4,y0=b[0][1]-9;crop.width=Math.round((x1-x0)*omr.SCALE*1.5);crop.height=Math.round(18*omr.SCALE*1.5);crop.style.maxWidth="100%";if(im.complete&&im.naturalWidth)crop.getContext("2d").drawImage(im,x0*omr.SCALE,y0*omr.SCALE,(x1-x0)*omr.SCALE,18*omr.SCALE,0,0,crop.width,crop.height);info.textContent=v.ev.map((e,j)=>(v.kind==="id"?j:j+1)+": "+e.state+" ("+Math.round(e.coverage*100)+"%)").join(" / ")};sel.onchange=update;im.onload=update;right.append(label("要確認箇所の拡大",sel),crop,info)}
 right.append(button("確認・採点確定",()=>{try{const sid=id.value.trim();if(!/^[1-9]\d{4}$/.test(sid)||sid.endsWith("00"))throw Error("番号は5桁");if(results.some((other,j)=>j!==i&&other.id===sid))throw Error("番号が重複");const a=answers.value.split(/\r?\n/).map(parseKey);if(a.length!==batchExam.questions.length||a.some((v,j)=>new Set(v).size!==v.length||v.some(k=>!Number.isInteger(k)||k<1||k>batchExam.questions[j].choices)))throw Error("解答の行数と選択肢を確認");Object.assign(r,{id:sid,name:name.value.trim()||roster[sid]||"",answers:a,flags:[],reviews:[],approved:true});renderResults();$("modal").close()}catch(e){report(e)}},true));grid.append(im,right);body.append(grid)}
action("next",()=>{const i=results.findIndex(r=>!r.approved&&!r.error);if(i<0){alert("修正可能な要確認答案はありません");return}review(i)});
action("clear",()=>{if(confirm("未保存の採点結果を消去しますか？")){results=[];batchExam=null;renderResults();$("progress").value=0}});
function csvCell(v){let s=String(v??"");if(/^[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
action("export",async()=>{if(!results.length)throw Error("答案を読み込んでください");duplicates();if(results.some(r=>!r.approved))throw Error("すべての要確認答案を解決してから出力してください");lock(true);
 try{const zip=new JSZip(),l=omr.layout(batchExam),sections=l.sections.slice(0,-1),rows=[["学年","組","番号","氏名",...sections,"合計"]];for(let i=0;i<results.length;i++){const r=results[i];$("status").textContent="PDF出力 "+(i+1)+"/"+results.length;await yieldUI();const bitmap=await createImageBitmap(r.image),c=el("canvas");c.width=bitmap.width;c.height=bitmap.height;c.getContext("2d").drawImage(bitmap,0,0);bitmap.close();omr.annotate(c,batchExam,r);const name=r.name.replace(/[<>:"/\\|?*\x00-\x1f]/g,"_").slice(0,50);zip.file(r.id+(name?"_"+name:"")+".pdf",await pdfCanvas(c,l));c.width=0;const t=omr.totals(batchExam,r.answers);rows.push([r.id[0],r.id.slice(1,3),r.id.slice(3),r.name,...sections.map(s=>t.sections[s]),t.total])}
 zip.file("results.csv","\ufeff"+rows.map(row=>row.map(csvCell).join(",")).join("\r\n"));const blob=await zip.generateAsync({type:"blob",compression:"STORE",streamFiles:true});download(blob,"ScoreFlow-"+batchExam.date+".zip");$("status").textContent="出力完了 "+results.length+"人";
 }finally{lock(false)}});
renderQuestions();
