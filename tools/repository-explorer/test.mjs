import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import GraphIndex from '../../public/repository-explorer/graph.js';

const app = new URL('../../public/repository-explorer/', import.meta.url);
const data = readFileSync(new URL('current.js', app), 'utf8').trim();
assert.ok(data.startsWith('window.current=') && data.endsWith(';'));
const g = new GraphIndex(JSON.parse(data.slice('window.current='.length, -1)));

const client='frontend/src/pages/GraphExplorer.tsx',router='backend/app/api/routes.py',queries='backend/app/graph/queries.py';
{
  const index = g;
  test(index.data.sha.slice(0,7)+' — graph is internally consistent',()=>{
    const seen=new Set();
    assert.equal(index.nodes.size,index.all.length+1);
    for(const n of index.all){
      assert.ok(n.name&&n.why&&n.id);
      if(n.type!=='Package')assert.equal(index.chain(n.id)[0].id,'@root');
    }
    for(const e of index.data.edges){
      assert.ok(index.byID(e.s)&&index.byID(e.t));
      const tuple=JSON.stringify([e.s,e.t,e.k]);assert.ok(!seen.has(tuple));seen.add(tuple);
    }
    assert.equal(index.root.count,index.files.length)
  })
}
test('Main repository covers all Git tree entries',()=>{
 assert.equal(g.files.length,144);
 assert.equal(g.dirs.length,33);
 assert.equal(g.files.filter(n=>n.type==='Module').length,84);
 assert.equal(g.data.edges.filter(e=>e.k==='Contains').length,177);
 assert.equal(g.rootFiles.length,7);
 assert.equal(g.byID('backend').count,52);
 assert.equal(g.byID('frontend').count,32);
 assert.equal(g.byID('sample_project').count,24);
 assert.equal(g.packages.length,47);
 for(const n of g.files)assert.ok(g.chain(n.id).includes(g.root));
 assert.equal(g.children('backend').length,13);
 assert.ok(g.children('frontend/src/pages').some(n=>n.id===client));
});
test('All declared FastAPI routes have one owning source and handler',()=>{
 assert.equal(g.routes.length,31);
 assert.equal(g.routes.filter(n=>n.service==='Primary API').length,16);
 assert.equal(g.routes.filter(n=>n.service==='Standalone API').length,15);
 for(const route of g.routes){
  assert.ok(route.line>0);
  assert.equal(g.parent.get(route.id),route.path);
  assert.equal(g.out.get(route.id).filter(e=>e.k==='Handles'&&!e.i).length,1)
 }
 assert.ok(g.routes.some(n=>n.name==='POST /projects/upload'));
 assert.ok(g.routes.some(n=>n.name==='DELETE /projects/{project_id}'));
 assert.equal(g.out.get('frontend/src/api.ts').filter(e=>e.k==='Requests'&&e.i).length,15)
});
test('Search finds files, symbols, routes and external dependencies',()=>{
 assert.equal(g.search('graphexplorer.tsx')[0].id,client);
 assert.equal(g.search(queries)[0].id,queries);
 assert.ok(g.search('shortest_path','Function').some(n=>n.path===queries));
 assert.equal(g.search('GET /projects/{project_id}/graph','API route').length,2);
 assert.equal(g.search('react-force-graph-2d','Package')[0].id,'@npm/react-force-graph-2d');
 assert.equal(g.search('xx-absent-test-xx').length,0)
});
test('Static imports and dependency manifests resolve at exact source lines',()=>{
 assert.equal(g.trace(router,queries,e=>!e.i).edges[0].l,6);
 assert.equal(g.trace(client,'frontend/src/api.ts',e=>!e.i).edges[0].l,4);
 assert.equal(g.trace('backend/requirements.txt','@pypi/neo4j').edges[0].k,'Requires');
 assert.equal(g.trace('frontend/src/main.tsx','frontend/src/index.css').edges[0].k,'Imports');
 assert.equal(g.trace('frontend/index.html','frontend/src/main.tsx').edges[0].k,'References')
});
test('Trace respects direction, filters, inference and actual definitions',()=>{
 let r=g.trace(client,queries);
 assert.equal(r.edges.length,4);
 assert.equal(r.edges.filter(e=>e.i).length,2);
 assert.deepEqual(r.edges.map(e=>e.k),['Requests','Handles','Calls','Defines']);
 assert.equal(r.nodes[1],router+'@GET /projects/{project_id}/graph');
 assert.equal(g.byID(r.nodes[3]).name,'filter_graph');
 assert.deepEqual(g.trace(queries,client,()=>true,'reverse').nodes,r.nodes.slice().reverse());
 assert.ok(g.trace(queries,client).error);
 assert.ok(g.trace(client,queries,e=>!e.i).error);
 assert.ok(g.trace(client,queries,e=>e.k==='Imports').error);
 assert.deepEqual(g.trace('frontend','backend').edges.map(e=>e.k),['Requests','Exposes']);
 assert.ok(g.trace('frontend','frontend/src').error);
 assert.ok(g.trace('docs','frontend').error);
 assert.equal(g.trace(queries,router,()=>true,'either').edges.length,1)
});
test('The app sidebar opens a self-contained static explorer',()=>{
 const sidebar=readFileSync(new URL('../../src/components/layout/Sidebar.tsx',import.meta.url),'utf8');
 assert.ok(sidebar.includes('href="/repository-explorer/index.html"'));
 const html=readFileSync(new URL('index.html',app),'utf8');
 for(const [,path] of html.matchAll(/(?:src|href)="([^"]+)"/g)){
   assert.ok(existsSync(new URL(path,app)),path);
 }
 assert.ok(!html.includes('archive.js'));
});
test('The source snapshot and relationships have the expected totals',()=>{
 assert.equal(g.data.repository,'shrikantjathar2005/GraphTrace-AI');
 assert.equal(g.all.length,778);
 assert.equal(g.data.edges.length,1268);
 assert.equal(g.data.edges.filter(e=>e.i).length,201);
});
