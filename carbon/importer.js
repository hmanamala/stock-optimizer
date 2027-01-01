const IMIN=25.4,IMIN2=1550.0031;function imfin(mm){if(!(mm>0))return '0"';let t=Math.round(mm/IMIN*16),w=Math.floor(t/16),f=t%16,d=16;while(f&&f%2===0){f/=2;d/=2;}return (w?w:'')+(w&&f?'-':'')+(f?f+'/'+d:'')+(!w&&!f?'0':'')+'"';}
/* PER carbon cut planner — STEP mold importer.
   Opens a mold STEP in the browser (occt-import-js / Open CASCADE), lets you tap the on-part faces,
   unrolls them (as-rigid-as-possible flattening) and hands back the flat length × width. */
(()=>{
const CSS=`.im{position:fixed;inset:0;z-index:50;background:rgba(10,11,12,.6);display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:16px}
.im[hidden]{display:none!important}.im [hidden]{display:none!important}
.im-box{background:var(--bg);color:var(--ink);border-radius:12px;max-width:1320px;width:100%;padding:16px;box-shadow:0 10px 40px rgba(0,0,0,.4)}
.im .card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px}
.im .igrid{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px;align-items:start;margin-top:12px}
@media(max-width:820px){.im .igrid{grid-template-columns:minmax(0,1fr)}}
.im .view{position:relative;background:#1d1f23;border-radius:8px;aspect-ratio:16/10;overflow:hidden}
.im .view canvas{position:absolute;inset:0;width:100%;height:100%;cursor:pointer;touch-action:none}
.im .hint{position:absolute;left:10px;bottom:8px;color:#cfcbbf;font-size:13px;pointer-events:none}
.im .empty{position:absolute;inset:0;display:grid;place-items:center;color:#a3a5ab;text-align:center;padding:20px}
.im .zoom{position:absolute;right:10px;top:10px;display:flex;gap:6px}.im .zoom button{min-width:44px;justify-content:center;background:rgba(29,31,35,.85);color:#ecebe6;border-color:#4a4d53;padding:6px 10px}
.im table{border-collapse:collapse;width:100%;font-size:15px}.im th,.im td{text-align:left;padding:6px;border-bottom:1px solid var(--line)}.im th{font-size:13px;color:var(--mute)}
.im td.n,.im th.n{text-align:right}.im tr.on td{background:light-dark(#f6efdc,#2a261c)}.im tr.hov td{outline:1px solid #cfb991}
.im .big{display:flex;flex-wrap:wrap;gap:10px 28px;margin:6px 0 10px}.im .big b{display:block;font-family:"Barlow Semi Condensed";font-size:26px;line-height:1}.im .big span{font-size:13px;color:var(--mute)}
.im .good{color:var(--ok)}.im .bad{color:var(--warn)}.im .flat{background:#1d1f23;border-radius:8px;padding:10px;overflow-x:auto}.im .flat svg{display:block;width:100%;height:auto;min-width:480px}
.im .sw{display:inline-block;width:12px;height:12px;border-radius:2px;vertical-align:-1px;margin-right:5px}.im .scroll{overflow:auto;max-height:340px}
.im input[type=number],.im select{width:auto}.im label.btn{display:inline-flex;align-items:center;font-weight:600;border:1px solid var(--line);border-radius:8px;padding:8px 14px;min-height:44px;cursor:pointer;background:var(--panel)}`;
const HTML=`<div class="im-box" role="dialog" aria-modal="true" aria-labelledby="im-title">
 <div class="row" style="justify-content:space-between"><h2 id="im-title">Import mold from STEP</h2><button id="im-close">Close</button></div>
 <div class="row" style="margin-top:10px"><label class="btn" for="im-file">Open STEP file(s)</label><input id="im-file" type="file" accept=".stp,.step,.STP,.STEP" multiple hidden><label class="btn ghost" for="im-add" id="im-addl" hidden title="Add another STEP of the same mold, e.g. a glued-on piece. Files must share the same assembly coordinates.">+ Add glued part</label><input id="im-add" type="file" accept=".stp,.step,.STP,.STEP" multiple hidden><span id="im-status" class="note">Export the mold from NX as STEP, then open it here. Nothing is uploaded.</span></div>
 <div class="igrid">
  <div class="card"><div class="row" style="justify-content:space-between"><h3 id="im-vtitle">View</h3><div class="row"><label for="im-look" class="note">Look from</label><select id="im-look"><option value="" disabled>Rotated</option><option value="2,1">+Z (top)</option><option value="2,-1">−Z (bottom)</option><option value="0,1">+X</option><option value="0,-1">−X</option><option value="1,1">+Y</option><option value="1,-1">−Y</option></select></div></div>
   <p class="note" style="margin:4px 0 8px"><span class="sw" style="background:#cfb991"></span>on-part <span class="sw" style="background:#62666e;margin-left:10px"></span>off-part · drag to rotate · middle- or right-drag to pan · scroll to zoom · tap a face, double-tap for joined faces</p>
   <div class="view" id="im-view"><canvas id="im-cv"></canvas><div class="zoom"><button id="im-zin" aria-label="Zoom in">+</button><button id="im-zout" aria-label="Zoom out">−</button><button id="im-zfit">Fit</button></div><div class="empty" id="im-vempty">Open a STEP file to see the mold.</div><div class="hint" id="im-hint"></div></div></div>
  <div><div class="card"><h3>Faces</h3>
    <div class="row" style="margin:6px 0 8px"><button id="im-grow">Select connected</button><label for="im-smooth" class="note">bends up to</label><input id="im-smooth" type="number" value="30" min="1" max="179" step="1" style="width:72px"><span class="note">°</span><button id="im-clear">Clear</button></div>
    <div class="scroll"><table><thead><tr><th></th><th>Face</th><th>Shape</th><th class="n">Area in²</th></tr></thead><tbody id="im-faces"><tr><td colspan="4" class="note">—</td></tr></tbody></table></div></div>
   <div class="card" style="margin-top:12px"><h3>Check against the mass estimate</h3><div class="big"><div><b id="im-selA">—</b><span>selected area</span></div><div><b id="im-diff">—</b><span>vs reference</span></div></div>
    <div class="row"><label for="im-ref" class="note">Reference surface area in²</label><input id="im-ref" type="number" step="0.1" min="0" style="width:120px"></div></div></div>
 </div>
 <div class="card" style="margin-top:12px"><div class="row" style="justify-content:space-between"><h3>Flat size</h3><div class="row"><label for="im-margin" class="note">Trim margin preview (in)</label><input id="im-margin" type="number" value="2" min="0" step="0.0625" style="width:90px"><button class="pri" id="im-go" disabled>Flatten selected faces</button></div></div>
  <div id="im-res"><p class="note">Pick the on-part faces, then flatten. Sizes come from unrolling the real curved surface.</p></div></div>
</div>`;
let built=false,onUse=null,libP=null,resetFor=null;
const lib=()=>libP||(libP=new Promise((res,rej)=>{if(window.occtimportjs)return res();const sc=document.createElement('script');sc.src='lib/occt-import-js.js';sc.onload=res;sc.onerror=()=>{libP=null;rej(new Error('STEP reader could not load'));};document.head.appendChild(sc);}));
function build(){const st=document.createElement('style');st.textContent=CSS;document.head.appendChild(st);const d=document.createElement('div');d.id='im-root';d.className='im';d.hidden=true;d.innerHTML=HTML;document.body.appendChild(d);init();built=true;}
function init(){

const $=s=>document.getElementById('im-'+s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const S={mesh:null,faces:[],sel:new Set(),hov:-1,view:null,sign:1,occt:null,zoom:1,pan:[0,0]};
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],len=a=>Math.hypot(...a);
const status=t=>$('status').textContent=t;
/* offline: browsers won't fetch() a .wasm from a file:// page, so lib/occt-wasm.js carries it as base64 */
const wasmB64=()=>new Promise(res=>{if(window.OCCT_WASM_B64)return res(window.OCCT_WASM_B64);if(location.protocol!=='file:')return res(null);const sc=document.createElement('script');sc.src='lib/occt-wasm.js';sc.onload=()=>res(window.OCCT_WASM_B64||null);sc.onerror=()=>res(null);document.head.appendChild(sc);});
async function occt(){if(!S.occt){const b=await wasmB64();const opt={locateFile:f=>'lib/'+f};if(b){const bin=atob(b),u=new Uint8Array(bin.length);for(let k=0;k<bin.length;k++)u[k]=bin.charCodeAt(k);opt.wasmBinary=u;}S.occt=await occtimportjs(opt);}return S.occt;}
/* A mold can be several STEP files (e.g. two molds glued into one). They are read in the same assembly
   coordinates and merged; faces of later files are numbered after the earlier ones, so a selection survives adding a file. */
async function loadBuf(buf,name,ref,add){
  const prevSel=add?new Set(S.sel):null,prevView=add?{view:S.view,sign:S.sign,zoom:S.zoom,pan:S.pan}:null;
  S.srcs=add?(S.srcs||[]).concat([{buf,name}]):[{buf,name}];
  const names=S.srcs.map(f=>f.name);S.file=names.join(' + ');S.result=null;S.fname=String(names[0]).replace(/\.(stp|step)(\.txt)?$/i,'').replace(/^AE27_/,'');S.pname='';
  status('Reading '+names.join(', ')+'…');
  try{const o=await occt();const rs=S.srcs.map(f=>{const r=o.ReadStepFile(new Uint8Array(f.buf),{linearUnit:'millimeter',linearDeflectionType:'bounding_box_ratio',linearDeflection:0.001,angularDeflection:0.3});
      if(!r.success||!r.meshes.length)throw new Error(f.name+' has no solid or surface geometry');return r;});
    /* merge all meshes of all files */
    const P=[],I=[],faces=[];let off=0;
    rs.flatMap(r=>r.meshes).forEach(m=>{const p=m.attributes.position.array,ix=m.index.array;for(const v of p)P.push(v);const t0=I.length/3;for(const v of ix)I.push(v+off);off+=p.length/3;
      (m.brep_faces&&m.brep_faces.length?m.brep_faces:[{first:0,last:ix.length/3-1}]).forEach(f=>faces.push({first:f.first+t0,last:f.last+t0}));});
    S.mesh={P,I};S.faces=faces.map((f,i)=>faceInfo(f,i));S.edges=faceEdges();S.adj=faceAdjacency();S.sel.clear();S.zoom=1;S.pan=[0,0];S.flat=null;
    const curved=S.faces.filter(f=>!f.flat).sort((a,b)=>b.area-a.area);
    const pick=add?null:curved[0]||S.faces.slice().sort((a,b)=>b.area-a.area)[0];if(pick)S.sel.add(pick.i);
    if(add){prevSel.forEach(i=>i<S.faces.length&&S.sel.add(i));Object.assign(S,prevView);}
    else{/* view axis: the axis the suggested face looks along */
    const n=pick?pick.n:[0,0,1];const ax=[0,1,2].sort((a,b)=>Math.abs(n[b])-Math.abs(n[a]))[0];S.view=ax;S.sign=Math.sign(n[ax])||1;}
    $('addl').hidden=false;
    $('ref').value=ref??'';$('vempty').hidden=true;$('go').disabled=false;$('res').innerHTML='<p class="note">Pick the on-part faces, then flatten.</p>';
    const counts=rs.map(r=>r.meshes.reduce((t,m)=>t+((m.brep_faces||[]).length||1),0));
    status(S.srcs.length>1?`${S.srcs.length} files merged: ${S.srcs.map((f,i)=>`${f.name} (faces ${counts.slice(0,i).reduce((a,b)=>a+b,0)+1}–${counts.slice(0,i+1).reduce((a,b)=>a+b,0)})`).join(' + ')}. Your selection is kept; pick the on-part faces on the new part too.`
      :`${name}: ${S.faces.length} faces. Suggested on-part face: #${pick?pick.i+1:'?'} (largest curved face). Mold made of several files? Use “+ Add glued part”.`);
    glBuild();draw();list();check();
  }catch(e){status('Couldn’t read that file: '+(e.message||e));}
}
function faceAdjacency(){
  /* two faces touch when a boundary segment of one lies on a boundary segment of the other (within 0.05 mm),
     even if their meshes split the shared edge at different points. The bend is the angle between the triangles there. */
  const{P,I}=S.mesh,tol=1.5,cell=5,pt=j=>[P[3*j],P[3*j+1],P[3*j+2]];
  const tn=t=>{const n=cross(sub(pt(I[3*t+1]),pt(I[3*t])),sub(pt(I[3*t+2]),pt(I[3*t])));const l=len(n)||1;return[n[0]/l,n[1]/l,n[2]/l];};
  const key=j=>`${P[3*j].toFixed(3)},${P[3*j+1].toFixed(3)},${P[3*j+2].toFixed(3)}`;
  const segs=S.faces.map(f=>{const c=new Map();for(let t=f.first;t<=f.last;t++)for(let k=0;k<3;k++){const a=I[3*t+k],b=I[3*t+(k+1)%3],ka=key(a),kb=key(b);if(ka===kb)continue;const kk=ka<kb?ka+'|'+kb:kb+'|'+ka;const e=c.get(kk);if(e)e.n++;else c.set(kk,{n:1,a:pt(a),b:pt(b),t});}return[...c.values()].filter(e=>e.n===1);});
  const grid=new Map();segs.forEach((L,fi)=>L.forEach((e,si)=>{const lo=[0,1,2].map(k=>Math.floor((Math.min(e.a[k],e.b[k])-tol)/cell)),hi=[0,1,2].map(k=>Math.floor((Math.max(e.a[k],e.b[k])+tol)/cell));
    for(let x=lo[0];x<=hi[0];x++)for(let y=lo[1];y<=hi[1];y++)for(let z=lo[2];z<=hi[2];z++){const k=x+','+y+','+z;(grid.get(k)||grid.set(k,[]).get(k)).push([fi,si]);}}));
  const dseg=(p,a,b)=>{const ab=sub(b,a),ap=sub(p,a),L=dot(ab,ab)||1e-12;const t=Math.max(0,Math.min(1,dot(ab,ap)/L));return len([ap[0]-t*ab[0],ap[1]-t*ab[1],ap[2]-t*ab[2]]);};
  const pair=new Map();
  segs.forEach((L,fi)=>L.forEach(e=>{const mp=[(e.a[0]+e.b[0])/2,(e.a[1]+e.b[1])/2,(e.a[2]+e.b[2])/2],k=mp.map(v=>Math.floor(v/cell)).join();
    for(const[g,si]of grid.get(k)||[]){if(g===fi)continue;const o=segs[g][si];if(dseg(mp,o.a,o.b)>tol)continue;
      const ang=Math.acos(Math.max(-1,Math.min(1,dot(tn(e.t),tn(o.t)))))*180/Math.PI,kk=fi<g?fi+','+g:g+','+fi;const r=pair.get(kk)||{s:0,n:0};r.s+=ang;r.n++;pair.set(kk,r);}}));
  const adj=S.faces.map(()=>[]);for(const[kk,r]of pair){const[a,b]=kk.split(',').map(Number),ang=r.s/r.n;adj[a].push([b,ang]);adj[b].push([a,ang]);}return adj;}
function grow(seeds){const lim=+$('smooth').value||30,q=[...seeds];const seen=new Set(seeds);while(q.length){const f=q.shift();for(const[g,ang]of S.adj[f]||[])if(!seen.has(g)&&ang<=lim){seen.add(g);q.push(g);}}let added=0;seen.forEach(f=>{if(!S.sel.has(f)){S.sel.add(f);added++;}});recolor();draw();list();check();return added;}
function faceEdges(){const{P,I}=S.mesh;const out=[];const key=j=>`${P[3*j].toFixed(3)},${P[3*j+1].toFixed(3)},${P[3*j+2].toFixed(3)}`;
  S.faces.forEach(f=>{const c=new Map();for(let t=f.first;t<=f.last;t++)for(let k=0;k<3;k++){const a=I[3*t+k],b=I[3*t+(k+1)%3],ka=key(a),kb=key(b),kk=ka<kb?ka+'|'+kb:kb+'|'+ka;const e=c.get(kk);if(e)e.n++;else c.set(kk,{n:1,a,b});}for(const e of c.values())if(e.n===1)out.push([e.a,e.b,f.i]);});return out;}
function faceInfo(f,i){const{P,I}=S.mesh;let A=0,n=[0,0,0];for(let t=f.first;t<=f.last;t++){const p=k=>[P[3*I[3*t+k]],P[3*I[3*t+k]+1],P[3*I[3*t+k]+2]];const a=p(0),b=p(1),c=p(2);const cr=cross(sub(b,a),sub(c,a));A+=len(cr)/2;n=[n[0]+cr[0],n[1]+cr[1],n[2]+cr[2]];}
  const nl=len(n)||1;return{i,first:f.first,last:f.last,area:A,n:n.map(x=>x/nl),flat:nl/2/(A||1)>0.9995};}
/* ---------- top view ---------- */
const cv=$('cv');let gl=null,G=null;
function axes(){const a=S.view;let u=(a+1)%3,v=(a+2)%3;if(S.mesh){const P=S.mesh.P;let lo=[1e9,1e9],hi=[-1e9,-1e9];for(let i=0;i<P.length;i+=3){lo=[Math.min(lo[0],P[i+u]),Math.min(lo[1],P[i+v])];hi=[Math.max(hi[0],P[i+u]),Math.max(hi[1],P[i+v])];}if(hi[1]-lo[1]>hi[0]-lo[0])[u,v]=[v,u];}return{a,u,v};}
/* ---------- WebGL view: depth-tested, exact picking ---------- */
function glSetup(){
  gl=cv.getContext('webgl',{antialias:true,alpha:false})||cv.getContext('experimental-webgl');
  if(!gl){$('vempty').hidden=false;$('vempty').textContent='This browser can’t show 3D (WebGL is off). Use the face list on the right instead.';return false;}
  const sh=(t,src)=>{const o=gl.createShader(t);gl.shaderSource(o,src);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(o));return o;};
  const pr=gl.createProgram();gl.attachShader(pr,sh(gl.VERTEX_SHADER,'attribute vec3 p;attribute vec3 c;attribute vec3 n;uniform mat4 m;uniform vec3 vd;uniform float sh;varying vec3 vc;void main(){gl_Position=m*vec4(p,1.0);vc=sh>0.5?min(c*(0.5+0.55*abs(dot(n,vd))),vec3(1.0)):c;}'));
  gl.attachShader(pr,sh(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 vc;void main(){gl_FragColor=vec4(vc,1.0);}'));gl.linkProgram(pr);
  G={pr,aP:gl.getAttribLocation(pr,'p'),aC:gl.getAttribLocation(pr,'c'),aN:gl.getAttribLocation(pr,'n'),uM:gl.getUniformLocation(pr,'m'),uV:gl.getUniformLocation(pr,'vd'),uS:gl.getUniformLocation(pr,'sh'),fb:null,fw:0,fh:0,pickDirty:true};return true;
}
function glBuild(){
  if(!gl&&!glSetup())return;const{P,I}=S.mesh;const nT=I.length/3;
  const pos=new Float32Array(nT*9),nrm=new Float32Array(nT*9),pick=new Float32Array(nT*9),triFace=new Int32Array(nT),triN=new Float32Array(nT*3);
  S.faces.forEach(f=>{for(let t=f.first;t<=f.last;t++)triFace[t]=f.i;});
  for(let t=0;t<nT;t++){const q=[0,1,2].map(k=>{const j=I[3*t+k];return[P[3*j],P[3*j+1],P[3*j+2]];});for(let k=0;k<3;k++)pos.set(q[k],9*t+3*k);
    const n=cross(sub(q[1],q[0]),sub(q[2],q[0])),l=len(n)||1;triN.set([n[0]/l,n[1]/l,n[2]/l],3*t);for(let k=0;k<3;k++)nrm.set([n[0]/l,n[1]/l,n[2]/l],9*t+3*k);
    const id=triFace[t]+1,c=[(id&255)/255,((id>>8)&255)/255,((id>>16)&255)/255];for(let k=0;k<3;k++)pick.set(c,9*t+3*k);}
  const ep=new Float32Array(S.edges.length*6);S.edges.forEach(([ea,eb],i)=>{ep.set([P[3*ea],P[3*ea+1],P[3*ea+2],P[3*eb],P[3*eb+1],P[3*eb+2]],6*i);});
  const mk=d=>{const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,d,gl.STATIC_DRAW);return b;};
  Object.assign(G,{nT,triFace,triN,bPos:mk(pos),bN:mk(nrm),bPick:mk(pick),bCol:mk(new Float32Array(nT*9)),bEP:mk(ep),bEC:mk(new Float32Array(S.edges.length*6)),nE:S.edges.length,pickDirty:true});
  let lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9];for(let i=0;i<P.length;i+=3)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],P[i+k]);hi[k]=Math.max(hi[k],P[i+k]);}G.lo=lo;G.hi=hi;
  setPreset(S.view,S.sign);recolor();
}
function recolor(){if(!G||!G.nT)return;const col=new Float32Array(G.nT*9);
  for(let t=0;t<G.nT;t++){const fi=G.triFace[t],on=S.sel.has(fi),hv=S.hov===fi;const base=on?[207,185,145]:[98,102,110];const k=hv?1.15:1;
    const c=base.map(v=>Math.min(1,v*k/255));for(let j=0;j<3;j++)col.set(c,9*t+3*j);}
  gl.bindBuffer(gl.ARRAY_BUFFER,G.bCol);gl.bufferData(gl.ARRAY_BUFFER,col,gl.DYNAMIC_DRAW);
  const ec=new Float32Array(G.nE*6);S.edges.forEach(([,,fi],i)=>{const c=S.sel.has(fi)?[1,0.96,0.84]:[0.12,0.13,0.14];ec.set(c,6*i);ec.set(c,6*i+3);});
  gl.bindBuffer(gl.ARRAY_BUFFER,G.bEC);gl.bufferData(gl.ARRAY_BUFFER,ec,gl.DYNAMIC_DRAW);}
/* view = orthographic camera with basis R = [right, up, toward viewer] */
function setPreset(a,sg){const L=axes();let r=[0,0,0],u=[0,0,0];r[L.u]=1;u[L.v]=1;let t=cross(r,u);if(dot(t,[a===0?sg:0,a===1?sg:0,a===2?sg:0])<0)r=r.map(x=>-x);t=cross(r,u);S.R=[r,u,t];S.preset=a+','+sg;S.zoom=1;S.pan=[0,0];S.fitSc=null;}
function extents(R){const lo=G.lo,hi=G.hi,c=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2];let ex=[0,0,0];for(let i=0;i<8;i++){const p=[i&1?hi[0]:lo[0],i&2?hi[1]:lo[1],i&4?hi[2]:lo[2]];for(let k=0;k<3;k++)ex[k]=Math.max(ex[k],Math.abs(dot(R[k],sub(p,c))));}return{c,ex};}
function matrix(W,H){
  const R=S.R,dpr=devicePixelRatio||1,pad=24*dpr,{c,ex}=extents(R);
  if(!S.fitSc)S.fitSc=Math.min((W-2*pad)/(2*ex[0]||1),(H-2*pad)/(2*ex[1]||1));S.fitWH=[W,H];
  const sc=S.fitSc*S.zoom,rng=Math.hypot(G.hi[0]-G.lo[0],G.hi[1]-G.lo[1],G.hi[2]-G.lo[2])||1;
  const k=[sc*2/W,sc*2/H,-1.8/rng],off=[2*S.pan[0]*dpr/W,-2*S.pan[1]*dpr/H,0];const M=new Float32Array(16);
  for(let row=0;row<3;row++){for(let col=0;col<3;col++)M[col*4+row]=k[row]*R[row][col];M[12+row]=-k[row]*dot(R[row],c)+off[row];}M[15]=1;return M;}
function rotateView(dx,dy){const R=S.R.map(v=>v.slice());const rotv=(v,ax,an)=>{const c=Math.cos(an),s=Math.sin(an),d=dot(ax,v),x=cross(ax,v);return[v[0]*c+x[0]*s+ax[0]*d*(1-c),v[1]*c+x[1]*s+ax[1]*d*(1-c),v[2]*c+x[2]*s+ax[2]*d*(1-c)];};
  const ay=dx*0.006,ax=dy*0.006;let[r,u,t]=R;r=rotv(r,u,-ay);t=rotv(t,u,-ay);u=rotv(u,r,-ax);t=rotv(t,r,-ax);
  const nz=v=>{const l=len(v)||1;return v.map(x=>x/l);};t=nz(t);r=nz(cross(u,t));u=nz(cross(t,r));S.R=[r,u,t];S.preset=null;draw();}
function scene(M,pickMode){
  gl.useProgram(G.pr);gl.uniformMatrix4fv(G.uM,false,M);gl.uniform3fv(G.uV,new Float32Array(S.R[2]));gl.uniform1f(G.uS,pickMode?0:1);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
  gl.enableVertexAttribArray(G.aP);gl.enableVertexAttribArray(G.aC);
  gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1);
  gl.bindBuffer(gl.ARRAY_BUFFER,G.bPos);gl.vertexAttribPointer(G.aP,3,gl.FLOAT,false,0,0);
  gl.bindBuffer(gl.ARRAY_BUFFER,pickMode?G.bPick:G.bCol);gl.vertexAttribPointer(G.aC,3,gl.FLOAT,false,0,0);
  if(G.aN>=0){gl.enableVertexAttribArray(G.aN);gl.bindBuffer(gl.ARRAY_BUFFER,G.bN);gl.vertexAttribPointer(G.aN,3,gl.FLOAT,false,0,0);}
  gl.drawArrays(gl.TRIANGLES,0,G.nT*3);if(G.aN>=0)gl.disableVertexAttribArray(G.aN);gl.uniform1f(G.uS,0);gl.disable(gl.POLYGON_OFFSET_FILL);
  if(!pickMode&&G.nE){gl.bindBuffer(gl.ARRAY_BUFFER,G.bEP);gl.vertexAttribPointer(G.aP,3,gl.FLOAT,false,0,0);gl.bindBuffer(gl.ARRAY_BUFFER,G.bEC);gl.vertexAttribPointer(G.aC,3,gl.FLOAT,false,0,0);gl.drawArrays(gl.LINES,0,G.nE*2);}
}
function draw(){
  if(!S.mesh||!gl||!G||!G.nT)return;const r=cv.getBoundingClientRect(),dpr=devicePixelRatio||1,W=Math.max(1,Math.round(r.width*dpr)),H=Math.max(1,Math.round(r.height*dpr));
  if(cv.width!==W||cv.height!==H){cv.width=W;cv.height=H;}
  gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,W,H);gl.clearColor(0.114,0.122,0.137,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  scene(matrix(W,H),false);G.pickDirty=true;
  const z=S.zoom,names=['X','Y','Z'];if(S.preset){const[a,sg]=S.preset.split(',').map(Number);$('vtitle').textContent=`View from ${sg>0?'+':'−'}${names[a]}`+(z>1.01?` · ${z.toFixed(1)}×`:'');$('look').value=S.preset;}else{$('vtitle').textContent='Rotated view'+(z>1.01?` · ${z.toFixed(1)}×`:'');$('look').value='';}
}
function renderPick(){const W=cv.width,H=cv.height;
  if(!G.fb||G.fw!==W||G.fh!==H){if(G.fb){gl.deleteFramebuffer(G.fb);gl.deleteTexture(G.ft);gl.deleteRenderbuffer(G.fd);}
    G.ft=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,G.ft);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,W,H,0,gl.RGBA,gl.UNSIGNED_BYTE,null);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    G.fd=gl.createRenderbuffer();gl.bindRenderbuffer(gl.RENDERBUFFER,G.fd);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,W,H);
    G.fb=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,G.fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,G.ft,0);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,G.fd);G.fw=W;G.fh=H;}
  gl.bindFramebuffer(gl.FRAMEBUFFER,G.fb);gl.viewport(0,0,W,H);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);scene(matrix(W,H),true);gl.bindFramebuffer(gl.FRAMEBUFFER,null);G.pickDirty=false;}
function pickAt(e){if(!gl||!G||!G.nT)return -1;if(G.pickDirty)renderPick();const r=cv.getBoundingClientRect(),k=cv.width/r.width,x=Math.round((e.clientX-r.left)*k),y=Math.round((e.clientY-r.top)*k);
  if(x<0||y<0||x>=cv.width||y>=cv.height)return -1;const px=new Uint8Array(4);gl.bindFramebuffer(gl.FRAMEBUFFER,G.fb);gl.readPixels(x,cv.height-1-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  const id=px[0]+(px[1]<<8)+(px[2]<<16);return id>0&&id<=S.faces.length?id-1:-1;}
const ptrs=new Map();let drag=null,pinch=null,moved=false;
function hoverAt(e){const f=pickAt(e);if(f!==S.hov){S.hov=f;recolor();draw();list();}$('hint').textContent=f>=0?`Face #${f+1} · ${(S.faces[f].area/1e6*IMIN2).toFixed(1)} in² · ${S.faces[f].flat?'flat':'curved'} — ${S.sel.has(f)?'on-part (tap to unmark)':'off-part (tap to mark on-part)'}`:'';}
function zoomAt(cx,cy,k){const r=cv.getBoundingClientRect();const mx=cx-r.left-r.width/2,my=cy-r.top-r.height/2;const z0=S.zoom,z1=Math.min(60,Math.max(0.5,z0*k));S.pan=[mx-(mx-S.pan[0])*z1/z0,my-(my-S.pan[1])*z1/z0];S.zoom=z1;draw();}
function toggle(f){S.sel.has(f)?S.sel.delete(f):S.sel.add(f);recolor();draw();list();check();if(S.hov===f)$('hint').textContent=`Face #${f+1} · ${(S.faces[f].area/1e6*IMIN2).toFixed(1)} in² · ${S.faces[f].flat?'flat':'curved'} — ${S.sel.has(f)?'on-part (tap to unmark)':'off-part (tap to mark on-part)'}`;}
let lastTap={t:0,f:-1};
$('grow').onclick=()=>{if(!S.sel.size){status('Tap one on-part face first, then press Select connected.');return;}const n=grow([...S.sel]);status(n?`Added ${n} smoothly connected face${n>1?'s':''}.`:'No more smoothly connected faces at this angle. Raise “smooth up to” to include sharper bends.');};
$('clear').onclick=()=>{S.sel.clear();recolor();draw();list();check();};
function endDrag(){ptrs.clear();drag=null;pinch=null;}
cv.addEventListener('mousedown',e=>{if(e.button===1)e.preventDefault();});
cv.addEventListener('contextmenu',e=>e.preventDefault());
cv.addEventListener('pointerdown',e=>{if(e.button>2)return;try{cv.setPointerCapture(e.pointerId);}catch(_){}ptrs.set(e.pointerId,[e.clientX,e.clientY]);moved=false;
  const mode=(e.button===1||e.button===2||e.shiftKey)?'pan':'rot';
  if(ptrs.size===1)drag={x:e.clientX,y:e.clientY,lx:e.clientX,ly:e.clientY,pan:S.pan.slice(),mode,btn:e.button};
  if(ptrs.size===2){const[p,q]=[...ptrs.values()];pinch={d:Math.hypot(p[0]-q[0],p[1]-q[1]),z:S.zoom,m:[(p[0]+q[0])/2,(p[1]+q[1])/2],pan:S.pan.slice()};drag=null;}
  if(e.button!==0)e.preventDefault();});
cv.addEventListener('pointermove',e=>{
  /* mouse with no button held: any drag is over, even if the release was never reported */
  if(e.pointerType==='mouse'&&e.buttons===0&&(drag||ptrs.size))endDrag();
  if(ptrs.has(e.pointerId))ptrs.set(e.pointerId,[e.clientX,e.clientY]);
  if(pinch&&ptrs.size===2){const[p,q]=[...ptrs.values()];const d=Math.hypot(p[0]-q[0],p[1]-q[1]),m=[(p[0]+q[0])/2,(p[1]+q[1])/2];S.pan=[pinch.pan[0]+m[0]-pinch.m[0],pinch.pan[1]+m[1]-pinch.m[1]];zoomAt(m[0],m[1],(pinch.z*d/pinch.d)/S.zoom);moved=true;return;}
  if(drag&&ptrs.has(e.pointerId)){const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.hypot(dx,dy)>6)moved=true;
    if(moved){if(drag.mode==='pan'){S.pan=[drag.pan[0]+dx,drag.pan[1]+dy];draw();}else{rotateView(e.clientX-drag.lx,e.clientY-drag.ly);}drag.lx=e.clientX;drag.ly=e.clientY;return;}}
  if(e.pointerType==='mouse')hoverAt(e);});
function release(e){if(!ptrs.has(e.pointerId))return;ptrs.delete(e.pointerId);if(ptrs.size<2)pinch=null;
  if(drag&&!moved&&ptrs.size===0&&drag.btn===0){const f=pickAt(e);if(f>=0){const now=performance.now();if(f===lastTap.f&&now-lastTap.t<400){if(!S.sel.has(f))S.sel.add(f);const n=grow([f]);status(`Face #${f+1} and ${n} connected face${n===1?'':'s'} selected.`);lastTap={t:0,f:-1};}else{toggle(f);lastTap={t:now,f};}}}
  if(ptrs.size===0)drag=null;}
cv.addEventListener('pointerup',release);
window.addEventListener('pointerup',release);
cv.addEventListener('pointercancel',endDrag);
cv.addEventListener('lostpointercapture',e=>{if(ptrs.has(e.pointerId)&&e.pointerType!=='touch')release(e);});
window.addEventListener('blur',endDrag);
cv.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse'&&!drag){S.hov=-1;$('hint').textContent='';recolor();draw();list();}});
cv.addEventListener('wheel',e=>{e.preventDefault();zoomAt(e.clientX,e.clientY,Math.exp(-e.deltaY*0.0015));},{passive:false});
const fit=()=>{S.zoom=1;S.pan=[0,0];S.fitSc=null;draw();};
$('zin').onclick=()=>{const r=cv.getBoundingClientRect();zoomAt(r.left+r.width/2,r.top+r.height/2,1.5);};
$('zout').onclick=()=>{const r=cv.getBoundingClientRect();zoomAt(r.left+r.width/2,r.top+r.height/2,1/1.5);};
$('zfit').onclick=fit;
$('look').onchange=e=>{if(!e.target.value)return;const[a,sg]=e.target.value.split(',').map(Number);S.view=a;S.sign=sg;setPreset(a,sg);draw();};
document.addEventListener('keydown',e=>{if(!S.mesh||/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return;if(e.key==='+'||e.key==='=')$('zin').click();else if(e.key==='-')$('zout').click();else if(e.key==='0')fit();});
new ResizeObserver(()=>{S.fitSc=null;draw();}).observe($('view'));
/* ---------- list + check ---------- */
function list(){const rows=S.faces.slice().sort((a,b)=>b.area-a.area).map(f=>`<tr class="${S.sel.has(f.i)?'on':''} ${S.hov===f.i?'hov':''}" data-f="${f.i}"><td><input type="checkbox" data-t="${f.i}" ${S.sel.has(f.i)?'checked':''} aria-label="Face ${f.i+1} on-part"></td><td>#${f.i+1}</td><td>${f.flat?'flat':'curved'}</td><td class="n">${(f.area/1e6*IMIN2).toFixed(1)}</td></tr>`).join('');$('faces').innerHTML=rows||'<tr><td colspan="4" class="note">—</td></tr>';}
$('faces').addEventListener('change',e=>{const t=e.target.dataset.t;if(t!=null)toggle(+t);});
$('faces').addEventListener('mouseover',e=>{const tr=e.target.closest('tr');const f=tr?+tr.dataset.f:-1;if(f!==S.hov&&!isNaN(f)){S.hov=f;recolor();draw();}});
function selArea(){let A=0;S.sel.forEach(i=>A+=S.faces[i].area);return A/1e6;}
function check(){const A=selArea(),ref=(+$('ref').value)/IMIN2;$('selA').textContent=S.sel.size?(A*IMIN2).toFixed(1)+' in²':'—';
  if(ref>0&&S.sel.size){const d=(A-ref)/ref*100;$('diff').textContent=(Math.abs(d)<0.05?'':d>0?'+':'')+(Math.abs(d)<0.05?0:d).toFixed(1)+'%';$('diff').className=Math.abs(d)<=2?'good':'bad';}else{$('diff').textContent='—';$('diff').className='';}}
$('ref').addEventListener('input',check);
/* ---------- flatten (unfold + as-rigid-as-possible) ---------- */
function extract(fids){fids=[...fids].sort((a,b)=>a-b);
  /* weld points closer than 0.01 mm, then split triangles where one face's edge has a point the neighbour's edge lacks,
     so faces that touch become one connected sheet */
  const{P,I}=S.mesh;const map=new Map(),V=[];let T=[],TF=[];const key=(x,y,z)=>`${Math.round(x*100)},${Math.round(y*100)},${Math.round(z*100)}`;
  for(const fi of fids){const f=S.faces[fi];for(let t=f.first;t<=f.last;t++){const tri=[];for(let k=0;k<3;k++){const j=I[3*t+k];const x=P[3*j],y=P[3*j+1],z=P[3*j+2];const kk=key(x,y,z);let id=map.get(kk);if(id===undefined){id=V.length;V.push([x,y,z]);map.set(kk,id);}tri.push(id);}if(new Set(tri).size===3){T.push(tri);TF.push(fi);}}}
  /* faces from different files (a glued-on piece) are meshed separately, so along the glue line their points
     can be a little apart and spaced differently: first snap rim points closer than 0.25 mm together, then split
     rim edges at every rim point lying on them (all at once), until the sheet is closed along the seam */
  const tol=0.25,ttol=1.5,cell=5;
  const vFaces=()=>{const m=new Map();T.forEach((t,ti)=>t.forEach(v=>{(m.get(v)||m.set(v,new Set()).get(v)).add(TF[ti]);}));return m;};
  const rimEdges=()=>{const cnt=new Map();T.forEach((t,ti)=>{for(let k=0;k<3;k++){const a=t[k],b=t[(k+1)%3],kk=a<b?a+','+b:b+','+a;const e=cnt.get(kk);if(e)e.n++;else cnt.set(kk,{n:1,ti,a,b});}});return[...cnt.values()].filter(e=>e.n===1);};
  {const bnd=rimEdges(),bv=[...new Set(bnd.flatMap(e=>[e.a,e.b]))],g=new Map(),rep=new Map();
   bv.forEach(v=>{const c=V[v].map(x=>Math.floor(x/cell));let hit=null;
     for(let x=c[0]-1;x<=c[0]+1&&!hit;x++)for(let y=c[1]-1;y<=c[1]+1&&!hit;y++)for(let z=c[2]-1;z<=c[2]+1&&!hit;z++)for(const w of g.get(x+','+y+','+z)||[])if(len(sub(V[w],V[v]))<tol){hit=w;break;}
     if(hit!==null)rep.set(v,hit);else{const k=c.join();(g.get(k)||g.set(k,[]).get(k)).push(v);}});
   if(rep.size){const NT=[],NF=[];T.forEach((t,ti)=>{const u=t.map(v=>rep.has(v)?rep.get(v):v);if(new Set(u).size===3){NT.push(u);NF.push(TF[ti]);}});T=NT;TF=NF;}}
  for(let pass=0;pass<12;pass++){
    const bnd=rimEdges();if(!bnd.length)break;const vf=vFaces();
    const bv=new Set();bnd.forEach(e=>{bv.add(e.a);bv.add(e.b);});const g=new Map();bv.forEach(v=>{const k=V[v].map(c=>Math.floor(c/cell)).join();(g.get(k)||g.set(k,[]).get(k)).push(v);});
    const splits=new Map();
    for(const e of bnd){if(splits.has(e.ti))continue;const A=V[e.a],B=V[e.b],ab=sub(B,A),L2=dot(ab,ab);if(L2<1e-10)continue;const lo=[0,1,2].map(k=>Math.floor((Math.min(A[k],B[k])-ttol)/cell)),hi=[0,1,2].map(k=>Math.floor((Math.max(A[k],B[k])+ttol)/cell));const on=[],ef=TF[e.ti];
      for(let x=lo[0];x<=hi[0];x++)for(let y=lo[1];y<=hi[1];y++)for(let z=lo[2];z<=hi[2];z++)for(const v of g.get(x+','+y+','+z)||[]){if(v===e.a||v===e.b||(vf.get(v)&&vf.get(v).has(ef)))continue;const ap=sub(V[v],A),t=dot(ap,ab)/L2;if(t<=1e-4||t>=1-1e-4)continue;const d=len([ap[0]-t*ab[0],ap[1]-t*ab[1],ap[2]-t*ab[2]]);if(d<ttol)on.push({v,t});}
      if(on.length){on.sort((p,q)=>p.t-q.t);splits.set(e.ti,{a:e.a,b:e.b,vs:on.map(o=>o.v)});}}
    if(!splits.size)break;
    const NT=[],NF=[];T.forEach((t,ti)=>{const sp=splits.get(ti);if(!sp){NT.push(t);NF.push(TF[ti]);return;}const k=t.findIndex((x,i)=>x===sp.a&&t[(i+1)%3]===sp.b);
      const c=t.find(x=>x!==sp.a&&x!==sp.b),chain=k>=0?[sp.a,...sp.vs,sp.b]:[sp.b,...[...sp.vs].reverse(),sp.a];
      for(let m=0;m+1<chain.length;m++){NT.push([chain[m],chain[m+1],c]);NF.push(TF[ti]);}});T=NT;TF=NF;}
  return{V,T};}
function components(T,n){const par=Array.from({length:n},(_,i)=>i);const fd=x=>par[x]===x?x:(par[x]=fd(par[x]));T.forEach(t=>{par[fd(t[1])]=fd(t[0]);par[fd(t[2])]=fd(t[0]);});const g=new Map();T.forEach((t,i)=>{const r=fd(t[0]);(g.get(r)||g.set(r,[]).get(r)).push(i);});return[...g.values()].sort((a,b)=>b.length-a.length);}
function localTri(V,t){const[a,b,c]=t.map(i=>V[i]);const e1=sub(b,a),e2=sub(c,a);const l1=len(e1);return[[0,0],[l1,0],[dot(e2,e1)/l1,len(cross(e1,e2))/l1]];}
/* Flatten = unfold + ARAP (as-rigid-as-possible), run until it stops improving.
   - The unfold starts from the triangle nearest the middle of the surface and that point stays pinned, so the result
     doesn't depend on the order faces were clicked, and symmetric parts come out symmetric.
   - If that unfold folds over itself (trays, box corners), a Tutte layout with the rim on a circle, which can't fold,
     is used to start instead; the better of the two wins. */
function flatten(V,T){
  const a=flattenFrom(V,T,false),A=flatScore(V,T,a);
  if(A.flip===0&&A.str<0.25)return a;
  const b=flattenFrom(V,T,true),B=flatScore(V,T,b);
  return(B.flip<A.flip||(B.flip===A.flip&&B.E<A.E*0.999))?b:a;}
function flatScore(V,T,U){let flip=0,E=0,sg=0,str=0;const ar=t=>{const[p,q,r]=t.map(i=>U[i]);return(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);};
  T.forEach(t=>sg+=ar(t));T.forEach(t=>{if(ar(t)*sg<=0)flip++;for(let k=0;k<3;k++){const i=t[k],j=t[(k+1)%3],l3=len(sub(V[i],V[j])),l2=Math.hypot(U[i][0]-U[j][0],U[i][1]-U[j][1]);E+=(l2-l3)*(l2-l3);if(l3>0.5)str=Math.max(str,Math.abs(l2/l3-1));}});return{flip,E,str};}
function flattenFrom(V,T,tutte){
  const n=V.length,loc=T.map(t=>localTri(V,t));
  const cot=(p,q,r)=>{const u=[q[0]-p[0],q[1]-p[1]],v=[r[0]-p[0],r[1]-p[1]];return(u[0]*v[0]+u[1]*v[1])/Math.max(Math.abs(u[0]*v[1]-u[1]*v[0]),1e-12);};
  const W=new Map();T.forEach((t,ti)=>{const L=loc[ti];for(let k=0;k<3;k++){const i=t[(k+1)%3],j=t[(k+2)%3],key=i<j?i+','+j:j+','+i;W.set(key,(W.get(key)||0)+0.5*Math.max(cot(L[k],L[(k+1)%3],L[(k+2)%3]),1e-6));}});
  const adj=Array.from({length:n},()=>[]);for(const[k,w]of W){const[i,j]=k.split(',').map(Number);adj[i].push([j,w]);adj[j].push([i,w]);}
  /* start triangle: the one nearest the middle of the surface */
  const m3=[0,0,0];V.forEach(p=>{m3[0]+=p[0]/n;m3[1]+=p[1]/n;m3[2]+=p[2]/n;});
  let t0=0,bd=1e18;T.forEach((t,ti)=>{const c=[0,1,2].map(k=>(V[t[0]][k]+V[t[1]][k]+V[t[2]][k])/3),d=len(sub(c,m3));if(d<bd){bd=d;t0=ti;}});
  const pin=T[t0][0];
  const U=new Array(n).fill(null),eT=new Map();T.forEach((t,ti)=>{for(let k=0;k<3;k++){const a=t[k],b=t[(k+1)%3],key=a<b?a+','+b:b+','+a;(eT.get(key)||eT.set(key,[]).get(key)).push(ti);}});
  const done=new Array(T.length).fill(false),q=[t0];done[t0]=true;T[t0].forEach((v,k)=>U[v]=loc[t0][k].slice());
  for(let qi=0;qi<q.length;qi++){const ti=q[qi],t=T[ti];for(let k=0;k<3;k++){const a=t[k],b=t[(k+1)%3],key=a<b?a+','+b:b+','+a;for(const tj of eT.get(key)){if(done[tj])continue;done[tj]=true;q.push(tj);const c=T[tj].find(v=>v!==a&&v!==b);if(U[c])continue;
    const da=len(sub(V[c],V[a])),db=len(sub(V[c],V[b])),A=U[a],B=U[b],d=Math.hypot(B[0]-A[0],B[1]-A[1])||1e-9,x=(da*da-db*db+d*d)/(2*d),y=Math.sqrt(Math.max(0,da*da-x*x)),ex=[(B[0]-A[0])/d,(B[1]-A[1])/d],ey=[-ex[1],ex[0]];
    const C=U[t.find(v=>v!==a&&v!==b)],s1=[A[0]+ex[0]*x+ey[0]*y,A[1]+ex[1]*x+ey[1]*y],s2=[A[0]+ex[0]*x-ey[0]*y,A[1]+ex[1]*x-ey[1]*y],side=p=>(B[0]-A[0])*(p[1]-A[1])-(B[1]-A[1])*(p[0]-A[0]);
    U[c]=Math.sign(side(s1))!==Math.sign(side(C))?s1:s2;}}}
  for(let i=0;i<n;i++)if(!U[i])U[i]=U[pin].slice();
  if(tutte){const loops=boundary(T).map(l=>({l,L:l.reduce((t,v,k)=>t+len(sub(V[v],V[l[(k+1)%l.length]])),0)})).sort((a,b)=>b.L-a.L).map(o=>o.l);if(loops.length){const lp=loops[0],seg=lp.map((v,k)=>len(sub(V[v],V[lp[(k+1)%lp.length]]))),per=seg.reduce((x,y)=>x+y,0)||1,R0=per/(2*Math.PI);
      const fixed=new Map();let acc=0;lp.forEach((v,k)=>{const th=2*Math.PI*acc/per;fixed.set(v,[R0*Math.cos(th),R0*Math.sin(th)]);acc+=seg[k];});
      const nb=Array.from({length:n},()=>new Set());T.forEach(t=>{for(let k=0;k<3;k++){nb[t[k]].add(t[(k+1)%3]);nb[t[k]].add(t[(k+2)%3]);}});
      const X=Array.from({length:n},(_,i)=>fixed.get(i)||[0,0]);
      for(let it=0;it<3000;it++){let ch=0;for(let i=0;i<n;i++){if(fixed.has(i)||!nb[i].size)continue;let x=0,y=0;for(const j of nb[i]){x+=X[j][0];y+=X[j][1];}x/=nb[i].size;y/=nb[i].size;ch=Math.max(ch,Math.abs(x-X[i][0])+Math.abs(y-X[i][1]));X[i]=[x,y];}if(ch<1e-4*R0)break;}
      let sg=0;T.forEach(t=>{const[p,q,r]=t.map(i=>X[i]);sg+=(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);});
      for(let i=0;i<n;i++)U[i]=sg<0?[-X[i][0],X[i][1]]:X[i];}}
  /* ARAP: local step (best rotation per triangle), global step (sparse solve, warm-started, Jacobi-preconditioned CG), until it settles */
  const nt=T.length,EW=new Float64Array(nt*3),EX=new Float64Array(nt*3),EY=new Float64Array(nt*3);
  T.forEach((t,ti)=>{const L=loc[ti];for(let k=0;k<3;k++){const o=(k+2)%3;EW[ti*3+k]=0.5*Math.max(cot(L[o],L[k],L[(k+1)%3]),1e-6);EX[ti*3+k]=L[k][0]-L[(k+1)%3][0];EY[ti*3+k]=L[k][1]-L[(k+1)%3][1];}});
  const deg=new Float64Array(n);for(let i=0;i<n;i++)for(const[,w]of adj[i])deg[i]+=w;
  const AJ=adj.map(a=>Int32Array.from(a.map(e=>e[0]))),AW=adj.map(a=>Float64Array.from(a.map(e=>e[1])));
  const Ax=(v,o)=>{for(let i=0;i<n;i++){if(i===pin){o[i]=v[i];continue;}let s=0;const J=AJ[i],Wt=AW[i];for(let k=0;k<J.length;k++){const j=J[k];if(j!==pin)s+=Wt[k]*v[j];}o[i]=deg[i]*v[i]-s;}};
  const Mi=Float64Array.from(deg,(d,i)=>i===pin||!d?1:1/d);
  const X=[Float64Array.from(U,p=>p[0]),Float64Array.from(U,p=>p[1])];
  const bx=new Float64Array(n),by=new Float64Array(n),r=new Float64Array(n),z=new Float64Array(n),p=new Float64Array(n),Ap=new Float64Array(n);
  let prevE=Infinity;
  for(let it=0;it<400;it++){
    bx.fill(0);by.fill(0);let E=0;
    for(let ti=0;ti<nt;ti++){const t=T[ti];let a=0,b=0;for(let k=0;k<3;k++){const i=t[k],j=t[(k+1)%3],ux=X[0][i]-X[0][j],uy=X[1][i]-X[1][j],ex=EX[ti*3+k],ey=EY[ti*3+k];a+=ex*ux+ey*uy;b+=ex*uy-ey*ux;}
      const rn=Math.hypot(a,b)||1,c=a/rn,s2=b/rn;
      for(let k=0;k<3;k++){const i=t[k],j=t[(k+1)%3],w=EW[ti*3+k],ex=EX[ti*3+k],ey=EY[ti*3+k],rx=c*ex-s2*ey,ry=s2*ex+c*ey;
        const d0=X[0][i]-X[0][j]-rx,d1=X[1][i]-X[1][j]-ry;E+=w*(d0*d0+d1*d1);bx[i]+=w*rx;by[i]+=w*ry;bx[j]-=w*rx;by[j]-=w*ry;}}
    if(it>3&&prevE-E<2e-6*prevE)break;prevE=E;
    for(const[bb,dim]of[[bx,0],[by,1]]){const x=X[dim];
      bb[pin]=x[pin];for(const[j,w]of adj[pin])if(j!==pin)bb[j]+=w*x[pin];
      Ax(x,Ap);let rz=0,bn=0;for(let i=0;i<n;i++){r[i]=bb[i]-Ap[i];z[i]=Mi[i]*r[i];p[i]=z[i];rz+=r[i]*z[i];bn+=bb[i]*bb[i];}
      const tol=1e-16*(bn||1);
      for(let k=0;k<400;k++){let rr=0;for(let i=0;i<n;i++)rr+=r[i]*r[i];if(rr<=tol)break;Ax(p,Ap);let pAp=0;for(let i=0;i<n;i++)pAp+=p[i]*Ap[i];const al=rz/pAp;let nz=0;
        for(let i=0;i<n;i++){x[i]+=al*p[i];r[i]-=al*Ap[i];z[i]=Mi[i]*r[i];nz+=r[i]*z[i];}const be=nz/rz;rz=nz;for(let i=0;i<n;i++)p[i]=z[i]+be*p[i];}}
  }
  for(let i=0;i<n;i++)U[i]=[X[0][i],X[1][i]];
  return U;
}
function boundary(T){const cnt=new Map();T.forEach(t=>{for(let k=0;k<3;k++){const a=t[k],b=t[(k+1)%3],key=a<b?a+','+b:b+','+a;const c=cnt.get(key);cnt.set(key,c?{n:c.n+1}:{n:1,a,b});}});
  const nxt=new Map();for(const[,e]of cnt)if(e.n===1){(nxt.get(e.a)||nxt.set(e.a,[]).get(e.a)).push(e.b);(nxt.get(e.b)||nxt.set(e.b,[]).get(e.b)).push(e.a);}
  const seen=new Set(),loops=[];for(const s of nxt.keys()){if(seen.has(s))continue;const loop=[s];seen.add(s);let prev=-1,cur=s;for(;;){const nb=(nxt.get(cur)||[]).find(x=>x!==prev&&!seen.has(x));if(nb==null)break;seen.add(nb);loop.push(nb);prev=cur;cur=nb;}loops.push(loop);}
  return loops.sort((a,b)=>b.length-a.length);}
$('go').onclick=()=>{
  if(!S.sel.size){$('res').innerHTML='<p class="bad">Pick at least one on-part face first.</p>';return;}
  $('res').innerHTML='<p class="note">Flattening…</p>';
  setTimeout(()=>{try{
    let{V,T}=extract([...S.sel]);const comps=components(T,V.length);let warn='';
    if(comps.length>1){warn=`The selected faces form ${comps.length} separate pieces; showing the biggest. Flatten the others on their own.`;const keep=new Set(comps[0]);T=T.filter((t,i)=>keep.has(i));}
    const U=flatten(V,T);
    let A3=0,A2=0,mx=0;const ES=[];T.forEach(t=>{const[a,b,c]=t.map(i=>V[i]);A3+=len(cross(sub(b,a),sub(c,a)))/2;const[p,q,r]=t.map(i=>U[i]);A2+=Math.abs((q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]))/2;for(let k=0;k<3;k++){const i=t[k],j=t[(k+1)%3],l3=len(sub(V[i],V[j])),l2=Math.hypot(U[i][0]-U[j][0],U[i][1]-U[j][1]);if(l3>1e-6)ES.push([Math.abs(l2/l3-1),l3]);}});
    /* stretch: the worst edges after leaving out the worst 1% of edge length (one sliver triangle shouldn't decide it) */
    {ES.sort((p,q)=>q[0]-p[0]);const tot=ES.reduce((x,e)=>x+e[1],0);let acc=0;for(const[v,l]of ES){acc+=l;if(acc>=0.01*tot){mx=v;break;}}}
    /* orient: long axis horizontal */
    const used=[...new Set(T.flat())];const cx=used.reduce((s,i)=>s+U[i][0],0)/used.length,cy=used.reduce((s,i)=>s+U[i][1],0)/used.length;let sxx=0,syy=0,sxy=0;used.forEach(i=>{const x=U[i][0]-cx,y=U[i][1]-cy;sxx+=x*x;syy+=y*y;sxy+=x*y;});let an=-0.5*Math.atan2(2*sxy,sxx-syy);S.refAxis='';
    /* 0° = the part's long direction in 3D (main axis of the selected surface). Each triangle tells where that
       direction lands in the flat shape; the flat shape is turned so it points along the cut rectangle's length.
       This keeps the fibre angles tied to the mold, and gives mirrored molds (L / R) the same size. */
    {const m3=[0,0,0];used.forEach(i=>{for(let k=0;k<3;k++)m3[k]+=V[i][k]/used.length;});const C=[[0,0,0],[0,0,0],[0,0,0]];
     used.forEach(i=>{const d=sub(V[i],m3);for(let r=0;r<3;r++)for(let c2=0;c2<3;c2++)C[r][c2]+=d[r]*d[c2];});
     let pca=[1,0.3,0.1];for(let it=0;it<60;it++){const w=[0,1,2].map(r=>C[r][0]*pca[0]+C[r][1]*pca[1]+C[r][2]*pca[2]);const l=len(w)||1;pca=w.map(v=>v/l);}
     /* candidates: the CAD X, Y, Z axes (molds are drawn square to the car) and the surface's own main axis;
        the one that lies best in the surface and points the same way everywhere wins */
     const cands=[];for(const ax of[[1,0,0],[0,1,0],[0,0,1],pca]){let sx=0,sy=0;T.forEach(t=>{const[a,b,c]=t.map(i=>V[i]),[p,q,r]=t.map(i=>U[i]);const e1=sub(b,a),e2=sub(c,a),nn=cross(e1,e2),A=len(nn);if(A<1e-12)return;
       const g11=dot(e1,e1),g12=dot(e1,e2),g22=dot(e2,e2),det=g11*g22-g12*g12;if(Math.abs(det)<1e-12)return;const d1=dot(ax,e1),d2=dot(ax,e2);const al=(g22*d1-g12*d2)/det,be=(g11*d2-g12*d1)/det;
       const w=[al*(q[0]-p[0])+be*(r[0]-p[0]),al*(q[1]-p[1])+be*(r[1]-p[1])],th=Math.atan2(w[1],w[0]),m=Math.hypot(w[0],w[1])*A;sx+=m*Math.cos(2*th);sy+=m*Math.sin(2*th);});
       cands.push({sc:Math.hypot(sx,sy),t:-0.5*Math.atan2(sy,sx),ax});}
     /* of the axes that lie well in the surface, take the one that needs the smallest rectangle */
     const pts=used.map(i=>[U[i][0]-cx,U[i][1]-cy]),box=t=>{const c=Math.cos(t),s2=Math.sin(t);let a0=1e18,a1=-1e18,b0=1e18,b1=-1e18;for(const[x,y]of pts){const u=x*c-y*s2,v=x*s2+y*c;if(u<a0)a0=u;if(u>a1)a1=u;if(v<b0)b0=v;if(v>b1)b1=v;}return(a1-a0)*(b1-b0);};
     const top=Math.max(...cands.map(c=>c.sc));const ok=cands.filter(c=>c.sc>=0.7*top&&c.sc>0).map(c=>({...c,A:box(c.t)}));
     if(ok.length){const b=ok.reduce((p,q)=>q.A<p.A*0.995?q:p);an=b.t;S.refAxis=b.ax===pca?'the surface\'s main axis':'the CAD '+'XYZ'[b.ax.indexOf(1)]+' axis';
       /* length along the cut rectangle's long side (a 90° turn keeps 0/90 and ±45 the same for woven cloth) */
       {const c=Math.cos(an),s2=Math.sin(an);let a0=1e18,a1=-1e18,b0=1e18,b1=-1e18;for(const[x,y]of pts){const u=x*c-y*s2,v=x*s2+y*c;a0=Math.min(a0,u);a1=Math.max(a1,u);b0=Math.min(b0,v);b1=Math.max(b1,v);}if(a1-a0<b1-b0)an+=Math.PI/2;}}}
    const Q=U.map(p=>{const x=p[0]-cx,y=p[1]-cy;return[x*Math.cos(an)-y*Math.sin(an),x*Math.sin(an)+y*Math.cos(an)];});
    const ar2=l=>Math.abs(l.reduce((t,p,i)=>{const q=l[(i+1)%l.length];return t+p[0]*q[1]-q[0]*p[1];},0));const loops=boundary(T).map(l=>l.map(i=>Q[i])).sort((a,b)=>ar2(b)-ar2(a));const out=loops[0]||[];
    const xs=used.map(i=>Q[i][0]),ys=used.map(i=>Q[i][1]),x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys);
    const m=Math.max(0,+$('margin').value||0)*IMIN,Lf=x1-x0,Wf=y1-y0;
    /* top-view size of the same faces for comparison */
    const pu=used.map(i=>dot(V[i],S.R[0])),pv=used.map(i=>dot(V[i],S.R[1]));const tu=Math.max(...pu)-Math.min(...pu),tv=Math.max(...pv)-Math.min(...pv);const tL=Math.max(tu,tv),tW=Math.min(tu,tv);
    const ref=(+$('ref').value)/IMIN2;const dA=ref>0?((A3/1e6-ref)/ref*100):null;
    const svg=flatSVG(loops,x0,x1,y0,y1,m);
    let per=0;out.forEach((p,i)=>{const q=out[(i+1)%out.length];per+=Math.hypot(q[0]-p[0],q[1]-p[1]);});S.flat={outer:out,holes:loops.slice(1),A:A2,per,x0,x1,y0,y1};S.result={L:Math.round(Lf),W:Math.round(Wf),A:+(A3/1e6).toFixed(4),stretch:+(mx*100).toFixed(1),faces:[...S.sel].map(f=>f+1).sort((p,q)=>p-q),file:S.file||''};
    /* gaps: groups of faces you left out that are surrounded by selected faces (holes in the ply) */
    const gaps=[];{const seen=new Set();S.faces.forEach(f=>{if(S.sel.has(f.i)||seen.has(f.i))return;const comp=[],q=[f.i];seen.add(f.i);let open=false;
      while(q.length){const a=q.pop();comp.push(a);const nb=S.adj[a]||[];if(!nb.length)open=true;for(const[b]of nb){if(S.sel.has(b))continue;if(!seen.has(b)){seen.add(b);q.push(b);}}}
      const touches=comp.some(a=>(S.adj[a]||[]).some(([b])=>S.sel.has(b)));if(!touches||open)return;
      /* enclosed only if every face around the group is selected, and the group is small next to the selection */
      const area=comp.reduce((t,a)=>t+S.faces[a].area,0);const selA=[...S.sel].reduce((t,a)=>t+S.faces[a].area,0);
      const outside=comp.some(a=>(S.adj[a]||[]).length<2);if(!outside&&area<0.4*selA)gaps.push({faces:comp.sort((x,y)=>x-y),area});});}
    /* also single faces left out between two smoothly-joined selected faces (corner blends): they leave a slit */
    {const lim=+$('smooth').value||30,selA=[...S.sel].reduce((t,a)=>t+S.faces[a].area,0),inGap=new Set(gaps.flatMap(g=>g.faces));
     S.faces.forEach(f=>{if(S.sel.has(f.i)||inGap.has(f.i))return;const nb=(S.adj[f.i]||[]).filter(([b])=>S.sel.has(b));
       if(new Set(nb.map(x=>x[0])).size>=2&&nb.some(([,ang])=>ang<=lim)&&f.area<0.05*selA)gaps.push({faces:[f.i],area:f.area});});}
    S.gaps=gaps;
    $('res').innerHTML=`${warn?`<p class="bad">${esc(warn)}</p>`:''}${(()=>{const selA=[...S.sel].reduce((t,a)=>t+S.faces[a].area,0),small=gaps.filter(g=>g.area<0.05*selA),big=gaps.filter(g=>g.area>=0.05*selA),nm=g=>`${g.faces.slice(0,5).map(i=>'#'+(i+1)).join(', ')}${g.faces.length>5?'…':''} (${(g.area/1e6*IMIN2).toFixed(1)} in²)`;S.smallGaps=small;
      return (small.length?`<p class="bad" id="im-gapnote">${small.length} face${small.length>1?'s were':' was'} left out between selected faces, which splits or notches the ply: ${small.map(nm).join('; ')}. <button class="btn" id="im-fillgaps" type="button">Add ${small.length>1?'them':'it'} and flatten again</button></p>`:'')
        +(big.length?`<p class="note">Cut-out${big.length>1?'s':''} left in the ply: ${big.map(nm).join('; ')}. Fine if that's a pocket or opening the carbon shouldn't cover.</p>`:'');})()}
      <div class="big"><div><b>${imfin(Lf+2*m)} × ${imfin(Wf+2*m)}</b><span>ply to cut, with ${imfin(m)} margin</span></div><div><b>${imfin(Lf)} × ${imfin(Wf)}</b><span>flat on-part outline</span></div><div><b>${(A2/1e6*IMIN2).toFixed(1)} in²</b><span>flat area (3D: ${(A3/1e6*IMIN2).toFixed(1)})</span></div><div><b class="${mx<0.02?'good':'bad'}">${(mx*100).toFixed(1)}%</b><span>max stretch ${mx<0.02?'— unrolls cleanly':'— double-curved, check drape'}</span></div></div>
      <div class="flat">${svg}</div>
      <p class="note">Seen in the current view this surface measures ${imfin(tL)} × ${imfin(tW)}; the true flat size is ${imfin(Lf)} × ${imfin(Wf)} (${tW>0&&Wf>tW?'+'+imfin(Wf-tW):''} across). ${dA!=null?`Area vs reference: ${Math.abs(dA)<0.05?'0.0':(dA>0?'+':'')+dA.toFixed(1)}%.`:''} ${S.refAxis?`The rectangle's length runs along ${S.refAxis}, so 0° and ±45° line up with the mold. `:''}The gold halo is the trim margin the planner adds; the dashed box is the rectangle it will cut.</p><div class="row" style="margin-top:12px"><button class="pri" id="im-use">Use ${imfin(Lf)} × ${imfin(Wf)} for this mold</button><span class="note">Length × width of the flat on-part shape; the planner adds the trim margin.</span></div>`;
    const fg=$('fillgaps');if(fg)fg.onclick=()=>{(S.smallGaps||[]).forEach(g=>g.faces.forEach(i=>S.sel.add(i)));recolor();draw();list();check();$('go').click();};
  }catch(e){$('res').innerHTML='<p class="bad">Flattening failed: '+esc(e.message||e)+'</p>';}},30);
};
function flatSVG(loops,x0,x1,y0,y1,m){
  const Wd=x1-x0+2*m,Hd=y1-y0+2*m,fs=Math.max(Wd,Hd)/45,pl=fs*2,pt=fs*4.5,pr=fs*9,pb=fs*2,VB=`${x0-m-pl} ${y0-m-pt} ${Wd+pl+pr} ${Hd+pt+pb}`;
  const path=loops.map(l=>'M'+l.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join('L')+'Z').join('');
  return`<svg viewBox="${VB}" role="img" aria-label="Flat ply outline"><rect x="${x0-m}" y="${y0-m}" width="${Wd}" height="${Hd}" fill="none" stroke="#a3a5ab" stroke-dasharray="${fs*0.6} ${fs*0.4}" stroke-width="${fs*0.12}"/>
  <path d="${path}" fill="rgba(207,185,145,.25)" stroke="rgba(207,185,145,.35)" stroke-width="${2*m}" stroke-linejoin="round" fill-rule="evenodd"/>
  <path d="${path}" fill="#cfb991" stroke="#f3e9d2" stroke-width="${fs*0.1}" fill-rule="evenodd"/>
  <line x1="${x0-m}" y1="${y0-m-fs*1.6}" x2="${x1+m}" y2="${y0-m-fs*1.6}" stroke="#8fd19e" stroke-width="${fs*0.12}"/><text x="${(x0+x1)/2}" y="${y0-m-fs*2.2}" fill="#8fd19e" font-size="${fs*1.3}" text-anchor="middle" font-family="Barlow Semi Condensed" font-weight="700">${imfin(Wd)}</text>
  <line x1="${x1+m+fs*1.6}" y1="${y0-m}" x2="${x1+m+fs*1.6}" y2="${y1+m}" stroke="#8fd19e" stroke-width="${fs*0.12}"/><text x="${x1+m+fs*2.2}" y="${(y0+y1)/2+fs*0.45}" fill="#8fd19e" font-size="${fs*1.3}" font-family="Barlow Semi Condensed" font-weight="700">${imfin(Hd)}</text></svg>`;
}
$('file').addEventListener('change',async e=>{const fs=[...e.target.files];if(!fs.length)return;status('Loading the STEP reader…');try{await lib();}catch(err){status(err.message);return;}
  for(let i=0;i<fs.length;i++)await loadBuf(await fs[i].arrayBuffer(),fs[i].name,$('ref').value,i>0);e.target.value='';});
$('add').addEventListener('change',async e=>{const fs=[...e.target.files];if(!fs.length||!S.srcs)return;try{await lib();}catch(err){status(err.message);return;}
  for(const f of fs)await loadBuf(await f.arrayBuffer(),f.name,$('ref').value,true);e.target.value='';});
$('res').addEventListener('click',e=>{if(e.target.id!=='im-use'||!S.result)return;const r=S.result;close();onUse&&onUse(r);});
$('close').onclick=()=>close();
document.getElementById('im-root').addEventListener('keydown',e=>{if(e.key==='Escape')close();});
function close(){document.getElementById('im-root').hidden=true;document.body.style.overflow='';}
window.PERImport._close=close;
window.PERImport._state=()=>S;
resetFor=label=>{if(S.lastLabel!==label){S.srcs=null;$('addl').hidden=true;}S.lastLabel=label;};
window.PERImport._draw=()=>{if(S.mesh)draw();};
}
window.PERImport={open(opts={},cb){if(!built)build();onUse=cb;resetFor&&resetFor(opts.label);const r=document.getElementById('im-root');r.hidden=false;document.body.style.overflow='hidden';
  document.getElementById('im-title').textContent='Import mold from STEP'+(opts.label?' — '+opts.label:'');if(opts.trim!=null)document.getElementById('im-margin').value=Math.round(opts.trim/IMIN*1000)/1000;if(opts.ref)document.getElementById('im-ref').value=(opts.ref*IMIN2).toFixed(1);
  lib().catch(()=>{});setTimeout(()=>window.PERImport._draw&&window.PERImport._draw(),30);document.getElementById('im-close').focus();}};
})();
