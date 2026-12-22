"""High-confidence source policy checks; not a general vulnerability scanner."""
import ast
from pathlib import Path

BANNED={'eval','exec','builtins.eval','builtins.exec','os.system','os.popen',
        'pickle.load','pickle.loads','marshal.load','marshal.loads',
        'yaml.unsafe_load','yaml.unsafe_load_all',
        'socket.create_connection','socket.create_server','socket.socket',
        'grpc.insecure_channel','grpc.secure_channel','grpc.server',
        'http.server.HTTPServer','http.server.ThreadingHTTPServer','socketserver.TCPServer','socketserver.ThreadingTCPServer','socketserver.UDPServer'}
# The one sanctioned gRPC client: CIG's official loopback telemetry API (owner decision 2026-12-18).
# Only this module, only grpc.insecure_channel, only with its module constant TARGET='127.0.0.1:2942'.
OFFICIAL_TELEMETRY='sc_copilot/official_telemetry.py'
OFFICIAL_TARGET='127.0.0.1:2942'
# The one sanctioned listener: the answer from OpenAI's sign-in page, only while a sign-in is open (owner request 2026-12-22).
# Only this module may subclass a server or create that subclass, and only on its constant LOOPBACK='127.0.0.1'.
SIGN_IN='sc_copilot/chatgpt_signin.py'
SERVERS={t for t in BANNED if t.startswith(('http.server.','socketserver.'))}
SUBPROCESS={'subprocess.Popen','subprocess.run','subprocess.call','subprocess.check_call','subprocess.check_output'}


def constant(tree,arg,name,value):
    """True when arg is the module constant `name`, set once, to exactly `value`."""
    if not isinstance(arg,ast.Name) or arg.id!=name:return False
    assigned=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets)]
    rebound=[n for n in ast.walk(tree) if isinstance(n,(ast.Assign,ast.AugAssign,ast.AnnAssign,ast.NamedExpr)) and n not in assigned
             and any(isinstance(t,ast.Name) and t.id==name for t in getattr(n,'targets',[getattr(n,'target',None)]))]
    return (len(assigned)==1 and not rebound and isinstance(assigned[0].value,ast.Constant)
            and assigned[0].value.value==value)


def official_channel(tree,call,target,module):
    return module==OFFICIAL_TELEMETRY and target=='grpc.insecure_channel' and bool(call.args) and constant(tree,call.args[0],'TARGET',OFFICIAL_TARGET)


def loopback(tree,call):
    address=call.args[0] if call.args else None
    return isinstance(address,ast.Tuple) and len(address.elts)==2 and constant(tree,address.elts[0],'LOOPBACK','127.0.0.1')


def findings(source,module=None):
    tree=ast.parse(source);aliases={};result=[]
    for n in ast.walk(tree):
        if isinstance(n,ast.Import):
            for alias in n.names:aliases[alias.asname or alias.name.split('.')[0]]=alias.name if alias.asname else alias.name.split('.')[0]
        elif isinstance(n,ast.ImportFrom) and n.level==0 and n.module:
            for alias in n.names:aliases[alias.asname or alias.name]=n.module+'.'+alias.name
    def dotted(n):
        if isinstance(n,ast.Name):return aliases.get(n.id,n.id)
        if isinstance(n,ast.Attribute):
            parent=dotted(n.value)
            return parent+'.'+n.attr if parent else ''
        return ''
    listeners=set()
    for n in ast.walk(tree):
        if isinstance(n,ast.ClassDef) and any(dotted(b) in SERVERS for b in n.bases):
            listeners.add(n.name)
            if module!=SIGN_IN:result.append((n.lineno,'Network listener: '+n.name))
    for n in ast.walk(tree):
        if not isinstance(n,ast.Call):continue
        if module==SIGN_IN and isinstance(n.func,ast.Name) and n.func.id in listeners and not loopback(tree,n):
            result.append((n.lineno,'Network listener not on 127.0.0.1: '+n.func.id))
        target=dotted(n.func)
        if target in BANNED and not official_channel(tree,n,target,module):
            result.append((n.lineno,'Disallowed execution/deserialization or direct socket API: '+target))
        if target in SUBPROCESS and any(k.arg=='shell' and isinstance(k.value,ast.Constant) and k.value.value is True for k in n.keywords):
            result.append((n.lineno,'Explicit shell=True: '+target))
        if target.startswith(('requests.','httpx.')) and any(k.arg=='verify' and isinstance(k.value,ast.Constant) and k.value.value is False for k in n.keywords):
            result.append((n.lineno,'Explicit disabled TLS verification: '+target))
    return sorted(result)


def main():
    root=Path(__file__).resolve().parents[1];files=sorted((root/'sc_copilot').rglob('*.py'))+sorted((root/'scripts').rglob('*.py'))
    if not files:raise SystemExit('No source files found.')
    count=0
    for path in files:
        for line,message in findings(path.read_text(encoding='utf-8-sig'),path.relative_to(root).as_posix()):
            print(f'{path.relative_to(root)}:{line}: {message}');count+=1
    print(f'Focused source policy: {len(files)} Python files; {count} findings. Not an exhaustive security audit.')
    return 1 if count else 0


if __name__=='__main__':raise SystemExit(main())
