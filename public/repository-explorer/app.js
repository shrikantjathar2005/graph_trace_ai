'use strict';
const $=id=>document.getElementById(id), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons={
 github:'<path fill="currentColor" stroke="none" d="M12 .7a11.6 11.6 0 0 0-3.67 22.6c.58.1.8-.25.8-.56v-2.16c-3.23.7-3.91-1.37-3.91-1.37-.53-1.34-1.29-1.7-1.29-1.7-1.05-.72.08-.71.08-.71 1.17.08 1.78 1.2 1.78 1.2 1.04 1.78 2.72 1.27 3.39.97.1-.75.41-1.26.74-1.55-2.58-.29-5.29-1.29-5.29-5.74 0-1.27.46-2.3 1.2-3.12-.12-.3-.52-1.48.11-3.08 0 0 .98-.31 3.19 1.19a11 11 0 0 1 5.81 0c2.22-1.5 3.19-1.19 3.19-1.19.64 1.6.24 2.78.12 3.08.74.82 1.19 1.85 1.19 3.12 0 4.46-2.72 5.45-5.31 5.74.42.36.79 1.07.79 2.16v3.16c0 .31.21.67.8.56A11.6 11.6 0 0 0 12 .7Z"/>',
 branch:'M6 3v12m0 0a3 3 0 1 1 0 6 3 3 0 1 1 0-6Zm12-6a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm0 0c0 6-6 3-9 8',
 down:'m6 9 6 6 6-6',up:'m6 15 6-6 6 6',right:'m9 6 6 6-6 6',left:'m15 6-6 6 6 6',
 search:'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM16 16l5 5',
 route:'M7 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Zm15-12a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM7 18h10a3 3 0 1 0 0-6H7a3 3 0 1 1 0-6h10',
 moon:'M20.7 13.1A9 9 0 1 1 10.9 3a7 7 0 0 0 9.8 10.1Z',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Zm-13-3a3 3 0 1 1 5 2c-1 1-2 1-2 3m0 3h.01',
 network:'M15 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM7 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm16 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM10 8l-4 7m8-7 4 7M7 18h10',
 tree:'M4 3h6v5H4zM7 8v10h6M7 12h6m1-3h6v5h-6zm0 8h6v5h-6z',
 filter:'M3 6h5m4 0h9M3 12h10m4 0h4M3 18h3m4 0h11M8 4v4m9 2v4M6 16v4',
 reset:'M3 11a9 9 0 1 1 2 7M3 4v7h7',
 expand:'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5',
 shrink:'M3 8h5V3m13 5h-5V3M8 21v-5H3m13 5v-5h5',
 panel:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM15 3v18',
 minus:'M5 12h14',plus:'M5 12h14M12 5v14',close:'M6 6l12 12m0-12L6 18',
 fit:'M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m13-5v3a2 2 0 0 1-2 2h-3M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
 mouse:'M5 9a7 7 0 1 1 14 0v6a7 7 0 1 1-14 0ZM12 6v4',
 lock:'M7 11V7a5 5 0 0 1 10 0v4M6 11h12a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2Z',
 commit:'M2 12h6m8 0h6m-6 0a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
 folder:'M3 7V5a1.5 1.5 0 0 1 1.5-1.5H10l2.5 3H20A1.5 1.5 0 0 1 21.5 8v10a2 2 0 0 1-2 2h-15a2 2 0 0 1-2-2V7ZM3 9h18',
 file:'M6 2h8l5 5v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1ZM14 2v6h5M9 12h6m-6 4h6',
 repo:'M6 18h14V3H6a3 3 0 0 0-3 3v14a2 2 0 0 1 2-2m0 0a2 2 0 0 0 0 4h3m9 0h3v-4M8 7v7m4 4v5l2-1.5L16 23v-5',
 box:'m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
 code:'M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
 api:'M7 5h-2a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h2M17 5h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-2M7 12h.1m4.9 0h.1m4.9 0h.1',
 external:'M14 3h7v7M21 3 11 13M10 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
 swap:'M8 20V4m-4 4 4-4 4 4m4-4v16m-4-4 4 4 4-4',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 check:'M5 12l4 4L19 6',history:'M3 10a9 9 0 1 1 2 8m-2-14v6h6m3-3v5l4 2',
 dots:'M4 12h.1M12 12h.1m8 0h.1',
};
function icon(name,size=18,color='',filled=false){
 let d=icons[name]||icons.code;
 return '<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+(size>24?1.65:1.8)+'" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="color:'+color+'">'+(d.startsWith('<')?d:'<path d="'+d+'" '+(filled?'fill="currentColor" fill-opacity=".17"':'')+'/>')+'</svg>'
}
document.querySelectorAll('[data-i]').forEach(el=>el.innerHTML=icon(el.dataset.i,el.closest('header')?20:18));
const palette={backend:'#3577ef',frontend:'#8557eb',docs:'#f2a126',shared:'#17b0cc',scripts:'#ed6476',sample_project:'#14b38d','brag-output':'#e268b3','@files':'#7388a6',src:'#3577ef',public:'#8557eb',tests:'#14b38d',decisions:'#e268b3'};
const ico=n=>({Repository:'repo',Directory:'folder',File:'file',Module:'code','API route':'route',Package:'box',Group:'layers',Class:'box',Interface:'api'}[n.type]||'code');
const hue=n=>n.type==='Repository'?'#2c6af1':n.type==='Package'?'#d18522':n.type==='API route'?'#0aa48b':palette[n.path.split('/')[0]]||palette['@files'];
const glyph=(n,size=18)=>icon(ico(n),size,hue(n),n.type==='Directory');
const plural=(x,word)=>x+' '+word+(x===1?'':'s');
const fmt=n=>n.toLocaleString('en-US');
const attr=esc;
const root='@root',small=()=>innerWidth<=850;
let whole=false,g,by,selected,center,view='graph',page=0,opened,tracePath=null,traceConfig={},popAnchor=null,noticeTimer;
const groups={'Structure':['Contains'],'Imports':['Imports'],'Definitions':['Defines'],'API routes':['Exposes','Handles','Requests'],'Calls':['Calls'],'Packages':['Requires'],'References':['References']};
let disabled=new Set(),verified=true,inferred=true,extra=true;
function allow(e){return (e.i?inferred:verified)&&!disabled.has(e.k)}
function clearFilters(){disabled.clear();verified=inferred=extra=true}
function setData(data){
  g=new GraphIndex(data);by=g.byID;
  $('version').textContent=data.archived?'Archive':'main';$('hash').textContent=data.sha.slice(0,7);
  $('reponame').textContent=g.root.name;
  opened=new Set([root]);traceConfig={};clearFilters();home();
}
function say(msg){
 $('notice').textContent=msg;$('notice').hidden=false;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>$('notice').hidden=true,2700)
}
function source(n,line=n.line){
 if(g.data.archived||n.type==='Package')return '';
 let base='https://github.com/'+g.data.repository;
 return base+(['Repository','Directory','Group'].includes(n.type)?'/tree/':'/blob/')+g.data.sha+(n.path?'/'+n.path.split('/').map(encodeURIComponent).join('/'):'')+(line?'#L'+line:'')
}
function ext(url,label,cls=''){return '<a href="'+attr(url)+'" class="'+cls+'" target="_blank" rel="noopener noreferrer">'+label+'</a>'}
function closePop(){if(popAnchor)popAnchor.setAttribute('aria-expanded','false');popAnchor=null;$('pop').hidden=true}
function panel(open=true){document.body.classList.toggle('hiddenPanel',!open)}
function resetCamera(){z=1;tx=ty=0;transform()}
function home(){
 closePop();whole=false;selected=center=root;tracePath=null;view='graph';page=0;clearFilters();panel(!small());paint(true)
}
function pick(id,focus=false){
 if(!by(id))return;
 closePop();selected=id;
 if(focus){whole=false;center=id;tracePath=null;view='graph';page=0;panel(!small());paint(true)}
 else{
   panel(true);
   if(view==='tree')tree();else if(whole){graphEdges=[];layoutWhole();$('links').innerHTML=graphEdges.map(renderEdge).join('')}
   highlight();details();
 }
}
function reveal(id){
 whole=false;selected=center=id;tracePath=null;page=0;
 if(view==='tree'){
   g.chain(id).slice(0,-1).forEach(n=>opened.add(n.id));if(by(id).type==='Package')opened.add('@pkg');
 }
 panel(true);paint(true);
 if(view==='tree')$('list').querySelector('.active')?.scrollIntoView({block:'center'});
}
function highlight(){
 document.querySelectorAll('.bubble').forEach(el=>el.classList.toggle('picked',el.dataset.node===selected))
}
function paint(fit=false){
 const isTree=view==='tree';$('allfiles').hidden=isTree;
 $('allfiles').classList.toggle('on',whole);
 $('allfiles').setAttribute('aria-pressed',String(whole));$('allfiles').title=whole?'Return to overview':'Show all tracked files';
 $('allfiles').innerHTML=icon('layers',17)+'<span>'+(whole?'Overview':'All files')+'</span>';$('work').classList.toggle('treemode',isTree);
 $('map').hidden=$('hud').hidden=$('crumbs').hidden=$('pagetools').hidden=isTree;$('list').hidden=!isTree;
 $('hover').hidden=$('empty').hidden=true;
 for(let v of ['graph','tree']){
   $(v+'mode').classList.toggle('active',v===view);$(v+'mode').setAttribute('aria-pressed',String(v===view))
 }
 $('filters').classList.toggle('on',!!disabled.size||!verified||!inferred||!extra);
 $('totals').textContent=fmt(g.all.length)+' nodes  ·  '+fmt(g.data.edges.filter(allow).length)+' edges';
 if(isTree)tree();else{if(fit)resetCamera();graph()}
 details()
}
function other(e,id){return by(e.s===id?e.t:e.s)}
function evidence(e){
 const src=by(e.p||e.s),label=e.i?'Inferred':'Verified',cls=e.i?'guess':'v';
 const url=source(src,e.l||0);
 return '<details><summary class="'+cls+'">'+label+(e.l?' · L'+e.l:'')+'</summary>'+esc(e.why||'Direct entry in the Git tree.')+(url?'<br>'+ext(url,'View evidence '+(e.l?'at line '+e.l:'')):'')+'</details>'
}
function contentRow(n){
 return '<button class="contents" data-open="'+attr(n.id)+'">'+glyph(n,19)+'<span>'+esc(n.name)+'</span><small>'+(n.count?plural(n.count,'file'):n.type)+'</small>'+icon('right',15)+'</button>'
}
function heading(title,id='hide'){
 return '<div class="heading"><h2>'+esc(title)+'</h2><button class="icon" id="'+id+'" aria-label="Close '+attr(title.toLowerCase())+'">'+icon('close',19)+'</button></div>'
}
const sorted=arr=>arr.sort((a,b)=>(b.type==='Directory')-(a.type==='Directory')||a.name.localeCompare(b.name));
function details(){
 let el=$('details'),n=by(selected),isRoot=n.id===root,isDir=n.type==='Directory'||n.type==='Group';
 let html=heading(tracePath?'Dependency path':'Node details');
 if(tracePath){
  html+='<div class="section"><div class="between"><h3>'+plural(tracePath.edges.length,'step')+'</h3><button class="textBtn" id="editTrace">Edit path</button></div>';
  html+='<p class="teaser">Shortest path · '+esc(dirNames[traceConfig.mode])+' · '+tracePath.edges.filter(e=>e.i).length+' inferred</p>';
  tracePath.nodes.forEach((id,i)=>{
   const e=tracePath.edges[i];
   html+='<button class="contents '+(selected===id?'active':'')+'" data-pick="'+attr(id)+'">'+glyph(by(id))+'<span title="'+attr(by(id).path)+'">'+esc(by(id).name)+'</span>'+icon('right',15)+'</button>';
   if(e)html+='<div class="step"><strong class="'+(e.i?'guess':'v')+'">'+esc(e.k)+(e.s!==id?' · reverse':'')+'</strong><i>'+esc(e.why||'Source relationship')+'</i>'+evidence(e)+'</div>';
  });
  html+='<div class="actions"><button class="outline" id="endTrace">Exit trace</button></div></div>'
 }
 html+='<div class="detailTop"><div class="entity"><span class="tile" style="--c:'+hue(n)+'">'+icon(ico(n),25)+'</span><div><h1>'+esc(n.name)+'</h1><span class="type">'+esc(n.type)+(g.data.archived?' · Archived':'')+'</span></div></div>';
 if(!isRoot&&n.path)html+='<div class="pathline">'+esc(n.path).replaceAll('/','/<wbr>')+(n.line?'#L'+n.line:'')+'</div>';
 html+='<p>'+esc(n.why)+'</p>';
 if(isRoot){
  const stats=[['Files',g.files.length,'file','#3979ed'],['Directories',g.dirs.length,'folder','#8655e7'],['Modules',g.files.filter(n=>n.type==='Module').length,'box','#12aa91'],g.data.archived?['Functions',g.all.filter(n=>n.type==='Function').length,'code','#e19a29']:['API routes',g.routes.length,'route','#e19a29']];
  html+='<div class="stats">'+stats.map(([name,count,sym,c])=>'<button data-stat="'+name+'" style="--c:'+c+'"><span>'+icon(sym,16)+name+'</span><strong>'+count+'</strong></button>').join('')+'</div>';
  if(!g.data.archived)html+='<div class="actions">'+ext(source(n),icon('github',17)+'View on GitHub'+icon('external',15),'link')+'</div>';
 }else{
  if(source(n))html+=ext(source(n),icon('github',15)+'View source'+icon('external',13),'source');
  html+='<div class="actions"><button class="primary" data-open="'+attr(!tracePath&&n.id===center?(g.parent.get(n.id)||root):n.id)+'">'+(!tracePath&&n.id===center?icon('tree',16)+'Go up':icon(isDir?'folder':'network',16)+(isDir?'Expand':'Focus node'))+'</button><button class="outline" data-start="'+attr(n.id)+'">'+icon('route',16)+'Trace path</button></div>'
 }
 html+='</div>';
 if(isDir||isRoot){
  const kids=sorted(g.children(n.id));
  html+='<div class="section"><div class="between"><h3>'+(isRoot?'Repository contents':'Contents')+' <span class="counter">'+kids.length+'</span></h3></div>'+kids.map(contentRow).join('')+'</div>';
  if(isDir){
   const paths=new Set(g.endpoints(n.id).map(x=>x.path));
   const crosses=g.data.edges.filter(e=>allow(e)&&!['Contains','Defines'].includes(e.k)&&paths.has(by(e.s).path)!==paths.has(by(e.t).path));
   if(crosses.length)html+='<div class="section"><div class="between"><h3>External connections <span class="counter">'+crosses.length+'</span></h3></div><p class="teaser">Links between this group and other files or packages.</p><div class="actions"><button class="outline" id="outside">'+icon('network',17)+'Inspect links</button></div></div>';
   el.outside=crosses
  }
  if(!g.data.archived&&isRoot)html+='<div class="section"><button class="contents" data-stat="Packages">'+icon('box')+'<span>Packages and libraries</span><small>'+g.packages.length+'</small>'+icon('right',14)+'</button></div>'
 }else{
  let links=g.connections(n.id).filter(allow);
  html+='<div class="section"><div class="between"><h3>Connections <span class="counter">'+links.length+'</span></h3><button class="textBtn" id="filterConn">Filters</button></div>';
  if(!links.length)html+='<p class="teaser">No indexed connections match the current filters.</p>';
  for(let out of [true,false]){
   const subset=links.filter(e=>(e.s===n.id)===out).sort((a,b)=>a.k.localeCompare(b.k));
   if(!subset.length)continue;
   html+='<div class="groupTitle">'+(out?'Outgoing':'Incoming')+' · '+subset.length+'</div>';
   for(let e of subset){
    let dest=other(e,n.id);
    html+='<div class="connbox"><button class="conn" data-open="'+attr(dest.id)+'">'+glyph(dest)+'<span title="'+attr(dest.name)+'">'+esc(dest.name)+'<small>'+esc(e.k)+' · '+esc(dest.type)+'</small></span>'+icon('right',15)+'</button>'+evidence(e)+'</div>'
   }
  }
  html+='</div>'
 }
 el.innerHTML=html;el.scrollTop=0;
 $('hide').onclick=()=>panel(false);
 if($('outside'))$('outside').onclick=()=>inspectEdge({es:el.outside,why:n.name+' · incoming and outgoing links'});
 if($('filterConn'))$('filterConn').onclick=()=>{if(small())panel(false);filters()};
 if(tracePath){$('editTrace').onclick=()=>traceDialog();$('endTrace').onclick=()=>pick(selected,true)}
}
function tree(){
 const container=$('list'),scroll=container.scrollTop;
 let html='';
 function row(n,depth){
  const kids=n.id==='@pkg'?g.packages:sorted(g.children(n.id));
  const isOpen=opened.has(n.id),has=kids.length>0;
  let visible=kids.filter(child=>{
    if(n.id==='@pkg')return true;
    let e=(g.out.get(n.id)||[]).find(e=>e.t===child.id&&['Defines','Exposes','Contains'].includes(e.k));
    return !e||allow(e)
  });
  html+='<div class="treeRow '+(selected===n.id?'active':'')+'" style="padding-left:'+Math.min(depth*(small()?12:20),140)+'px">'+(has?'<button class="icon" aria-label="'+(isOpen?'Collapse ':'Expand ')+attr(n.name)+'" aria-expanded="'+isOpen+'" data-fold="'+attr(n.id)+'">'+icon(isOpen?'down':'right',15)+'</button>':'<span style="width:23px"></span>')+'<button class="text" '+(n.id==='@pkg'?'data-fold':'data-pick')+'="'+attr(n.id)+'">'+glyph(n)+'<span>'+esc(n.name)+'</span></button><small>'+esc(n.type)+(n.line?' · L'+n.line:'')+'</small></div>';
  if(isOpen&&has&&!visible.length)html+='<p class="teaser" style="padding:14px 20px">Children hidden by filters. <button class="textBtn" data-clear>Reset filters</button></p>';
  if(isOpen)for(const c of visible)row(c,depth+1)
 }
 row(g.root,0);if(g.packages.length)row({id:'@pkg',name:'Packages and libraries',path:'',type:'Package'},0);
 container.innerHTML=html;container.scrollTop=scroll
}
let tx=0,ty=0,z=1,positions=new Map(),graphEdges=[],W,H,unit,topY,usableH;
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
function transform(){
 $('world').style.transform='translate('+tx+'px,'+ty+'px) scale('+z+')';$('scale').textContent=Math.round(z*100)+'%';
 $('map').style.backgroundPosition=(tx%20)+'px '+(ty%20)+'px'
}
function zoom(factor,x=W/2,y=H/2){
 let newZ=clamp(z*factor,.25,4);
 tx=x-(x-tx)*newZ/z;ty=y-(y-ty)*newZ/z;z=newZ;transform()
}
function put(n,x,y,size,cls='',opt={}){
 positions.set(n.id,{n,x,y,size,cls,...opt});
}
function link(s,t,color,opts={}){graphEdges.push({s,t,color,...opts})}
// Radial file tree. Each leaf reserves an angular slot. Shorter branches
// extend to the same perimeter as deep ones, so no files hide behind folders.
function layoutWhole(){
 const dirOrder=g.data.archived?['src','decisions','public','tests','scripts','docs']:['backend','shared','frontend','scripts','docs','sample_project','brag-output'];
 const branches=sorted(g.children(root)).sort((a,b)=>{
   const key=n=>n.type==='Directory'?dirOrder.indexOf(n.name):100;
   return key(a)-key(b)
 });
 const radiusX=W*.437,radiusY=usableH*.456, cx=W/2,cy=topY+usableH*.497;
 let u=clamp(Math.min(radiusX/430,radiusY/290),.45,1.3);
 const width=n=>n.type==='Directory'?Math.max(n.count,5)+2:1;
 const total=branches.reduce((s,n)=>s+width(n),0);
 let start=-Math.PI*.78-width(branches[0])/total*Math.PI;
 put(g.root,cx,cy,clamp(98*u,53,118),'hub');
 let ids=new Set(g.files.map(n=>n.id));
 const loc=(angle,r)=>[cx+Math.cos(angle)*radiusX*r,cy+Math.sin(angle)*radiusY*r];
 const reserve=n=>n.type==='Directory'?n.count:1;
 function depth(n){
   if(n.type!=='Directory')return 0;
   return 1+Math.max(0,...g.children(n.id).map(depth))
 }
 function branch(n,parent,lo,hi,d,rPrev){
   let folder=n.type==='Directory',angle=(lo+hi)/2;
   let radius=!folder?1:d===1?(n.name==='scripts'?.55:n.name==='docs'?.45:.397):rPrev+(1-rPrev)/(depth(n)+1);
   const [x,y]=loc(angle,radius);
   let diameter=(folder?(d===1?clamp(32+Math.sqrt(n.count)*2.4,34,52):clamp(14+Math.sqrt(n.count)*2,15,26)):10.8)*u;
   let cls=folder&&d===1?'cluster fileBranch'+(n.name==='brag-output'?' above':''):folder?'mini inside':'mini leaf';
   put(n,x,y,diameter,cls,{max:Math.max(85,130*u),sub:plural(n.count,'file')});
   if(allow({k:'Contains'}))link(parent,n.id,hue(n),{alpha:d===1?.67:.45,width:d===1?1.9:1.15,curve:d===1?5*u:0,why:'Contains · '+n.name});
   if(folder){
    let cursor=lo;
    let children=sorted(g.children(n.id));
    for(const child of children){
     let end=cursor+(hi-lo)*reserve(child)/Math.max(1,n.count);
     branch(child,n.id,cursor,end,d+1,radius);
     cursor=end
    }
   }
 }
 for(let n of branches){
   const delta=width(n)/total*Math.PI*2,pad=n.type==='Directory'?Math.PI*1.6/total:0;
   branch(n,root,start+pad,start+delta-pad,1,0);
   start+=delta
 }
 // Show the selected file's links. Other dependencies stay folded.
 const buckets=new Map();
 if(extra&&ids.has(selected)){
  for(const e of g.data.edges){
    if(!allow(e)||['Contains','Defines','Exposes','Handles'].includes(e.k))continue;
    const s=by(e.s).path,t=by(e.t).path;
    if((s!==selected&&t!==selected)||!ids.has(s)||!ids.has(t)||s===t)continue;
    const k=s+'|'+t+'|'+!!e.i;
    if(!buckets.has(k))buckets.set(k,{s,t,es:[]});buckets.get(k).es.push(e);
  }
  for(let {s,t,es} of buckets.values()){
    let inf=!!es[0].i;
    link(s,t,inf?'#dc932e':'#316deb',{es,alpha:.93,width:2.3,arrow:true,inf,curve:58*u,why:by(s).name+' → '+by(t).name})
  }
 }
}

function layoutRoot(){
 const ar=g.data.archived,portrait=W<540;
 let names=ar?['src','decisions','public','docs','tests','@files','scripts']:['backend','shared','frontend','docs','sample_project','@files','scripts','brag-output'];
 let coords=portrait?[[.24,.19],[.5,.054],[.76,.19],[.82,.47],[.74,.74],[.5,.905],[.25,.74],[.17,.47]]:[[.246,.212],[.5,.091],[.754,.212],[.837,.467],[.748,.739],[.5,.856],[.252,.739],[.163,.467]];
 if(ar){coords[6]=[.165,.61];coords[0]=[.225,.25]}
 const dirList=g.children(root).filter(n=>n.type==='Directory');
 const clusters=names.map(k=>k==='@files'?by(k):dirList.find(n=>n.name===k)).filter(Boolean);
 const cx=W*.5,cy=topY+usableH*.477;
 const hubsize=clamp(131*unit,portrait?81:99,146);
 put(g.root,cx,cy,hubsize,'hub');
 const structure=verified&&!disabled.has('Contains');
 if(!structure&&!extra){noLinks();return}
 const directoryOf=n=>clusters.find(c=>c.path&&n.path.startsWith(c.path+'/'))||by('@files');
 for(const [i,n] of clusters.entries()){
  const [u,v]=coords[i],x=u*W,y=topY+v*usableH;
  const r=clamp((49+5.3*Math.sqrt(n.count))*unit,portrait?37:45,92);
  put(n,x,y,r,'cluster',{max:W*(portrait?.31:.25)});
  if(structure)link(root,n.id,hue(n),{curve:[-20,9,21,15,-21,-9,22,-14][i]*unit,alpha:.62,width:1.9,why:n.id==='@files'?'Groups the files at repository root':'Contains · '+n.name});
  let kids=sorted(g.children(n.id));
  if(!structure||portrait&&W<335)continue;
  if(n.id==='@files'){
    const len=kids.length;
    for(let j=0;j<len;j++){
      let side=j%2?1:-1,k=Math.floor(j/2);
      let dx=side*(r*.5+(21+21*k)*unit),dy=((k%2?-15:13)+(k>1?4:0))*unit;
      if(ar)dx=side*(r*.5+(14+13*k)*unit);
      let kid=kids[j];put(kid,x+dx,y+dy,clamp((k%2?10:13)*unit,6,16),'mini');
      link(n.id,kid.id,hue(n),{curve:side*(k%2?-7:6),alpha:.45,why:'Tracked at repository root'})
    }
    continue
  }
  // Fan out real child entries away from each folder title.
  let ranges=[[-188,20],[-156,-24],[-200,9],[-111,67],[-52,200],[],[-20,225],[110,274]];
  let [lo,hi]=ranges[i];
  if(i===0)hi=ar?17:-8;
  if(i===2)lo=-172;if(i===3)hi=58;
  let count=kids.length;
  let occupant=[];
  for(let j=0;j<count;j++){
   let angle=(count===1?-62:lo+(hi-lo)*j/Math.max(1,count-1));
   if(i===4)angle=[-70,-44,-22,2,15,35,155,171,197][j%9];
   if(i===6)angle=ar?[138,168,195][j%3]:[14,154,203][j%3];
   if(i===7)angle=[158,193,236][j%3];
   const kid=kids[j],isDir=kid.type==='Directory';
   let sz=clamp((isDir?19:10+(j*17%5))*unit,portrait?5:8,21);
   let rad=angle*Math.PI/180;
   let reach=(r/2+(count>7?[51,30,70,41,63,35,68,46,70,36,60,30,55][j%13]:30+((j*43+17)%33))*unit);
   if(i===1)reach=r/2+24*unit;
   if(ar&&i===0&&j>=13)reach=r/2+(j===13?41:79)*unit;
   if(portrait&&i===4&&j===5)angle=48;
   let dx=Math.cos(rad)*reach,dy=Math.sin(rad)*reach;
   if(i===0||i===2)dy*=.87;
   if(portrait){dx*=.82;dy*=1.15}
   if(i===1)dy*=.85; if(i===4&&j===5){dx+=12*unit;dy+=8*unit}
   let px=clamp(x+dx,16,W-16),py=clamp(y+dy,70,H-68);
   if(py>y+r/2&&py<y+r/2+49&&Math.abs(px-x)<68*unit)px=x+Math.sign(dx||1)*72*unit;
   for(let attempt=0;attempt<8&&occupant.some(([x0,y0])=>Math.hypot(x0-px,y0-py)<sz+4);attempt++){
     px=clamp(px+Math.cos(rad)*7,12,W-12);py=clamp(py+Math.sin(rad)*7,68,H-67);
   }
   occupant.push([px,py]);
   put(kid,px,py,sz,'mini');
   link(n.id,kid.id,hue(n),{alpha:.43,curve:(j%2?9:-9)*unit,width:1.25,why:'Contains · '+kid.name})
  }
 }
 if(extra||!structure){
  let buckets=new Map();
  for(const e of g.data.edges){
    if(!allow(e)||['Contains','Defines','Exposes','Handles'].includes(e.k))continue;
    let s=by(e.s),t=by(e.t);
    if(s.type==='Package'||t.type==='Package')continue;
    let l=directoryOf(s),r=directoryOf(t);
    if(l.id===r.id)continue;
    let key=[l.id,r.id].sort().join('>')+String(!!e.i);
    if(!buckets.has(key))buckets.set(key,{s:l.id,t:r.id,es:[]});
    buckets.get(key).es.push(e)
  }
  for(let item of buckets.values()){
   let {s,t,es}=item,inf=es[0].i;
   let curve=0;
   if(s==='frontend'&&t==='backend')curve=-49*unit;
   else if([s,t].includes('scripts')&&[s,t].includes('backend'))curve=(s==='backend'?-1:1)*(inf?154:105)*unit;
   else if(ar&&s==='tests')curve=202*unit;
   else if(s==='@files'&&t==='backend')curve=-148*unit;
   else if(s==='scripts'&&t==='shared')curve=-72*unit;
   else curve=-28*unit;
   link(s,t,inf?'#d4973e':'#8599b8',{curve,alpha:structure?(inf?.70:.45):.95,width:structure?1.35:2.2,inf,es,why:by(s).name+' / '+by(t).name+' · '+plural(es.length,'link')})
  }
  if(!structure&&!buckets.size)noLinks()
 }
}
function noLinks(){
 $('empty').hidden=false;$('empty').className='float';$('empty').innerHTML='No visible connections. <button data-clear>Reset filters</button>'
}
function layoutFocus(){
 let n=by(center),isDir=['Directory','Group'].includes(n.type);
 let rel=g.connections(center).filter(allow);
 if(isDir){
   rel=rel.filter(e=>e.s===center||center==='@files');
   rel.sort((a,b)=>(by(b.t).type==='Directory')-(by(a.t).type==='Directory')||by(a.t).name.localeCompare(by(b.t).name))
 }else{
   let order=['Imports','Requests','Exposes','Handles','Calls','Requires','References','Defines','Contains'];
   rel.sort((a,b)=>order.indexOf(a.k)-order.indexOf(b.k))
 }
 let unique=new Map();
 for(let e of rel){
   let id=other(e,center).id;
   if(!unique.has(id))unique.set(id,[]);
   unique.get(id).push(e)
 }
 let all=[...unique.entries()];
 let max=W<500?6:W<750||usableH<450?8:W<1100?12:14;
 const pages=Math.ceil(all.length/max);page=clamp(page,0,Math.max(pages-1,0));
 if(pages>1){
   $('pagetools').innerHTML='<div class="float"><button id="prev" aria-label="Previous group" '+(page===0?'disabled':'')+'>'+icon('left',16)+'</button>'+(page*max+1)+'–'+Math.min(all.length,(page+1)*max)+' of '+all.length+'<button id="next" aria-label="Next group" '+(page+1===pages?'disabled':'')+'>'+icon('right',16)+'</button></div>';
   $('prev').onclick=()=>{page--;resetCamera();graph()};$('next').onclick=()=>{page++;resetCamera();graph()}
 }
 const visible=all.slice(page*max,(page+1)*max);
 const cx=W/2,cy=topY+usableH*.44;
 put(n,cx,cy,clamp(90*unit,52,105),'focus',{max:W*.36});
 if(!all.length)noLinks();
 const count=visible.length;
 const tall=W<550;
 let rx=W*(tall?.325:.356),ry=usableH*(pages>1?.343:.366);
 let maxLabel=Math.min(W/(tall?3.3:count>=12?6.85:4.8),190);
 if(count<=4)maxLabel=Math.min(W*.31,210);
 for(let j=0;j<count;j++){
   let [id,es]=visible[j],kid=by(id);
   let angle=j*Math.PI*2/count-Math.PI/2+(count%2===0&&count>=4?Math.PI/count:count===2?Math.PI/2:0);
   let x=cx+rx*Math.cos(angle),y=cy+ry*Math.sin(angle);
   if(count===1){x=tall?cx:W*.79;y=tall?cy-ry*.75:cy}
   if(count>8&&Math.abs(Math.cos(angle))<.92&&Math.abs(Math.cos(angle))>.6){x+=Math.sign(x-cx)*.018*W}
   const e=es[0],out=e.s===center||center==='@files';
   const lineColor=e.i?'#cf9238':isDir?hue(n):hue(kid);
   let name=kid.name;
   if(kid.type==='API route')name=name.split(' ')[0]+' …/'+name.split('/').pop();
   let sub=kid.count?plural(kid.count,'file'):isDir?kid.type:(out?'':'← ')+e.k;
   put(kid,x,y,clamp((kid.type==='Directory'?60:49)*unit,32,66),'child',{max:maxLabel,sub,name});
   link(out?center:id,out?id:center,lineColor,{es,alpha:.72,width:1.7,inf:e.i,curve:(j%2?-12:12)*unit,arrow:!isDir,why:by(e.s).name+' · '+e.k+' · '+kidTitle(by(e.t))})
 }
 if(extra&&count>1){
  let seen=new Set();
  for(let [id] of visible){
   for(let e of g.out.get(id)||[]){
    if(!allow(e)||!positions.has(e.t)||e.t===center||e.k==='Contains'||seen.has(id+'|'+e.t))continue;
    seen.add(id+'|'+e.t);
    link(id,e.t,e.i?'#cc9036':'#6c87b4',{width:1.45,inf:e.i,curve:45*unit,alpha:.42,arrow:true,es:[e],why:by(e.s).name+' · '+e.k+' · '+by(e.t).name})
   }
  }
 }
}
function kidTitle(n){return n.qual||n.name}
function layoutTrace(){
 const ids=tracePath.nodes,count=ids.length;
 const cols=Math.max(1,Math.min(Math.floor(W/177),count));
 const rows=Math.ceil(count/cols),rowH=Math.max(125,Math.min(190,usableH/rows));
 const stepX=Math.min(W/cols,255),offset=(W-stepX*cols)/2;
 for(let i=0;i<count;i++){
  let row=Math.floor(i/cols),j=i%cols;
  let x=offset+(row%2?cols-1-j:j)*stepX+stepX/2,y=topY+Math.max(0,(usableH-rows*rowH)/2)+row*rowH+rowH*.36;
  let n=by(ids[i]);
  put(n,x,y,clamp(61*unit,45,70),'stepOrb',{max:stepX-8,name:n.type==='API route'?n.name.split(' ')[0]+' …/'+n.name.split('/').pop():n.name,sub:n.type});
  if(i){
   let e=tracePath.edges[i-1],inf=!!e.i;
   link(ids[i-1],n.id,inf?'#cc8f2d':'#4d81e0',{arrow:true,width:2,inf,alpha:.92,curve:0,es:[e],why:e.k+(e.s!==ids[i-1]?' (reverse)':'')+' · '+e.why,label:j?(e.s===ids[i-1]?e.k:e.k==='Defines'?'Defined in':e.k==='Exposes'?'Exposed by':e.k==='Imports'?'Imported by':e.k+' (rev.)'):null});
  }
 }
 if(rows*rowH>usableH&&z===1){zoom(Math.max(.3,usableH/(rows*rowH)),W/2,topY)}
}
function renderEdge(e,idx){
 let a=positions.get(e.s),b=positions.get(e.t);
 if(!a||!b)return '';
 let {x,y}=a,dx=b.x-x,dy=b.y-y,len=Math.hypot(dx,dy)||1,c=e.curve||0;
 let mx=x+dx/2-dy/len*c,my=y+dy/2+dx/len*c;
 let d=Math.hypot(b.x-mx,b.y-my)||1,r=e.arrow?b.size/2+6:0;
 let ex=b.x-(b.x-mx)/d*r,ey=b.y-(b.y-my)/d*r;
 const path='M'+x+' '+y+' Q'+mx+' '+my+' '+ex+' '+ey;
 let str='<path data-edge="'+idx+'" stroke="'+e.color+'" stroke-width="'+(e.width||1.5)+'" opacity="'+e.alpha+'" '+(e.inf?'stroke-dasharray="5 5" ':'')+'d="'+path+'" />';
 if(e.arrow){
  let angle=Math.atan2(ey-my,ex-mx)*180/Math.PI;
  str+='<polygon points="0,0 -8,-4 -8,4" transform="translate('+ex+' '+ey+') rotate('+angle+')" fill="'+e.color+'"/>'
 }
 if(e.label)str+='<text x="'+mx+'" y="'+(my-13)+'" text-anchor="middle" fill="var(--muted)" font-size="12">'+esc(e.label)+'</text>';
 return str
}
function renderBubble(v){
 const {n,x,y,cls,size}=v,isMini=cls.startsWith('mini'),hub=cls==='hub',focus=cls==='focus',main=cls.startsWith('cluster');
 const fs=hub?size*.117:whole?clamp(13*unit,10,14):clamp((main?16:14.5)*Math.sqrt(unit),W<550?11.5:13,17);
 const icoSize=hub?size*.27:isMini?size*.62:size*.47;
 const canOpen=!whole&&!hub&&!focus&&!isMini&&!tracePath&&(n.count||g.connections(n.id).length>1);
 const label=esc(n.name),id=attr(n.id);
 let out='<div class="bubble '+cls+(n.id===selected?' picked':'')+'" data-node="'+id+'" style="--c:'+hue(n)+';--size:'+size+'px;--fs:'+fs+'px;--max:'+(v.max||180)+'px;left:'+x+'px;top:'+y+'px">';
 out+='<button class="orb" aria-label="'+attr(n.type)+' '+label+'" data-pick="'+id+'">'+(!isMini||n.type==='Directory'?icon(ico(n),icoSize,'',n.type==='Directory'):'')+(hub?'<strong>'+label+'</strong>':'')+'</button>';
 if(canOpen)out+='<button class="badge" data-open="'+id+'" aria-label="Expand '+label+'">'+icon('plus',14)+'</button>';
 if(!isMini&&!hub&&(!whole||W>580))out+='<button class="nlabel" data-pick="'+id+'" tabindex="-1"><b>'+esc(v.name||n.name)+'</b><small>'+esc(v.sub||(n.count?plural(n.count,'file'):n.type))+'</small></button>';
 return out+'</div>'
}
function graph(){
 W=$('work').clientWidth;H=$('work').clientHeight;
 positions=new Map();graphEdges=[];
 let overview=center===root&&!tracePath;
 topY=overview?72:109;usableH=Math.max(220,H-topY-65);
 unit=clamp(Math.min(W/970,usableH/562),W<540?.55:.68,1.13);
 $('pagetools').innerHTML='';$('crumbs').innerHTML='';$('empty').hidden=$('hover').hidden=true;
 if(whole)layoutWhole();else if(overview)layoutRoot();
 else if(tracePath){
   $('crumbs').innerHTML='<button class="float" data-exit>'+icon('close',14)+'Exit trace</button><button class="float" data-edit>'+icon('route',16)+plural(tracePath.edges.length,'step')+' · Edit path</button>';
   layoutTrace()
 }else{
   let trail=g.chain(center);if(trail[0]!==g.root)trail.unshift(g.root);
   $('crumbs').innerHTML='<div class="float path">'+trail.map((n,i)=>'<button data-open="'+attr(n.id)+'">'+(i===0?icon('repo',16):esc(n.name))+'</button>').join(icon('right',13))+'</div>';
   $('crumbs').scrollLeft=10000;
   layoutFocus()
 }
 $('links').innerHTML=graphEdges.map(renderEdge).join('');
 $('bubbles').innerHTML=[...positions.values()].map(renderBubble).join('');
}
function pop(anchor,html,up=false){
 if(popAnchor===anchor){closePop();return false}
 closePop();let box=$('pop'),r=anchor.getBoundingClientRect();
 popAnchor=anchor;anchor.setAttribute('aria-expanded','true');
 box.innerHTML=html;box.hidden=false;
 box.style.left=clamp(r.left,12,innerWidth-box.offsetWidth-12)+'px';
 box.style.top=clamp(up?r.top-box.offsetHeight-10:r.bottom+10,10,innerHeight-box.offsetHeight-10)+'px';
 return true
}
function snapshot(){
 const link=ext(source(g.root),'Open on GitHub '+icon('external',14));
 pop($('snapshot'),'<h3>Repository snapshot</h3><p>'+esc(g.data.repository)+'</p><p>main · '+esc(g.data.sha.slice(0,7))+' · '+plural(g.files.length,'file')+'</p><p>This snapshot stays fixed until the index is regenerated.</p><p>'+link+'</p>');
}
function filters(){
 const check=(k,label,v,suffix='')=>'<label><input data-filter="'+k+'" type="checkbox" '+(v?'checked':'')+'>'+label+'<span class="spacer"></span>'+suffix+'</label>';
 let html='<div class="between"><h3>Relationships</h3><button data-clear class="textBtn">Reset</button></div>';
 for(const [k,values] of Object.entries(groups)){
   const count=g.data.edges.filter(e=>values.includes(e.k)).length;
   if(count)html+=check(k,k,!disabled.has(values[0]),'<small class="counter">'+count+'</small>')
 }
 html+='<hr><h3>Evidence</h3>'+check('verified','Verified',verified,'<i class="line"></i>')+check('inferred','Inferred',inferred,'<i class="line dashed"></i>');
 if(view==='graph')html+='<hr>'+check('extra','Cross-links',extra);
 if(!pop($('filters'),html))return;
 for(const cb of $('pop').querySelectorAll('input'))cb.onchange=()=>{
  let k=cb.dataset.filter;
  if(k==='verified')verified=cb.checked;
  else if(k==='inferred')inferred=cb.checked;
  else if(k==='extra')extra=cb.checked;
  else for(const v of groups[k]){
    if(cb.checked)disabled.delete(v);
    else disabled.add(v);
  }
  page=0;
  if(tracePath){
    const result=g.trace(traceConfig.a,traceConfig.b,allow,traceConfig.mode);
    if(result.error){tracePath=null;center=selected;say('No matching path. Trace closed.')}else tracePath=result;
  }
  paint(true)
 }
}
function legend(){
 pop($('legend'),'<h3>Map legend</h3>'+[['repo','Repository'],['folder','Directory'],['file','File'],['code','Module or symbol'],['route','API route'],['box','Package'],['plus','Expand or focus']].map(([i,l])=>'<div class="key">'+icon(i,17,'var(--blue)')+l+'</div>').join('')+'<hr><div class="key"><i class="line"></i> Verified</div><div class="key"><i class="line dashed"></i> Inferred</div><p>Colors follow top-level folders. Each small bubble is a real child entry. Cross-links summarize dependencies between groups.</p><p>'+(g.data.archived?'Verified here means recorded structure in the saved map. Original sources are unavailable.':'Verified links come from explicit source declarations or the Git tree. Dashed links depend on static matching, configuration or call resolution.')+'</p>',true)
}
const modal=$('modal');
function dialog(title,content){
 closePop();modal.innerHTML=heading(title,'cancel')+'<div class="inner">'+content+'</div>';
 if(!modal.open)modal.showModal();$('cancel').onclick=()=>modal.close();modal.scrollTop=0
}
function help(){
 dialog('Explorer guide','<p>Explore a fixed snapshot of <b>'+esc(g.root.name)+'</b> at '+esc(g.data.sha.slice(0,7))+'. Use the branch menu to check the source revision.</p>'+
 '<h3>Navigate</h3><p>Select a bubble to inspect its purpose and connections. Double-click it or press its plus to expand. The breadcrumb returns to parent folders. All files shows every tracked file on the outer ring. Select one to highlight its connections. Tree lists every indexed entry.</p>'+
 '<h3>Inspect evidence</h3><p>Solid links reflect explicit relationships in the indexed source. Dashed links indicate inferred matches, including configurable plugins and HTTP calls. Open the evidence under a connection for details.</p>'+
 '<h3>Trace a path</h3><p>Choose two endpoints and a direction. A folder stands for the files it contains. Paths use the active filters and exclude shared directory membership. A path is static evidence of a connection, not a runtime execution log.</p>'+
 '<h3>Controls</h3><p>Drag to pan, pinch or scroll to zoom, and use Fit to recenter. Press <b>/</b> or <b>⌘ / Ctrl K</b> to search, <b>F</b> to fit, <b>+</b> or <b>−</b> to zoom, and <b>Esc</b> to return.</p>'+
 '<button class="primary" id="got">Got it</button>');
 $('got').onclick=()=>modal.close()
}
function result(n,i){
 return '<button class="result" data-idx="'+i+'" data-id="'+attr(n.id)+'">'+glyph(n,20)+'<span><b>'+esc(n.name)+'</b><small>'+esc((n.service?n.service+' · ':'')+(n.path||'Repository')+(n.line?':'+n.line:''))+'</small></span><span class="badgeText">'+esc(n.type)+'</span></button>'
}
function searchDialog(initial='All'){
 let filter=initial;
 const tabs={All:'',Files:'Files',Directories:'Directory',Modules:'Module',...(g.data.archived?{Functions:'Function'}:{'API routes':'API route',Packages:'Package'})};
 dialog('Search repository','<div class="field">'+icon('search',20)+'<input id="query" autocomplete="off" aria-label="Search repository entries" placeholder="Search by name, path or symbol…"></div><div id="tabs" class="tabs"></div><div class="results" id="results"></div>');
 let input=$('query'),results=$('results'),active=0,matches=[];
 function show(){
  $('tabs').innerHTML=Object.keys(tabs).map(k=>'<button data-tab="'+k+'" class="'+(k===filter?'active':'')+'">'+k+'</button>').join('');
  $('tabs').querySelectorAll('button').forEach(b=>b.onclick=()=>{filter=b.dataset.tab;show();input.focus()});
  active=0;
  matches=input.value.trim()||filter!=='All'?g.search(input.value,tabs[filter],1800):[...sorted(g.children(root)),...g.routes.slice(0,5)];
  results.innerHTML=matches.map(result).join('')||'<p>No results. Try a different name or file path.</p>';
  results.scrollTop=0;highlightActive()
 }
 function highlightActive(){
  results.querySelector('.active')?.classList.remove('active');
  let btn=results.children[active];if(!matches.length)return;
  btn?.classList.add('active');btn?.scrollIntoView({block:'nearest'})
 }
 function choose(id){if(!id)return;modal.close();reveal(id)}
 results.onclick=e=>choose(e.target.closest('button')?.dataset.id);
 input.oninput=show;
 input.onkeydown=e=>{
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   e.preventDefault();active=clamp(active+(e.key==='ArrowDown'?1:-1),0,matches.length-1);highlightActive()
  }
  if(e.key==='Enter'){e.preventDefault();choose(matches[active]?.id)}
 };
 show();input.focus()
}
const dirNames={forward:'Downstream',reverse:'Upstream',either:'Both directions'};
function traceDialog(start){
 const sample=g.data.archived?['','']:['frontend/src/pages/GraphExplorer.tsx','backend/app/graph/queries.py'];
 const initial=start||(!tracePath&&selected!==root?selected:null);
 let a=initial||traceConfig.a||sample[0],b=initial?'':traceConfig.b??sample[1],mode=traceConfig.mode||'forward';
 const field=(k,title)=>'<label class="fieldLabel" for="'+k+'">'+title+'</label><div class="field">'+icon('search',17)+'<input autocomplete="off" id="'+k+'" placeholder="Choose a file, directory or route"></div><div class="results" id="'+k+'List" hidden></div>';
 dialog('Trace path','<p>Find the shortest dependency path between two components. Directory endpoints include their files.</p>'+
 '<div class="tracefields">'+field('from','From')+field('to','To')+'<button id="swap" class="icon" title="Swap endpoints" aria-label="Swap endpoints">'+icon('swap',15)+'</button></div>'+
 '<span class="fieldLabel">Direction</span><div class="choices" id="directions"></div><div class="between" style="margin-top:12px"><span class="teaser">Uses active relationship and evidence filters.</span><button class="textBtn" id="example">'+(g.data.archived?'Reset filters':'Try example')+'</button></div><p id="traceError"></p><button id="runTrace" class="primary">'+icon('route')+'Find path</button>');
 function label(id){let n=by(id);if(!n)return '';return n.line?n.name+' · '+n.path+':'+n.line:n.path||n.name}
 function resetFields(){$('from').value=label(a);$('to').value=label(b);$('fromList').hidden=$('toList').hidden=true;$('traceError').textContent=''}
 function directions(){
  $('directions').innerHTML=Object.entries(dirNames).map(([k,l])=>'<button class="'+(mode===k?'active':'')+'" data-dir="'+k+'">'+l+'</button>').join('');
  $('directions').querySelectorAll('button').forEach(b=>b.onclick=()=>{mode=b.dataset.dir;directions()})
 }
 for(let k of ['from','to']){
  let input=$(k),el=$(k+'List'),active=0,list=[];
  function choose(id){
    if(!id)return;
    if(k==='from')a=id;else b=id;
    input.value=label(id);el.hidden=true;input.blur();$('traceError').textContent=''
  }
  function suggest(q){
    $('fromList').hidden=$('toList').hidden=true;
    list=g.search(q,'',120).filter(n=>n.id!==root).slice(0,30);active=0;
    el.innerHTML=list.map(result).join('')||'<p>No matches</p>';el.hidden=false;el.scrollTop=0;el.querySelector('button')?.classList.add('active')
  }
  input.onfocus=()=>{input.select();suggest(input.value===label(k==='from'?a:b)?'':input.value)};
  input.oninput=()=>{if(k==='from')a='';else b='';suggest(input.value)};
  el.onmousedown=e=>e.preventDefault();
  el.onclick=e=>choose(e.target.closest('button')?.dataset.id);
  input.onkeydown=e=>{
    if(e.key==='Enter'&&!el.hidden){e.preventDefault();choose(list[active]?.id)}
    if(['ArrowDown','ArrowUp'].includes(e.key)&&list.length){
     e.preventDefault();active=clamp(active+(e.key==='ArrowDown'?1:-1),0,list.length-1);
     el.querySelector('.active')?.classList.remove('active');el.children[active].classList.add('active');el.children[active].scrollIntoView({block:'nearest'})
    }
  };
 }
 $('swap').onclick=()=>{[b,a]=[a,b];resetFields()};
 $('example').onclick=()=>{clearFilters();if(!g.data.archived){[a,b]=sample;mode='forward';directions();resetFields()}else $('traceError').textContent='Filters reset.';paint()};
 $('runTrace').onclick=()=>{
  for(let k of ['from','to']){
   if(!(k==='from'?a:b)){
     let q=$(k).value.trim(),id=q&&g.search(q,'',1)[0]?.id;
     if(k==='from')a=id;else b=id;
   }
  }
  if(!a||!b||a===b){$('traceError').textContent='Select two different components.';return}
  let route=g.trace(a,b,allow,mode);
  if(route.error){$('traceError').textContent=route.error;return}
  whole=false;tracePath=route;traceConfig={a,b,mode};center=selected=route.nodes[0];view='graph';modal.close();panel(!small());paint(true)
 };
 resetFields();directions()
}
function tooltip(evt){
 if(points.size||modal.open||popAnchor)return;
 const b=evt.target.closest('.bubble'),edgeEl=evt.target.closest('[data-edge]');
 let tip=$('hover');
 if(!b&&!edgeEl){tip.hidden=true;return}
 let html='';
 if(b){
  let n=by(b.dataset.node);
  html='<b>'+esc(n.name)+'</b><small>'+esc(n.type)+' · '+esc(n.path||n.why)+'</small>';
  if(n.type==='API route')html+='<small>'+esc(n.service)+'</small>';
  if(!tracePath&&n.id!==center)html+='<small>Double-click to '+(n.count?'expand':'focus')+'</small>'
 }else{
  let e=graphEdges[+edgeEl.dataset.edge];
  html='<b>'+esc(e.why)+'</b><small>'+(e.inf?'Inferred':'Verified')+(e.es?' · Select to inspect':'')+'</small>'
 }
 tip.innerHTML=html;tip.hidden=false;
 let rect=$('work').getBoundingClientRect(),x=evt.clientX-rect.left+15,y=evt.clientY-rect.top+15;
 tip.style.left=clamp(x,6,W-tip.offsetWidth-8)+'px';tip.style.top=clamp(y,6,H-tip.offsetHeight-8)+'px'
}
function inspectEdge(edge){
 if(!edge?.es)return;
 dialog('Relationship evidence','<p>'+esc(edge.why)+'</p><div id="edgeRows">'+edge.es.map(e=>'<div class="connbox"><button class="conn" data-jump="'+attr(e.s)+'">'+glyph(by(e.s))+'<span>'+esc(by(e.s).name)+'<small>'+e.k+' · '+esc(by(e.t).name)+'</small></span>'+icon('right',15)+'</button>'+evidence(e)+'</div>').join('')+'</div>');
 $('edgeRows').onclick=ev=>{let btn=ev.target.closest('[data-jump]');if(btn){modal.close();pick(btn.dataset.jump,true)}}
}
let points=new Map(),dragged=false,previousDistance=0;
const map=$('map');
map.addEventListener('wheel',e=>{
 e.preventDefault();let r=map.getBoundingClientRect();zoom(Math.exp(-clamp(e.deltaY,-200,200)*.0019),e.clientX-r.left,e.clientY-r.top);$('hover').hidden=true
},{passive:false});
function distance(){let [a,b]=points.values();return Math.hypot(a.x-b.x,a.y-b.y)}
map.onpointerdown=e=>{
 if(e.button!==0)return;
 if(!points.size)dragged=false;
 points.set(e.pointerId,{x:e.clientX,y:e.clientY,startX:e.clientX,startY:e.clientY});
 if(points.size===2){previousDistance=distance();dragged=true}
};
map.onpointermove=e=>{
 let p=points.get(e.pointerId);if(!p){if(e.pointerType==='mouse')tooltip(e);return}
 let dx=e.clientX-p.x,dy=e.clientY-p.y;
 if(!dragged&&Math.hypot(e.clientX-p.startX,e.clientY-p.startY)<5)return;
 dragged=true;map.classList.add('grabbing');map.setPointerCapture(e.pointerId);$('hover').hidden=true;
 p.x=e.clientX;p.y=e.clientY;
 if(points.size===2){
  let dist=distance(),[a,b]=points.values(),r=map.getBoundingClientRect();
  zoom(dist/(previousDistance||dist),(a.x+b.x)/2-r.left,(a.y+b.y)/2-r.top);previousDistance=dist
 }else{tx+=dx;ty+=dy;transform()}
};
window.addEventListener('pointerup',endDrag);window.addEventListener('pointercancel',endDrag);
function endDrag(e){points.delete(e.pointerId);if(!points.size)map.classList.remove('grabbing')}
map.onpointerleave=()=>{$('hover').hidden=true};
map.onpointerover=e=>{
 const id=e.target.closest('[data-node]')?.dataset.node;
 if(!id||points.size)return;
 $('links').querySelectorAll('path').forEach(el=>{
  let edge=graphEdges[el.dataset.edge],active=edge.s===id||edge.t===id;
  el.classList.toggle('lit',active);el.classList.toggle('faint',!active)
 })
};
map.onpointerout=e=>{
 if(e.target.closest('[data-node]'))$('links').querySelectorAll('.faint,.lit').forEach(el=>el.classList.remove('lit','faint'))
};
map.ondblclick=e=>{
 let id=e.target.closest('[data-node]')?.dataset.node;
 if(id&&!dragged)pick(id,true)
};
document.addEventListener('click',e=>{
 if(map.contains(e.target)&&dragged&&e.detail!==0)return;
 if(!modal.contains(e.target)&&!$('pop').contains(e.target)&&!popAnchor?.contains(e.target)&&!e.target.closest('#filterConn'))closePop();
 let b=e.target.closest('button');
 if(e.target.dataset.edge!==undefined){inspectEdge(graphEdges[+e.target.dataset.edge]);return}
 if(!b)return;
 const d=b.dataset;
 if(d.open)pick(d.open,true);
 if(d.pick)pick(d.pick);
 if(d.stat)searchDialog(d.stat);
 if(d.fold){
   if(opened.has(d.fold))opened.delete(d.fold);
   else opened.add(d.fold);
   tree()
 }
 if(d.start)traceDialog(d.start);
 if(d.clear!==undefined){clearFilters();closePop();if(tracePath)tracePath=g.trace(traceConfig.a,traceConfig.b,allow,traceConfig.mode);paint(true)}
 if(d.exit!==undefined)pick(selected,true);
 if(d.edit!==undefined)traceDialog()
});
$('home').onclick=$('reset').onclick=home;
$('theme').onclick=()=>{
 const night=document.documentElement.classList.toggle('night');$('theme').innerHTML=icon(night?'sun':'moon',20);$('theme').title=night?'Light mode':'Dark mode';$('theme').setAttribute('aria-label',$('theme').title)
};
$('showpanel').onclick=()=>{document.body.classList.remove('focusmode');$('expand').innerHTML=icon('expand');panel(true)};
$('expand').onclick=()=>{
 let active=document.body.classList.toggle('focusmode');$('expand').innerHTML=icon(active?'shrink':'expand');$('expand').title=active?'Exit focus mode':'Focus mode'
};
$('help').onclick=help;$('filters').onclick=filters;$('legend').onclick=legend;$('snapshot').onclick=snapshot;
$('search').onclick=()=>searchDialog();$('trace').onclick=()=>traceDialog();
$('allfiles').onclick=()=>{
 whole=!whole;tracePath=null;selected=center=root;page=0;
 if(whole){verified=true;disabled.delete('Contains')}
 panel(!small());paint(true)
};
$('graphmode').onclick=()=>{
 if(view==='tree'){center=selected;view='graph';page=0;tracePath=null;paint(true)}
};
$('treemode').onclick=()=>{
 if(view==='tree')return;
 if(selected==='@files')selected=root;
 view='tree';tracePath=null;reveal(selected);if(small())panel(false)
};
$('less').onclick=()=>zoom(1/1.22);$('more').onclick=()=>zoom(1.22);
$('fit').onclick=$('scale').onclick=()=>{resetCamera();graph()};
modal.addEventListener('click',e=>{if(e.target===modal&&e.clientX>=0){const r=modal.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)modal.close()}});
document.addEventListener('keydown',e=>{
 if(modal.open)return;
 if((e.key.toLowerCase()==='k'&&(e.metaKey||e.ctrlKey))||e.key==='/'){e.preventDefault();searchDialog();return}
 if(e.key==='Escape'){
  if(popAnchor)closePop();
  else if(document.body.classList.contains('focusmode'))$('expand').click();
  else if(small()&&!document.body.classList.contains('hiddenPanel'))panel(false);
  else if(tracePath)pick(selected,true);
  else if(whole)$('allfiles').click();
  else if(center!==root)pick(g.parent.get(center)||root,true);
  else home()
 }
 if(e.ctrlKey||e.metaKey)return;
 if(view==='graph'){
  if(e.key==='+'||e.key==='=')zoom(1.22);
  if(e.key==='-')zoom(1/1.22);
  if(e.key.toLowerCase()==='f')$('fit').click();
  if(e.key.startsWith('Arrow')&&map.contains(document.activeElement)){
   e.preventDefault();tx+=({ArrowLeft:35,ArrowRight:-35}[e.key]||0);ty+=({ArrowUp:35,ArrowDown:-35}[e.key]||0);transform()
  }
 }
});
new ResizeObserver(()=>{if(g&&view==='graph'&&(W!==$('work').clientWidth||H!==$('work').clientHeight)){resetCamera();graph()}}).observe($('work'));
window.addEventListener('resize',()=>{closePop();if(small())panel(false)});
setData(current);
