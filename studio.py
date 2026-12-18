"""Local, read-only Python repository explorer. Run with python3 studio.py."""
import ast
import hashlib
from functools import lru_cache
import json
import subprocess
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, stderr=subprocess.DEVNULL)


def sources(ref):
    """Read tracked Python files from a fixed revision without checkout."""
    for name in git('ls-tree', '-rz', '--name-only', ref).decode().split('\0'):
        if name.endswith('.py') and not name.startswith(('tests/', 'venv/', '.venv/')):
            yield name, git('show', ref + ':' + name)


def analyze(files):
    """Resolve absolute and relative imports within the snapshot."""
    nodes, edges, skipped, modules = [], [], [], {}
    for path, data in files:
        module = path[:-3].replace('/', '.').removesuffix('.__init__')
        try:
            tree = ast.parse(data, filename=path)
        except (SyntaxError, ValueError):
            skipped.append(path)
            continue
        modules[module] = (path, tree)
        nodes.append(dict(id=path, name=module, file_path=path, type='Module',
                          digest=hashlib.sha256(data).hexdigest(),
                          symbols=[x.name for x in tree.body if isinstance(
                              x, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]))
    for module, (path, tree) in modules.items():
        for item in ast.walk(tree):
            if not isinstance(item, (ast.Import, ast.ImportFrom)):
                continue
            base = ''
            if isinstance(item, ast.ImportFrom):
                base = item.module or ''
                if item.level:
                    package = module.split('.') if path.endswith('/__init__.py') else module.split('.')[:-1]
                    if item.level > len(package):
                        continue
                    base = '.'.join(filter(None, package[:len(package)+1-item.level]+[base]))
            for alias in item.names:
                target = '.'.join(filter(None, [base, alias.name]))
                inferred = bool(base and target in modules)
                if target not in modules:
                    target = base
                if target in modules and target != module:
                    edges.append(dict(source_id=path, target_id=modules[target][0],
                                      type='IMPORTS', source_file=path, start_line=item.lineno,
                                      relationship_nature='inferred' if inferred else 'deterministic'))
    return dict(nodes=nodes, edges=edges, skipped=skipped)


@lru_cache(maxsize=2)
def snapshot(ref):
    """Cache immutable revision results for repeat comparisons."""
    return json.dumps(dict(snapshot_id=ref, **analyze(sources(ref)))).encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            body = (ROOT / 'public/studio.html').read_bytes()
            mime = 'text/html'
        elif self.path in ('/current', '/previous'):
            try:
                ref = git('rev-parse', 'HEAD').decode().strip()
                if self.path == '/previous':
                    change = git('log', '-1', '--format=%H', '--', 'src').decode().strip()
                    ref = git('rev-parse', (change or ref) + '^').decode().strip()
                body = snapshot(ref)
                mime = 'application/json'
            except (OSError, subprocess.CalledProcessError):
                return self.send_error(404, 'Git revision unavailable')
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    with HTTPServer(('127.0.0.1', 8765), Handler) as server:
        print('Open http://127.0.0.1:8765', flush=True)
        webbrowser.open('http://127.0.0.1:8765')
        server.serve_forever()
