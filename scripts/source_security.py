"""High-confidence source policy checks; not a general vulnerability scanner."""
import ast
from pathlib import Path

BANNED={'eval','exec','builtins.eval','builtins.exec','os.system','os.popen',
        'pickle.load','pickle.loads','marshal.load','marshal.loads',
        'yaml.unsafe_load','yaml.unsafe_load_all',
        'socket.create_connection','socket.create_server','socket.socket',
        'grpc.insecure_channel','grpc.secure_channel','grpc.server'}
SUBPROCESS={'subprocess.Popen','subprocess.run','subprocess.call','subprocess.check_call','subprocess.check_output'}


def findings(source):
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
    for n in ast.walk(tree):
        if not isinstance(n,ast.Call):continue
        target=dotted(n.func)
        if target in BANNED:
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
        for line,message in findings(path.read_text(encoding='utf-8-sig')):
            print(f'{path.relative_to(root)}:{line}: {message}');count+=1
    print(f'Focused source policy: {len(files)} Python files; {count} findings. Not an exhaustive security audit.')
    return 1 if count else 0


if __name__=='__main__':raise SystemExit(main())
