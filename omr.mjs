// ScoreFlow Web Edition: deterministic browser-only template and OMR.
export const SCALE=4;
export const defaultQuestion=(choices=4)=>({section:"大問1",choices,required:1,key:[],points:1,mode:"exact",partial:.5});
export function validate(exam,keys=false){
 if(!exam.date||!exam.title.trim()||!exam.subject.trim())throw Error("試験日・科目・試験名を設定してください");
 if(!["portrait","landscape"].includes(exam.orientation)||!["circle","vertical","horizontal"].includes(exam.shape))throw Error("用紙設定が不正です");
 if(!Array.isArray(exam.questions)||exam.questions.length<1||exam.questions.length>100)throw Error("問題数は1〜100問");
 if(new Set(exam.questions.map(q=>q.section)).size>8)throw Error("大問は最大8区分");
 exam.questions.forEach((q,i)=>{
  if(!q.section.trim()||!Number.isInteger(q.choices)||q.choices<2||q.choices>10||!Number.isInteger(q.required)||q.required<1||q.required>q.choices||!Number.isFinite(q.points)||q.points<0||!Number.isFinite(q.partial)||q.partial<0||!["exact","partial"].includes(q.mode))throw Error("第"+(i+1)+"問の設定を確認してください");
  if(keys&&(q.key.length!==q.required||new Set(q.key).size!==q.required||q.key.some(k=>!Number.isInteger(k)||k<1||k>q.choices)))throw Error("第"+(i+1)+"問の正答を設定してください");
 });
}
export function grade(q,a){
 const set=new Set(a),hits=[...set].filter(k=>q.key.includes(k)).length;
 if(set.size===q.required&&hits===q.required)return q.points;
 if(set.size>q.required||q.mode==="exact")return 0;
 return Math.min(q.points,hits*q.partial);
}
export function totals(exam,a){
 const sections=Object.create(null),scores=exam.questions.map((q,i)=>{const n=grade(q,a[i]||[]);sections[q.section]=(sections[q.section]||0)+n;return n});
 return {scores,sections,total:scores.reduce((a,b)=>a+b,0)};
}
export function layout(exam){
 const [w,h]=exam.orientation==="portrait"?[595.28,841.89]:[841.89,595.28];
 const cols=exam.orientation==="portrait"?3:4, rows=Math.ceil(exam.questions.length/cols),cw=(w-56)/cols,rh=Math.min(21,(h-208)/rows);
 const [rx,ry]={circle:[3.5,3.5],vertical:[2.7,4.4],horizontal:[4.7,2.8]}[exam.shape];
 const marks=[[18,18],[w-18,18],[w-18,h-18],[18,h-18]];
 const side=Array.from({length:6},(_,i)=>[173+i*(h-216)/5]).flatMap(([y])=>[[14,y],[w-14,y]]);
 const ids=Array.from({length:5},(_,i)=>Array.from({length:10},(_,j)=>[66+j*18,102+i*11.5,rx,ry]));
 const questions=exam.questions.map((q,i)=>{const x=28+Math.floor(i/rows)*cw,y=184+(i%rows)*rh,d=Math.min(19,(cw-47)/q.choices);return {x,y,bubbles:Array.from({length:q.choices},(_,j)=>[x+31+j*d,y,rx,ry]),score:[x+cw-12,y]}});
 const sections=[...new Set(exam.questions.map(q=>q.section)),"合計"],bw=(w-56)/sections.length;
 const boxes=sections.map((_,i)=>[28+i*bw,58,bw-3,24]);
 return {w,h,marks,side,ids,questions,sections,boxes,code:[w-148,147],cal:[[269,148],[284,148]],name:[260,97,w-288,35]};
}
export async function fingerprint(exam){
 const raw=JSON.stringify(["scoreflow-web-v1",exam.date,exam.subject,exam.title,exam.orientation,exam.shape,exam.questions.map(q=>[q.section,q.choices,q.required])]);
 const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(raw)));
 return Array.from(hash.slice(0,3)).flatMap(b=>Array.from({length:8},(_,i)=>(b>>(7-i))&1));
}
function canvas(w,h){const c=document.createElement("canvas");c.width=Math.round(w);c.height=Math.round(h);return c}
function text(ctx,s,x,y,size=8,color="#111"){ctx.font=size+'px "Yu Gothic", "Hiragino Sans", sans-serif';ctx.fillStyle=color;ctx.fillText(String(s),x,y)}
function bubble(ctx,b,filled){const [x,y,rx,ry]=b;ctx.beginPath();ctx.ellipse(x,y,rx,ry,0,0,Math.PI*2);ctx.lineWidth=.55;ctx.strokeStyle="#111";ctx.stroke();if(filled){ctx.fillStyle="#111";ctx.fill()}}
function rect(ctx,x,y,w,h,fill=true){if(fill){ctx.fillStyle="#111";ctx.fillRect(x,y,w,h)}else{ctx.strokeStyle="#111";ctx.lineWidth=.55;ctx.strokeRect(x,y,w,h)}}
export async function sheet(exam,key=false,student=""){
 validate(exam,key);const l=layout(exam),c=canvas(l.w*SCALE,l.h*SCALE),ctx=c.getContext("2d");
 ctx.fillStyle="white";ctx.fillRect(0,0,c.width,c.height);ctx.scale(SCALE,SCALE);
 l.marks.forEach(([x,y],i)=>{const r=i===0?6.5:4.5;rect(ctx,x-r,y-r,r*2,r*2)});
 l.side.forEach(([x,y])=>rect(ctx,x-2,y-2,4,4));
 l.cal.forEach(([x,y],i)=>rect(ctx,x-3,y-3,6,6,i===0));
 text(ctx,exam.title.slice(0,36),32,35,15);text(ctx,exam.date+"   "+exam.subject.slice(0,30),32,49,9);
 l.boxes.forEach((b,i)=>{rect(ctx,...b,false);text(ctx,l.sections[i].slice(0,10),b[0]+3,b[1]+8,6.5)});
 for(let j=0;j<10;j++)text(ctx,j,64+j*18,91,7);
 l.ids.forEach((row,i)=>{text(ctx,["学年","組 十","組 一","番 十","番 一"][i],28,row[0][1]+2.5,7);row.forEach((b,j)=>bubble(ctx,b,student.length===5&&String(j)===student[i]))});
 rect(ctx,...l.name,false);text(ctx,"氏名",264,106,7);if(key)text(ctx,"模範解答",264,126,11);
 text(ctx,"濃く塗りつぶす。数字は各行1つ。括弧内は選択する数。",28,163,7.5);
 const bits=await fingerprint(exam);bits.forEach((b,j)=>{if(b)rect(ctx,l.code[0]+j*5,l.code[1],4,5)});
 l.questions.forEach((a,i)=>{const q=exam.questions[i];text(ctx,(i+1)+(q.required>1?"("+q.required+")":""),a.x,a.y+3,6.5);a.bubbles.forEach((b,j)=>{bubble(ctx,b,key&&q.key.includes(j+1));text(ctx,j+1,b[0]-2,a.y-5.5,5.5)})});
 return c;
}
export function gray(c){
 const a=c.getContext("2d",{willReadFrequently:true}).getImageData(0,0,c.width,c.height).data;
 const g=new Uint8Array(c.width*c.height);for(let i=0,j=0;i<g.length;i++,j+=4)g[i]=(a[j]*.299+a[j+1]*.587+a[j+2]*.114);
 return {g,w:c.width,h:c.height};
}
function rotate(c,k){if(!k)return c;const swap=k%2,c2=canvas(swap?c.height:c.width,swap?c.width:c.height),ctx=c2.getContext("2d");ctx.translate(c2.width/2,c2.height/2);ctx.rotate(k*Math.PI/2);ctx.drawImage(c,-c.width/2,-c.height/2);return c2}
function square(im,cx,cy,rad,min,max){
 const {g,w,h}=im,x0=Math.max(0,Math.floor(cx-rad)),y0=Math.max(0,Math.floor(cy-rad)),x1=Math.min(w,Math.ceil(cx+rad)),y1=Math.min(h,Math.ceil(cy+rad)),rw=x1-x0,rh=y1-y0;
 if(rw<=0||rh<=0)return null;
 const visited=new Uint8Array(rw*rh),queue=new Int32Array(rw*rh);let best=null;
 for(let y=0;y<rh;y++)for(let x=0;x<rw;x++){
  let ix=y*rw+x;if(visited[ix]||g[(y+y0)*w+x+x0]>150)continue;
  let n=1,head=0,l=x,r=x,t=y,b=y;queue[0]=ix;visited[ix]=1;
  while(head<n){const j=queue[head++],xx=j%rw,yy=Math.floor(j/rw);l=Math.min(l,xx);r=Math.max(r,xx);t=Math.min(t,yy);b=Math.max(b,yy);
   for(const [nx,ny] of [[xx-1,yy],[xx+1,yy],[xx,yy-1],[xx,yy+1]]){if(nx<0||nx>=rw||ny<0||ny>=rh)continue;const v=ny*rw+nx;if(!visited[v]&&g[(ny+y0)*w+nx+x0]<=150){visited[v]=1;queue[n++]=v}}
  }
  const ww=r-l+1,hh=b-t+1,ratio=ww/hh;if(ww<min||hh<min||ww>max||hh>max||ratio<.65||ratio>1.5||n/(ww*hh)<.73)continue;
  const px=x0+(l+r)/2,py=y0+(t+b)/2,d=(px-cx)**2+(py-cy)**2;
  if(!best||d<best.d)best={x:px,y:py,size:Math.sqrt(ww*hh),d};
 }
 return best;
}
function mean(im,x,y,r=2){let n=0,sum=0;for(let j=Math.round(y-r);j<=y+r;j++)for(let i=Math.round(x-r);i<=x+r;i++){if(i<0||j<0||i>=im.w||j>=im.h)continue;sum+=im.g[j*im.w+i];n++}return n?sum/n:255}
function warp(im,l,p){
 // Projective mapping from the four registration centers to source coordinates.
 const [a,b,c,d]=p,dx1=b.x-c.x,dx2=d.x-c.x,dx3=a.x-b.x+c.x-d.x,dy1=b.y-c.y,dy2=d.y-c.y,dy3=a.y-b.y+c.y-d.y,den=dx1*dy2-dx2*dy1;
 if(Math.abs(den)<1)throw Error("位置マークの形状が不正");
 const g=(dx3*dy2-dx2*dy3)/den,hh=(dx1*dy3-dx3*dy1)/den;
 const ax=b.x-a.x+g*b.x,bx=d.x-a.x+hh*d.x,ay=b.y-a.y+g*b.y,by=d.y-a.y+hh*d.y;
 const out=canvas(l.w*SCALE,l.h*SCALE),ctx=out.getContext("2d"),data=ctx.createImageData(out.width,out.height),pix=data.data;
 for(let y=0,j=0;y<out.height;y++){const v=(y/SCALE-18)/(l.h-36);for(let x=0;x<out.width;x++,j+=4){const u=(x/SCALE-18)/(l.w-36),z=1+g*u+hh*v;
 const sx=Math.round((ax*u+bx*v+a.x)/z),sy=Math.round((ay*u+by*v+a.y)/z);
 const value=sx>=0&&sx<im.w&&sy>=0&&sy<im.h?im.g[sy*im.w+sx]:255;pix[j]=pix[j+1]=pix[j+2]=value;pix[j+3]=255}}
 ctx.putImageData(data,0,0);return out;
}
export async function normalize(input,exam){
 const l=layout(exam),bits=await fingerprint(exam);
 for(let k=0;k<4;k++){
  const c=rotate(input,k);if(Math.abs((c.width/c.height)/(l.w/l.h)-1)>.2)continue;
  const im=gray(c),s=Math.min(im.w/l.w,im.h/l.h);
  const p=l.marks.map(([x,y])=>square(im,x/l.w*im.w,y/l.h*im.h,Math.min(im.w,im.h)*.085,5*s,20*s));
  if(p.some(x=>!x)||p[0].size<1.18*Math.max(...p.slice(1).map(x=>x.size)))continue;
  const out=warp(im,l,p),norm=gray(out);
  const black=mean(norm,l.cal[0][0]*SCALE,l.cal[0][1]*SCALE,2*SCALE),white=mean(norm,l.cal[1][0]*SCALE,l.cal[1][1]*SCALE,2*SCALE);
  if(white-black<90)continue;
  const actual=bits.map((_,i)=>+(mean(norm,(l.code[0]+i*5+2)*SCALE,(l.code[1]+2.5)*SCALE,2)<(black+white)/2));
  if(actual.some((b,i)=>b!==bits[i]))continue;
  const offsets=l.side.map(([x,y])=>{const m=square(norm,x*SCALE,y*SCALE,5*SCALE,2.6*SCALE,6*SCALE);return m?{x:m.x-x*SCALE,y:m.y-y*SCALE}:null});
  if(offsets.some(o=>!o||Math.abs(o.x)>2.5*SCALE||Math.abs(o.y)>2.5*SCALE))continue;
  return {canvas:out,im:norm,black,white,offsets};
 }
 throw Error("位置補正・濃淡基準・用紙IDの照合に失敗。Web版の用紙と試験設定を確認してください。");
}
function offsetAt(l,offsets,x,y){
 const ys=l.side.filter((_,i)=>i%2===0).map(p=>p[1]),v=(y-ys[0])/(ys[1]-ys[0]),a=Math.max(0,Math.min(4,Math.floor(v))),t=Math.max(0,Math.min(1,v-a)),u=Math.max(0,Math.min(1,(x-14)/(l.w-28)));
 const out={};for(const key of ["x","y"])out[key]=(1-u)*((1-t)*offsets[a*2][key]+t*offsets[(a+1)*2][key])+u*((1-t)*offsets[a*2+1][key]+t*offsets[(a+1)*2+1][key]);return out;
}
export function evidence(im,b,black,white,offset={x:0,y:0}){
 const [x,y,rx,ry]=b.map(v=>v*SCALE),cx=x+offset.x,cy=y+offset.y;let n=0,cov=0,strong=0,faint=0,sum=0,rim=0,rn=0;const qn=[0,0,0,0],qc=[0,0,0,0];
 const bg=[];for(let j=Math.floor(cy-1.4*ry);j<=cy+1.4*ry;j++)for(let i=Math.floor(cx-1.4*rx);i<=cx+1.4*rx;i++){if(i<0||j<0||i>=im.w||j>=im.h)continue;const r=((i-cx)/rx)**2+((j-cy)/ry)**2;if(r>=1.18**2&&r<=1.38**2)bg.push(im.g[j*im.w+i])}
 bg.sort((a,b)=>a-b);const local=Math.min(255,white+12,Math.max(white-35,bg[Math.floor(bg.length*.85)]??white));
 for(let j=Math.floor(cy-1.16*ry);j<=cy+1.16*ry;j++)for(let i=Math.floor(cx-1.16*rx);i<=cx+1.16*rx;i++){if(i<0||j<0||i>=im.w||j>=im.h)continue;const dx=(i-cx)/rx,dy=(j-cy)/ry,r=dx*dx+dy*dy,v=Math.max(0,Math.min(1,(local-im.g[j*im.w+i])/Math.max(80,local-black)));
 if(r<=.7**2){n++;sum+=v;cov+=v>=.30;strong+=v>=.52;faint+=v>=.13;const q=(dx>=0?1:0)+(dy>=0?2:0);qn[q]++;qc[q]+=v>=.30}
 else if(r>=.85**2&&r<=1.15**2){rn++;rim+=v>=.30}}
 if(!n||!rn)return {state:"review",coverage:0,mean:0};
 const coverage=cov/n,avg=sum/n,spread=qc.filter((v,i)=>v/Math.max(1,qn[i])>=.35).length;
 let state="review";if(rim/rn>=.08){if(coverage>=.65&&strong/n>=.40&&avg>=.42&&spread>=3)state="marked";else if(coverage<.04&&strong/n<.015&&avg<.035&&faint/n<.10)state="blank"}
 return {state,coverage,mean:avg};
}
export function recognize(normal,exam,roster={}){
 const l=layout(exam),flags=[],reviews=[],answers=[],id=[];
 const read=(bubbles,kind,index,max)=>{const ev=bubbles.map(b=>evidence(normal.im,b,normal.black,normal.white,offsetAt(l,normal.offsets,b[0],b[1]))),selected=ev.flatMap((e,j)=>e.state==="marked"?[j]:[]);
 if(ev.some(e=>e.state==="review")||selected.length>max||(kind==="id"&&selected.length!==1)){flags.push(kind==="id"?"番号欄 "+(index+1):"第"+(index+1)+"問");reviews.push({kind,index,ev})}return selected};
 l.ids.forEach((b,i)=>{const s=read(b,"id",i,1);id.push(s.length===1?s[0]:"?")});
 l.questions.forEach((a,i)=>answers.push(read(a.bubbles,"q",i,exam.questions[i].required).map(j=>j+1)));
 const sid=id.join("");if(!/^[1-9]\d{4}$/.test(sid)||sid.endsWith("00"))flags.push("番号不備");if(Object.keys(roster).length&&!Object.hasOwn(roster,sid))flags.push("名簿照合");
 return {id:sid,name:roster[sid]||"",answers,flags,reviews,approved:flags.length===0};
}
export function annotate(c,exam,result){
 const l=layout(exam),t=totals(exam,result.answers),ctx=c.getContext("2d");ctx.save();ctx.scale(SCALE,SCALE);l.boxes.forEach((b,i)=>text(ctx,i===l.boxes.length-1?t.total:t.sections[l.sections[i]],b[0]+4,b[1]+21,11,"#b91c1c"));
 l.questions.forEach((a,i)=>text(ctx,t.scores[i],a.score[0]-5,a.score[1]+2.5,6.5,"#b91c1c"));
 if(result.name)text(ctx,result.name.slice(0,24),l.name[0]+4,l.name[1]+l.name[3]-3,8,"#b91c1c");ctx.restore();return c;
}