'use strict';
class GraphIndex {
  constructor(data) {
    this.data=data;
    this.all=data.nodes;
    this.nodes=new Map(data.nodes.map(n=>[n.id,n]));
    this.byID=id=>this.nodes.get(id);
    this.parent=new Map();
    this.out=new Map();
    this.in=new Map();
    this.add=(map,id,x)=>{if(!map.has(id))map.set(id,[]);map.get(id).push(x)};
    for (const e of data.edges){
      this.add(this.out,e.s,e);
      this.add(this.in,e.t,e);
      if(['Contains','Defines','Exposes'].includes(e.k))this.parent.set(e.t,e.s);
    }
    this.dirs=this.all.filter(n=>n.type==='Directory');
    this.files=this.all.filter(n=>['File','Module'].includes(n.type));
    this.packages=this.all.filter(n=>n.type==='Package');
    this.routes=this.all.filter(n=>n.type==='API route');
    this.root=this.byID('@root');
    this.rootFiles=this.files.filter(n=>this.parent.get(n.id)==='@root');
    this.nodes.set('@files',{id:'@files',name:'Root files',type:'Group',path:'',why:'Files tracked directly at the repository root, grouped here for readability.'});
    for(const n of this.nodes.values()){
      n.search=[n.name,n.path,n.qual||'',n.service||'',n.type].join(' ').toLowerCase();
      n.count=n===this.root?this.files.length:n.id==='@files'?this.rootFiles.length:n.type==='Directory'?this.files.filter(f=>f.path.startsWith(n.path+'/')).length:0;
    }
  }
  chain(id){
    let items=[];
    while(id){items.unshift(this.byID(id));id=id==='@files'?'@root':this.parent.get(id)}
    return items;
  }
  children(id){
    if(id==='@files')return this.rootFiles;
    return (this.out.get(id)||[]).filter(e=>this.parent.get(e.t)===id&&['Contains','Defines','Exposes'].includes(e.k)).map(e=>this.byID(e.t));
  }
  connections(id){
    if(id==='@files')return (this.out.get('@root')||[]).filter(e=>this.rootFiles.some(n=>n.id===e.t));
    return [...(this.out.get(id)||[]),...(this.in.get(id)||[])];
  }
  search(input,type='',max=50){
    const q=input.toLowerCase().trim(), terms=q.split(/\s+/);
    return this.all.filter(n=>(!type||type===n.type||type==='Files'&&['File','Module'].includes(n.type))&&terms.every(t=>n.search.includes(t))).map(n=>{
      const a=n.name.toLowerCase(),b=n.path.toLowerCase();
      return [n,(a===q?0:b===q&&!n.line?1:a.startsWith(q)?2:a.includes(q)?3:b.endsWith(q)&&!n.line?4:5)+(n.line&&n.type!=='API route'?.2:0)]
    }).sort((a,b)=>a[1]-b[1]||a[0].name.localeCompare(b[0].name)).slice(0,max).map(v=>v[0]);
  }
  // Start and end folders represent their tracked files. Containment is
  // never a shortcut through the common root of unrelated components.
  endpoints(id){
    let n=this.byID(id);
    if(id==='@files')return this.rootFiles;
    if(n===this.root)return this.files;
    if(n.type==='Directory')return this.files.filter(f=>f.path.startsWith(n.path+'/'));
    return [n]
  }
  trace(a,b,allow=()=>true,mode='forward'){
    if(mode==='reverse'){const r=this.trace(b,a,allow,'forward');return r.error?r:{nodes:r.nodes.slice().reverse(),edges:r.edges.slice().reverse()}}
    if(a===b)return {nodes:[a],edges:[]};
    const dest=new Set(this.endpoints(b).map(n=>n.id));
    let start=this.endpoints(a).map(n=>n.id);
    if(start.some(id=>dest.has(id)))return {error:'These selections overlap. Choose two distinct files or components.'};
    let q=[...start],prev=new Map(start.map(id=>[id,null]));
    for(let i=0;i<q.length;i++){
      let u=q[i];
      if(dest.has(u)){
        let nodes=[u],edges=[];
        while(prev.get(u)){let [v,e]=prev.get(u);edges.unshift(e);nodes.unshift(v);u=v}
        return {nodes,edges}
      }
      for(let e of this.connections(u)){
        if(e.k==='Contains'||!allow(e))continue;
        let v=e.s===u?e.t:e.s;
        if(prev.has(v))continue;
        const forward=e.s===u;
        // A route or symbol can end a trace at its source module.
        const inOwner=dest.has(v)&&this.parent.get(u)===v;
        if(mode!=='either'&&!inOwner&&(mode==='forward')!==forward)continue;
        prev.set(v,[u,e]);q.push(v)
      }
    }
    return {error:'No path matches these filters. Try both directions, include inferred links or choose another target.'}
  }
}
if(typeof module!=='undefined')module.exports=GraphIndex;
