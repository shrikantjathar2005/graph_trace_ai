"""Build the GraphTrace AI snapshot from Git objects or a staged Git tree. No repository code is executed."""
import argparse, ast, hashlib, json, posixpath, re, subprocess, sys
from collections import Counter
from pathlib import Path

cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('repo', type=Path, help='Local GraphTrace-AI checkout (read only)')
cli.add_argument('--manifest',type=Path,help='Alternate input: GitHub recursive tree metadata plus staged text files')
cli.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[2]/'public'/'repository-explorer')
args=cli.parse_args()
def git(*cmd):
    return subprocess.check_output(['git','-C',str(args.repo),*cmd])
if args.manifest:
    meta=json.loads(args.manifest.read_text())
else:
    sha=git('rev-parse','HEAD').decode().strip()
    tree=[]
    for item in git('ls-tree','-rtlz',sha).decode().split('\0'):
        if not item: continue
        header,path=item.split('\t',1)
        mode,typ,hash_,size=header.split()
        tree.append(dict(path=path,type=typ,sha=hash_,size=0 if size=='-' else int(size)))
    meta=dict(sha=sha,tree=tree,repository='shrikantjathar2005/GraphTrace-AI',date=git('show','-s','--format=%cI',sha).decode().strip())
def read(path):
    if args.manifest:
        b=(args.repo/re.sub(r'[^a-zA-Z0-9_/.@-]','_',path)).read_bytes()
    else:
        b=git('cat-file','blob',meta['sha']+':'+path)
    if hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()!=entries[path]['sha']:
        raise ValueError('Git blob mismatch: '+path)
    return b.decode('utf-8-sig')
entries={f['path']:f for f in meta.pop('tree')}
root='@root'
nodes={}
edges={}
def node(key,title,typ,path,why,line=0,**extra):
    nodes[key]=dict(id=key,name=title,type=typ,path=path,why=why,line=line,**extra)
    return key
def edge(s,t,k,why='',l=0,i=False,p=None):
    if s==t:return
    e=dict(s=s,t=t,k=k)
    if why:e['why']=why
    if l:e['l']=l
    if i:e['i']=True
    if p:e['p']=p
    edges.setdefault((s,t,k),e)
def numline(txt,pos):return txt.count('\n',0,pos)+1
def findline(path,needle):
    return next(i for i,line in enumerate(texts[path].splitlines(),1) if needle in line)
def desc(s):
    return re.sub(r'[_-]+',' ',s).strip()
def summarize(doc):
    if not doc:return ''
    first=doc.strip().splitlines()[0].strip()
    if len(first)<7 or first[0] in '╔║=':return ''
    return first[:180]+('…' if len(first)>180 else '')
purpose={
'backend':'Runs the FastAPI services for project analysis, artifact parsing, graph storage and dependency queries.',
'backend/api':'Exposes the standalone Neo4j service’s project and graph endpoints.',
'backend/app':'Runs the primary FastAPI service and coordinates uploads, analysis, validation and graph queries.',
'backend/app/api':'Defines the REST interface used by the React client.',
'backend/app/graph':'Stores project graphs and traverses dependencies, requirements and architectural components.',
'backend/app/parsers':'Keeps the older parser plugin import path working.',
'backend/artifact_intelligence':'Extracts entities and relationships from code, architecture documents and uploaded archives.',
'backend/knowledge_graph':'Builds and queries Neo4j graphs and supplies a writer plugin for the main service.',
'backend/shared':'Re-exports the graph data contract for backend packages.',
'backend/tests':'Tests the parser, graph engine, adapters and API endpoints.',
'frontend':'Provides the React and TypeScript interface for uploads, graph exploration and traceability.',
'frontend/src':'Contains the React entry point, router, API client and interface components.',
'frontend/src/pages':'Renders the home, dashboard, architecture, graph, dependency, traceability and question views.',
'frontend/src/components':'Provides shared navigation, node details and project upload controls.',
'frontend/src/assets':'Stores images imported by the frontend.',
'frontend/public':'Holds static files served by Vite.',
'sample_project':'An example e-commerce application with requirements, implementation mappings and tests for analysis.',
'sample_project/frontend':'Models shopping cart, authentication and payment operations in JavaScript.',
'sample_project/src':'Implements the sample shop’s gateway, controllers, services and repositories.',
'sample_project/tests':'Exercises the sample project’s authentication, inventory and ordering logic.',
'scripts':'Generates a demo project and exports the shared graph schema.',
'shared':'Stores the JSON schema for the artifact graph exchanged by the backend modules.',
'docs':'Documents the system design, integration contracts, team responsibilities and presentation material.',
'docs/presentation':'Organizes project walkthroughs by team responsibility.',
'brag-output':'Contains the project showcase, production notes and its media assets.',
'brag-output/composition':'Combines the showcase page with its audio and timing data.',
'backend/main.py':'Starts the standalone graph service, mounts two routers and initializes the Neo4j schema.',
'backend/api/projects.py':'Handles uploads, analysis and status queries in the standalone service.',
'backend/api/graph.py':'Provides graph, tree, entity and architecture endpoints for the standalone service.',
'backend/app/main.py':'Creates the primary FastAPI app, configures storage and error handling, and registers the project router.',
'backend/app/api/routes.py':'Handles project uploads, graph exploration, dependency paths, requirements and architecture requests.',
'backend/app/analysis.py':'Extracts uploads, runs the configured parser, validates the graph, applies mappings and saves the result.',
'backend/app/errors.py':'Defines the application error passed to API exception handlers.',
'backend/app/config.py':'Reads storage, plugin, database and upload settings from the environment.',
'backend/app/uploads.py':'Validates and extracts uploaded repositories and reads optional sidecar files.',
'backend/app/models.py':'Defines the Pydantic graph contract, node types and API response models.',
'backend/app/plugins.py':'Loads a configured parser or graph writer from its Python import path.',
'backend/app/graph/store.py':'Provides local and Neo4j-backed project storage and project summaries.',
'backend/app/graph/queries.py':'Traverses graph dependencies, finds shortest paths and builds requirement and architecture views.',
'backend/app/graph/builder.py':'Re-exports the Neo4j writer for older plugin configurations.',
'backend/app/parsers/pipeline.py':'Re-exports parse_project for older plugin configurations.',
'backend/shared/contract.py':'Re-exports the graph models so parsers and writers share one contract.',
'backend/artifact_intelligence/pipeline.py':'Converts parsed artifacts and requirements into the shared graph contract.',
'backend/artifact_intelligence/analyzer.py':'Combines source, document and archive parsing into one analysis.',
'backend/artifact_intelligence/architecture_parser.py':'Identifies architectural components, services and technologies in project artifacts.',
'backend/artifact_intelligence/code_parser.py':'Extracts classes, functions and their relationships from source files.',
'backend/artifact_intelligence/readme_parser.py':'Extracts project metadata, sections and technology hints from README files.',
'backend/artifact_intelligence/zip_handler.py':'Inspects repository archives and inventories their files.',
'backend/knowledge_graph/builder.py':'Writes parsed entities and relationships into Neo4j.',
'backend/knowledge_graph/graph_writer.py':'Adapts the shared graph contract to the Neo4j writer.',
'backend/knowledge_graph/queries.py':'Reads nodes, graph statistics, hierarchies and architecture data from Neo4j.',
'backend/knowledge_graph/resolver.py':'Normalizes entity identifiers and checks for existing nodes.',
'backend/knowledge_graph/connection.py':'Creates and closes the shared Neo4j driver.',
'backend/knowledge_graph/schema.py':'Sets up Neo4j constraints and indexes.',
'backend/config.py':'Loads settings for the standalone Neo4j service.',
'frontend/src/api.ts':'Defines typed API calls for the React app and sends requests through the /api proxy.',
'frontend/src/main.tsx':'Mounts the React application in the root element.',
'frontend/src/App.tsx':'Routes browser paths to the seven main pages inside the shared application shell.',
'frontend/src/nodeColors.ts':'Maps graph node types to display colors, icons and sizes.',
'frontend/src/components/AppShell.tsx':'Provides shared navigation, service status and project selection.',
'frontend/src/components/NodeCard.tsx':'Shows properties and relationships for a selected graph node.',
'frontend/src/components/UploadModal.tsx':'Submits a repository or an existing graph for analysis.',
'frontend/src/pages/Home.tsx':'Lists available projects and offers upload and deletion controls.',
'frontend/src/pages/GraphExplorer.tsx':'Fetches and renders the selected project’s interactive dependency graph.',
'frontend/src/pages/Architecture.tsx':'Displays architecture, component dependencies and technology views.',
'frontend/src/pages/AskAI.tsx':'Presents a question interface using the selected project graph.',
'frontend/src/pages/Dependencies.tsx':'Explores upstream and downstream dependencies and paths between two nodes.',
'frontend/src/pages/Dashboard.tsx':'Summarizes the selected project and links to its analysis views.',
'frontend/src/pages/Traceability.tsx':'Shows how requirements map to implementation nodes and supporting paths.',
'frontend/vite.config.ts':'Configures React and forwards /api requests to the primary FastAPI service.',
'frontend/index.html':'Loads the React entry point and favicon.',
'scripts/generate_contract.py':'Exports the ArtifactGraph model as JSON Schema.',
'scripts/make_demo.py':'Creates a sample graph and demonstration archive.',
'shared/artifact_schema.json':'Describes valid artifact graphs in JSON Schema.',
'brag-output/composition/index.html':'Assembles the project showcase with music and timed sound effects.',
'launch.bat':'Starts the primary API and frontend development servers on Windows.',
'start.bat':'Calls the Windows launcher.',
'stop.bat':'Stops the local development servers on Windows.',
'.gitattributes':'Sets how Git handles tracked file types.',
'pytest.ini':'Configures pytest discovery and execution.',
'.gitignore':'Lists local files excluded from version control.',
'README.md':'Introduces GraphTrace AI, its architecture, setup and API endpoints.',
'sample_project/mappings.json':'Associates sample requirements with their implementing classes and methods.',
}
def filepurpose(p):
    f=posixpath.basename(p)
    if p in purpose:return purpose[p]
    if f=='__init__.py':return 'Initializes the '+p.rsplit('/',1)[0].replace('/','.')+' Python package.'
    if f.startswith('test_'):return 'Tests '+desc(f[5:-3])+' behavior in '+p.split('/')[0]+'.'
    if f.startswith('requirements') and f.endswith('.txt'):return 'Pins Python packages for '+('development and tests.' if 'dev' in f else p.split('/')[0]+'.')
    if f.startswith('tsconfig'):return 'Configures TypeScript compilation for the frontend.'
    if f.endswith('package.json'):return 'Declares JavaScript dependencies and project metadata.'
    if f=='package-lock.json':return 'Locks the dependency tree for reproducible frontend installations.'
    if f.endswith('.md'):return 'Documents '+desc(f[:-3]).replace('  ',' ')+'.'
    if f.endswith('.css'):return 'Defines styles for the React interface.'
    if f.endswith(('.ogg','.mp3')):return 'Audio asset used by the project showcase.'
    if f.endswith(('.png','.svg')):return 'Visual asset for the React frontend.'
    if f.endswith('.js'):return texts[p].splitlines()[0].lstrip('/ ').strip()
    return {'.env.example':'Lists example settings for local backend configuration.','.oxlintrc.json':'Configures JavaScript and TypeScript linting.','docker-compose.yml':'Declares container services for the sample project.','.gitignore':purpose['.gitignore']}.get(f,'Stores '+desc(f)+' for '+p.split('/')[0]+'.')
ext=('.py','.js','.ts','.tsx')
texts={p:read(p) for p in entries if p.endswith(ext+('.html','.bat','requirements.txt','requirements-dev.txt','/package.json','/mappings.json','/INTEGRATION.md'))}
node(root,'GraphTrace-AI','Repository','','Analyzes software repositories and turns code, requirements and architecture into a searchable knowledge graph.')
for p,f in entries.items():
    directory=f['type']=='tree'
    typ='Directory' if directory else 'Module' if p.endswith(ext) else 'File'
    why=purpose.get(p,'Groups the '+desc(p.split('/')[-1])+' assets for the project showcase.') if directory else filepurpose(p)
    node(p,p.split('/')[-1],typ,p,why,size=f.get('size',0))
    edge(posixpath.dirname(p) or root,p,'Contains')
def external(name,eco):
    key='@'+eco+'/'+name
    if key not in nodes:
        label={'npm':'JavaScript package','pypi':'Python package','stdlib':'Python standard library module'}[eco]
        node(key,name,'Package',eco+'/'+name,label+' referenced by this repository.')
    return key
for p,txt in texts.items():
    if p.endswith('package.json'):
        manifest=json.loads(txt)
        for group in ['dependencies','devDependencies']:
            for key,version in manifest.get(group,{}).items():
                edge(p,external(key,'npm'),'Requires',group+' · '+key+' '+version,findline(p,'"'+key+'"'))
    if p.endswith('.txt'):
        for l,line in enumerate(txt.splitlines(),1):
            if line.startswith('-r '):edge(p,posixpath.join(posixpath.dirname(p),line[3:]),'Requires',line,l)
            elif m:=re.match(r'^([a-zA-Z][\w-]*)',line):
                edge(p,external(m[1],'pypi'),'Requires',line,l)
    if p.endswith('.html'):
        for m in re.finditer(r'(?:src|href)="([^"]+)"',txt):
            asset=posixpath.normpath(posixpath.join(posixpath.dirname(p),m[1].lstrip('/')))
            if asset not in nodes and p.startswith('frontend/'):asset='frontend/public/'+m[1].lstrip('/')
            if asset in nodes:edge(p,asset,'References','HTML resource',numline(txt,m.start()))
# Python definitions and decorators are taken directly from the syntax tree.
asts={p:ast.parse(txt,filename=p) for p,txt in texts.items() if p.endswith('.py')}
modules={p[:-3].replace('/','.').removesuffix('.__init__'):p for p in asts}
defs={}
routes={}
def define(p,parent,name,kind,l,qual,doc=''):
    key=p+'#'+str(l)+':'+qual
    why=doc or (kind+' in '+p.split('/')[-1]+'. '+nodes[p]['why'])
    node(key,name,kind,p,why,l,qual=qual)
    edge(parent,key,'Defines',kind+' declaration',l)
    defs[p,qual]=key
    return key
def pydefs(p,tree,parent,prefix=''):
    for a in tree.body:
        if not isinstance(a,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):continue
        qual=prefix+a.name
        kind='Class' if isinstance(a,ast.ClassDef) else 'Function'
        key=define(p,parent,a.name,kind,a.lineno,qual,summarize(ast.get_docstring(a)))
        pydefs(p,a,key,qual+'.')
        for d in a.decorator_list:
            if not isinstance(d,ast.Call) or not isinstance(d.func,ast.Attribute) or d.func.attr not in ('get','post','delete','put','patch') or not d.args or not isinstance(d.args[0],ast.Constant):continue
            route=routerprefix+d.args[0].value
            method=d.func.attr.upper()
            title=method+' '+route
            service='Primary API' if p.startswith('backend/app/') else 'Standalone API'
            rid=node(p+'@'+title,title,'API route',p,service+' · Handled by '+a.name+'() in '+p.split('/')[-1]+'.',d.lineno,service=service)
            edge(p,rid,'Exposes','FastAPI decorator on '+a.name+'()',d.lineno)
            edge(rid,key,'Handles','Dispatches to '+a.name+'()',a.lineno)
            if service=='Primary API':routes[method,re.sub(r'{[^}]*}','{}',route)]=rid
for p,tree in asts.items():
    routerprefix=''
    for a in ast.walk(tree):
        if isinstance(a,ast.Call) and isinstance(a.func,ast.Name) and a.func.id=='APIRouter':
            routerprefix=next((k.value.value for k in a.keywords if k.arg=='prefix' and isinstance(k.value,ast.Constant)),'')
    if p not in purpose and not p.endswith('__init__.py') and (doc:=summarize(ast.get_docstring(tree))):
        nodes[p]['why']=doc
    pydefs(p,tree,p)
def resolve(m,p):
    if m in modules:return modules[m],False
    for base in ('backend','sample_project'):
        if p.startswith(base+'/') and base+'.'+m in modules:return modules[base+'.'+m],True
    return None,False
for p,tree in asts.items():
    bindings={}
    for a in ast.walk(tree):
        if not isinstance(a,(ast.Import,ast.ImportFrom)):continue
        for alias in a.names:
            imported=isinstance(a,ast.ImportFrom)
            m=(a.module or '') if imported else alias.name
            if imported and a.level:
                m='.'.join(p.split('/')[:-a.level]+([m] if m else []))
            target,guess=resolve(m,p)
            if imported:
                child,g=resolve(m+'.'+alias.name,p)
                if child:target,guess=child,g
            if target:
                edge(p,target,'Imports',ast.unparse(a)[:190]+(' · Requires a subdirectory on the import path.' if guess else ''),a.lineno,guess)
                if a in tree.body:bindings[alias.asname or alias.name]=(target,alias.name,guess)
            else:
                name=m.split('.')[0]
                eco='stdlib' if name in sys.stdlib_module_names else 'pypi'
                name={'pydantic_settings':'pydantic-settings','dotenv':'python-dotenv'}.get(name,name)
                edge(p,external(name,eco),'Imports',ast.unparse(a)[:150],a.lineno)
    for a in tree.body:
        if not isinstance(a,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        for call in ast.walk(a):
            if not isinstance(call,ast.Call):continue
            f=call.func
            dest=None
            guess=False
            if isinstance(f,ast.Name):
                if f.id in bindings:
                    mod,name,guess=bindings[f.id]
                    dest=defs.get((mod,name))
                else:dest=defs.get((p,f.id))
            elif isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name) and f.value.id in bindings:
                mod,_,guess=bindings[f.value.id]
                dest=defs.get((mod,f.attr))
            if dest:edge(defs[p,a.name],dest,'Calls',ast.unparse(f)+'() · Static call site',call.lineno,True)
# TypeScript, TSX and sample JavaScript.
for p,txt in texts.items():
    if not p.endswith(('.ts','.tsx','.js')):continue
    for m in re.finditer(r"""^import\s+(?:(?:type\s+)?[\s\w{},*]+?\s+from\s+)?['"]([^'"]+)['"]""",txt,re.M):
        ref=m[1]
        if ref.startswith('.'):
            rel=posixpath.normpath(posixpath.join(posixpath.dirname(p),ref))
            dst=next((rel+x for x in ('','.tsx','.ts','.js','/index.ts') if rel+x in nodes),None)
            if not dst:raise ValueError((p,ref))
        else:dst=external('/'.join(ref.split('/')[:2]) if ref.startswith('@') else ref.split('/')[0],'npm')
        edge(p,dst,'Imports',m[0].replace('\n',' ')[:180],numline(txt,m.start()))
    for m in re.finditer(r'^(?:export (?:default )?)?(?:async )?(class|function|interface|type|const)\s+(\w+)',txt,re.M):
        kind=m[1].title()
        if kind=='Const':kind='Symbol'
        define(p,p,m[2],kind,numline(txt,m.start()),m[2])
# Match the actual client paths to the primary router, separately from the standalone service.
client='frontend/src/api.ts'
txt=texts[client]
clientMethods={}
matches=list(re.finditer(r'^  (\w+):\s*\(',txt[txt.index('export const api ='):],re.M))
offset=txt.index('export const api =')
for idx,m in enumerate(matches):
    start=offset+m.start()
    chunk=txt[start:offset+matches[idx+1].start() if idx+1<len(matches) else None]
    meth=re.search(r"method: '([A-Z]+)'",chunk)
    method=meth[1] if meth else 'GET'
    path=re.search(r"""['"\x60](?:\$\{BASE\})?(/[^'"\x60]+)['"\x60]""",chunk)
    if not path:continue
    pattern=re.sub(r'\$\{[^}]+\}','{}',path[1].split('?')[0].replace('$'+'{qs}',''))
    route=routes.get((method,pattern))
    if not route:continue
    line=numline(txt,start+path.start())
    clientMethods[m[1]]=route
    edge(client,route,'Requests',m[1]+'() · Method and path match after the Vite /api rewrite. Runtime dispatch is unconfirmed.',line,True)
for p,txt in texts.items():
    if p.endswith('.tsx'):
        for m in re.finditer(r'\bapi\.(\w+)\s*\(',txt):
            if m[1] in clientMethods:edge(p,clientMethods[m[1]],'Requests','api.'+m[1]+'() via api.ts and the Vite proxy. Inferred from the HTTP method and path.',numline(txt,m.start()),True)
    if p=='docs/INTEGRATION.md':
        for m in re.finditer(r'GRAPHTRACE_(PARSER|GRAPH_WRITER)=([\w.]+):(\w+)',txt):
            dest=modules.get(m[2])
            orig='backend/app/'+('analysis.py' if m[1]=='PARSER' else 'graph/store.py')
            if dest:edge(orig,dest,'References','Configurable plugin in the integration guide. Environment overrides are possible.',numline(txt,m.start()),True,p)
for s,t,needle,detail in [
    ('scripts/generate_contract.py','shared/artifact_schema.json','artifact_schema.json','Schema export destination'),
    ('start.bat','launch.bat','launch.bat','Calls the launcher'),
    ('launch.bat','backend/app/main.py','uvicorn backend.app.main','Uvicorn entry point'),
    ('launch.bat','scripts/make_demo.py','-m scripts.make_demo','Runs the demo generator'),
    ('launch.bat','frontend/package.json','npm run dev','Starts the frontend dev script')]:
    if s in texts and t in nodes and needle in texts[s]:edge(s,t,'References',detail,findline(s,needle))
for obj in json.loads(texts['sample_project/mappings.json']):
    target,qual=obj['implementation'].split('::')
    target='sample_project/'+target
    if target in nodes:edge('sample_project/mappings.json',defs.get((target,qual),target),'References',obj['requirement']+' mapping to '+qual,findline('sample_project/mappings.json',qual))
def emit(name,metadata,ns,es):
    for e in es:
        assert e['s'] in ns and e['t'] in ns,e
        if 'l' in e:
            p=e.get('p',ns[e['s']]['path'])
            assert 0<e['l']<=len(texts[p].splitlines()),(p,e)
    data=dict(**metadata,nodes=list(ns.values()),edges=es)
    args.output.mkdir(exist_ok=True,parents=True)
    (args.output/(name+'.js')).write_text('window.'+name+'='+json.dumps(data,separators=(',',':'),ensure_ascii=False)+';\n')
    print(name,Counter(n['type'] for n in ns.values()),Counter(e['k'] for e in es),'inferred',sum(bool(e.get('i')) for e in es))
emit('current',meta,nodes,list(edges.values()))
