/* Carbon Cut Plan storage on GitHub: one file per project, carbon_project_<NAME>.json, in the data repo. */
(()=>{'use strict';
const REPO=(location.hostname.endsWith('.github.io')?location.hostname.split('.')[0]:'hmanamala')+'/per-stock-data';
const PKEY='per-carbon-project',CONFIG='per_projects_config.json';
const token=localStorage.getItem('per-stock-auth')||sessionStorage.getItem('per-stock-auth')||'';
const api=p=>`https://api.github.com/repos/${REPO}/contents/${p}`,auth={Authorization:'Bearer '+token};
const safe=n=>String(n).trim().replace(/[^A-Za-z0-9_-]/g,'_'),clone=v=>v===undefined?v:JSON.parse(JSON.stringify(v));
async function get(path){
  const r=await (token?fetch(api(path)+'?t='+Date.now(),{headers:{...auth,Accept:'application/vnd.github.raw+json'},cache:'no-store'}):fetch(`https://raw.githubusercontent.com/${REPO}/HEAD/${path}`,{cache:'no-store'}));
  if(r.status===404)return{data:null,sha:null};
  if(!r.ok)throw new Error(`GitHub error ${r.status} reading ${path}`);
  const b=new Uint8Array(await r.arrayBuffer()),h=new TextEncoder().encode(`blob ${b.length}\0`),all=new Uint8Array(h.length+b.length);all.set(h);all.set(b,h.length);
  const sha=[...new Uint8Array(await crypto.subtle.digest('SHA-1',all))].map(x=>x.toString(16).padStart(2,'0')).join('');
  return{data:JSON.parse(new TextDecoder().decode(b)),sha};
}
let queue=Promise.resolve();
/* read the newest file, change one thing, write it back; retry if a teammate saved in between */
function change(path,blank,edit){
  const run=async()=>{if(!token)throw new Error('Sign in to save changes.');
    for(let i=0;i<4;i++){const f=await get(path),d=f.data||blank();edit(d);
      let s='';for(const c of new TextEncoder().encode(JSON.stringify(d,null,4)))s+=String.fromCharCode(c);
      const r=await fetch(api(path),{method:'PUT',headers:auth,body:JSON.stringify({message:'Carbon Cut Plan: update '+path,content:btoa(s),sha:f.sha||undefined})});
      if(r.ok)return d;if(r.status!==409&&r.status!==422)throw new Error('NOT SAVED (GitHub error '+r.status+')');
      await new Promise(z=>setTimeout(z,700));}
    throw new Error('NOT SAVED: the file kept changing. Try again.');};
  const p=queue.then(run);queue=p.catch(()=>{});return p;
}
let project='PER27',projects=['PER27'],state={},listeners=[],login='';
const file=n=>`carbon_project_${safe(n||project)}.json`;
const blank=n=>({__format:'carbon-cut-plan/1',project:n||project,parts:{},stock:{},plans:{},offcuts:{},config:{}});
const snap=(c,id)=>{const m=state[c]||{};return id?{id,exists:id in m,metadata:{fromCache:false},data:()=>clone(m[id])}:{metadata:{fromCache:false},docs:Object.entries(m).map(([k,v])=>({id:k,exists:true,data:()=>clone(v)}))};};
const emit=()=>listeners.forEach(l=>l.cb(snap(l.c,l.id)));
const save=async edit=>{state=await change(file(),blank,d=>{for(const c of['parts','stock','plans','offcuts','config'])d[c]=d[c]||{};edit(d);});emit();};
const listen=(c,id,cb)=>{const l={c,id,cb};listeners.push(l);setTimeout(()=>cb(snap(c,id)),0);return()=>{listeners=listeners.filter(x=>x!==l);};};
const doc=(c,id)=>({id,
  get:async()=>snap(c,id),
  set:v=>save(d=>{d[c][id]=clone(v);}),
  update:patch=>save(d=>{if(!d[c][id])throw new Error('That record no longer exists.');for(const[k,v]of Object.entries(patch)){if(v&&v.__delete__)delete d[c][id][k];else d[c][id][k]=clone(v);}}),
  delete:()=>save(d=>{delete d[c][id];}),
  onSnapshot:cb=>listen(c,id,cb)});
const db={collection:c=>({doc:id=>doc(c,id||Math.random().toString(36).slice(2,10)),onSnapshot:cb=>listen(c,null,cb)}),doc:p=>doc(...p.split('/'))};
const user={id:async()=>login,can:async()=>!!token,
  canEdit:async()=>{const n=state.config?.editors?.names||[];return!!token&&(!n.length||n.some(x=>x.toLowerCase()===login.toLowerCase()));},
  profiles:async ids=>Object.fromEntries(ids.map(i=>[i,{name:i}]))};
const downloads={save:async({filename,data})=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data]));a.download=filename;document.body.appendChild(a);a.click();setTimeout(()=>a.remove(),2000);}};
async function refresh(){const f=await get(file()),next=f.data||blank();if(JSON.stringify(next)!==JSON.stringify(state)){state=next;emit();}}
async function newProject(name){
  name=safe(name);if(!name)return;if(projects.includes(name))throw new Error(name+' already exists.');
  if(!(await get(file(name))).data)await change(file(name),()=>({...blank(name),stock:clone(state.stock||{}),config:clone(state.config||{})}),()=>{});
  const foam=`per_project_${name}.json`;
  if(!(await get(foam)).data)await change(foam,()=>({project_name:name,inventory:[],part_history:[],drafts:[],last_operator_name:'',settings:{kerf:0.25}}),()=>{});
  await change(CONFIG,()=>({projects:[]}),d=>{d.projects=[...new Set([...(d.projects||projects),name])];d.active_project=name;});
  localStorage.setItem(PKEY,name);location.reload();
}
function header(){
  const sel=document.getElementById('proj');if(!sel)return;
  sel.innerHTML=projects.map(p=>`<option ${p===project?'selected':''}>${safe(p)}</option>`).join('');
  sel.onchange=()=>{localStorage.setItem(PKEY,sel.value);location.reload();};
  const add=document.getElementById('newproj');add.hidden=!token;
  add.onclick=()=>{const n=prompt('New project name (e.g. PER28)');if(n)newProject(n).catch(e=>alert(e.message));};
  const a=document.getElementById('signin');a.textContent=token?'Sign out':'Sign in';
  a.onclick=()=>{if(token){localStorage.removeItem('per-stock-auth');sessionStorage.removeItem('per-stock-auth');location.reload();}else location.href='../?signin=carbon';};
}
let ready;
const boot=()=>ready||(ready=(async()=>{
  const cfg=(await get(CONFIG)).data||{};projects=cfg.projects?.length?cfg.projects:projects;
  const want=localStorage.getItem(PKEY);project=projects.includes(want)?want:projects.includes(cfg.active_project)?cfg.active_project:projects[0];
  if(token){const r=await fetch('https://api.github.com/user',{headers:auth});if(r.ok)login=(await r.json()).login;}
  state=(await get(file())).data||blank();header();
  setInterval(()=>refresh().catch(console.warn),token?20000:60000);
})());
window.claude={use:async cap=>{await boot();return{db,user,downloads}[cap];}};
window.CCP={refresh,newProject,get where(){return`${REPO}/${file()} on GitHub`;},
  exportAll:async()=>downloads.save({filename:file(),data:JSON.stringify(state,null,1)}),
  importAll:async f=>{const all=JSON.parse(await f.text());let n=0;await save(d=>{n=0;for(const c of['parts','stock','plans','offcuts','config'])for(const[id,v]of Object.entries(all[c]||{})){d[c][id]=v;n++;}});return n;}};
})();
