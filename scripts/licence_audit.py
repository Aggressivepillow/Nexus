"""Licence audit and third-party notices for the packaged Windows build.

Walks the installed dependency closure of the requirement files that the build bundles (default
``requirements-voice.txt``), classifies each distribution's licence and writes one notices file with every licence
text found in the distributions' metadata, the Python runtime licence and the vendored CIG SDK licence.

Exit status: 1 when a bundled distribution is strong copyleft (GPL/AGPL with no permissive or LGPL alternative) or
has an unknown licence, unless it is listed in ``ACCEPTED`` with a reason. ``--strict`` fails on accepted entries
too: that is the gate for a public release. Standard library only, so it runs before anything else is installed.

    python scripts/licence_audit.py                       # report, fail on new problems
    python scripts/licence_audit.py --strict              # public-release gate
    python scripts/licence_audit.py --notices dist/licenses/THIRD-PARTY-NOTICES.txt
"""
import argparse
import importlib.metadata as md
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
MAX_TEXT=512*1024
# Packages whose metadata has no usable licence field, checked by hand against their source repositories.
OVERRIDES={'kokoro-onnx':'MIT','addict':'MIT',
           'espeakng-loader':'GPL-3.0-or-later (the wheel bundles the espeak-ng library and data, the loader code itself is MIT)',
           'av':'GPL-2.0-or-later (wheel bundles FFmpeg linked with the x264 and x265 encoders, the PyAV code itself is BSD-3-Clause)'}
# Installed with the voice requirements but left out of the Windows build (windows.yml), so not audited as bundled.
EXCLUDED={'av':'faster-whisper only uses PyAV to decode audio files; Nexus passes raw samples (voice.whisper_model_class). '
                'Built with --exclude-module av.'}
# Known strong-copyleft parts allowed in a personal/preview build only (--strict still fails). Empty since Kokoro moved
# to Misaki (kokoro_g2p) on 2026-12-20; add an entry only with a reason and a plan to remove it.
ACCEPTED={}
# Licence texts for distributions that ship none (or only a pointer) in their metadata (third_party/licences). Keys
# match by prefix.
QT=('LGPL-3.0-only.txt','GPL-3.0-only.txt')
FALLBACK_TEXTS={'pyside6':QT,'shiboken6':QT,'ctranslate2':('ctranslate2-LICENSE.txt',),'tokenizers':('Apache-2.0.txt',),
                'sentencepiece':('Apache-2.0.txt',),
                'espeakng-loader':('GPL-3.0-only.txt',)}
# Parts of the build that are not Python distributions.
EXTRA=(('PyInstaller bootloader','GPL-2.0-or-later WITH Bootloader-exception','The exception allows distributing the bootloader with any program, under any licence. https://pyinstaller.org/en/stable/license.html'),
       ('Qt 6 (inside PySide6)','LGPL-3.0-only','Qt libraries are separate DLLs in the install folder and can be replaced with your own build. Qt source: https://download.qt.io/official_releases/qt/ . Licences of the third-party code inside Qt: https://doc.qt.io/qt-6/licenses-used-in-qt.html'),
       ('FFmpeg libraries inside Qt Multimedia (PySide6 avcodec/avformat/avutil/swresample/swscale)','LGPL-2.1-or-later','Built by The Qt Company without GPL components, as separate replaceable DLLs; source via https://download.qt.io/official_releases/qt/ and https://ffmpeg.org/download.html .'),
       ('Intel OpenMP runtime (libiomp5md.dll, inside ctranslate2)','Intel Simplified Software License','Redistributable runtime used by CTranslate2 for Whisper speech recognition on the CPU.'),
       ('Kokoro-82M phoneme vocabulary (table in sc_copilot/kokoro_voice.py)','Apache-2.0','From hexgrad/Kokoro-82M config.json; Apache-2.0 text is under the Apache-2.0 packages below. The Kokoro model and voices and the g2p_en pronunciation model are downloaded at run time, not bundled (all Apache-2.0).'),
       ('Pyro and Nyx chart references (sc_copilot/atlas_points.py)','Apache-2.0',(ROOT/'third_party/licences/navigation-NOTICE.txt').read_text(encoding='utf-8').strip()),
       ('Planet and place figures (tables in sc_copilot/local_time.py and hud.py)','MIT',(ROOT/'third_party/licences/star-citizen-navigation-LICENSE.txt').read_text(encoding='utf-8').strip()),
       ('Executive hangar light cycle (sc_copilot/verse_tools.py), from ArkanisCorporation/Exec-Hangar','MIT',(ROOT/'third_party/licences/exec-hangar-LICENSE.txt').read_text(encoding='utf-8').strip()),
       ('Microsoft Visual C++ runtime DLLs','Microsoft Visual C++ Redistributable terms','Redistributable runtime files copied in by PyInstaller.'))
LICENCE_FILE=re.compile(r'(^|/)(licen[cs]e|copying|notice|authors)[^/]*$',re.I)
STRONG=re.compile(r'\bA?GPL\b|GNU (AFFERO )?GENERAL PUBLIC',re.I)
WEAK=re.compile(r'\bLGPL\b|LESSER GENERAL PUBLIC|LIBRARY GENERAL PUBLIC|\bMPL\b|MOZILLA PUBLIC|\bEPL\b',re.I)
PERMISSIVE=re.compile(r'\b(MIT|BSD|APACHE|ISC|ZLIB|PSF|PYTHON SOFTWARE|0BSD|CC0|UNLICENSE|MIT-0|HPND|BOOST|INTEL SIMPLIFIED)',re.I)


def key(name):return re.sub(r'[-_.]+','-',name).lower()


def requirement_names(path,seen=None):
    """Top-level distribution names from a pip requirements file, following ``-r`` includes."""
    seen=seen if seen is not None else set();path=Path(path).resolve()
    if path in seen:return []
    seen.add(path);names=[]
    for raw in path.read_text(encoding='utf-8').splitlines():
        line=raw.split('#',1)[0].strip()
        if not line:continue
        if line.startswith(('-r ','--requirement ')):names+=requirement_names(path.parent/line.split(None,1)[1],seen);continue
        if line.startswith('-'):continue
        match=re.match(r'[A-Za-z0-9][A-Za-z0-9._-]*',line)
        if match:names.append(match.group(0))
    return names


def marker_applies(marker):
    if 'extra' in marker:return False
    try:from packaging.markers import Marker
    except ImportError:return True  # cannot evaluate: include it, the audit errs on the side of listing more
    try:return Marker(marker).evaluate()
    except Exception:return True


def closure(names):
    """Installed distributions reachable from names. Returns ({key: Distribution}, [missing names])."""
    found,missing,todo={},[],list(names)
    while todo:
        name=todo.pop();k=key(name)
        if k in found or k in EXCLUDED:continue
        try:dist=md.distribution(name)
        except md.PackageNotFoundError:missing.append(name);continue
        found[k]=dist
        for req in dist.requires or ():
            spec,_,marker=req.partition(';')
            if marker.strip() and not marker_applies(marker.strip()):continue
            match=re.match(r'\s*([A-Za-z0-9][A-Za-z0-9._-]*)',spec)
            if match:todo.append(match.group(1))
    return found,sorted(set(missing))


def licence_of(dist):
    meta=dist.metadata;name=key(meta['Name'] or '')
    if name in OVERRIDES:return OVERRIDES[name]
    expression=(meta.get('License-Expression') or '').strip()
    if expression:return expression
    text=(meta.get('License') or '').strip()
    if text and len(text)<120 and '\n' not in text and text.upper() not in ('UNKNOWN','NONE'):return text
    classifiers=[c.split('::')[-1].strip() for c in meta.get_all('Classifier') or () if c.startswith('License ::')]
    classifiers=[c for c in classifiers if c not in ('OSI Approved',)]
    if classifiers:return '; '.join(classifiers)
    if text:return text.splitlines()[0][:80]
    return 'UNKNOWN'


def classify(licence):
    """permissive, weak (LGPL/MPL), strong (GPL/AGPL) or unknown. An OR choice takes its most permissive branch."""
    if licence=='UNKNOWN':return 'unknown'
    choices=re.split(r'\s+OR\s+|;\s*',licence) if (' OR ' in licence or ';' in licence) and 'WITH' not in licence else [licence]
    best='unknown'
    for choice in choices:
        kind=('weak' if WEAK.search(choice) else 'strong' if STRONG.search(choice) else 'permissive' if PERMISSIVE.search(choice) else 'unknown')
        if kind=='permissive':return kind
        if kind=='weak' or best=='unknown':best=kind
    return best


def licence_texts(dist):
    out=[]
    for item in dist.files or ():
        path=str(item).replace('\\','/')
        if not LICENCE_FILE.search(path):continue
        if '.dist-info/' not in path and '/licenses/' not in path.lower() and path.count('/')>1:continue
        try:file=Path(dist.locate_file(item))
        except Exception:continue
        if not file.is_file() or file.stat().st_size>MAX_TEXT:continue
        try:out.append((path,file.read_text(encoding='utf-8',errors='replace')))
        except OSError:continue
    return out


def audit(requirements):
    names=[];[names.extend(requirement_names(r)) for r in requirements]
    dists,missing=closure(names);rows=[]
    for k in sorted(dists):
        dist=dists[k];licence=licence_of(dist);kind=classify(licence)
        rows.append(dict(name=dist.metadata['Name'],version=dist.version,licence=licence,kind=kind,accepted=ACCEPTED.get(k),dist=dist))
    return rows,missing


def problems(rows,strict=False):
    return [r for r in rows if r['kind'] in ('strong','unknown') and (strict or not r['accepted'])]


def write_notices(rows,path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);bar='='*78
    parts=['Nexus third-party notices','',
           'Nexus bundles the components below. Each is the work of its own authors and is used under its own licence,',
           'reproduced here as shipped in the component. Source for each is available from the project link shown.','']
    for name,licence,note in EXTRA:parts+=[bar,f'{name}','Licence: '+licence,note,'']
    runtime=Path(sys.base_prefix)/'LICENSE.txt'
    parts+=[bar,f'Python {sys.version.split()[0]} runtime','Licence: PSF-2.0 (with the licences of the libraries it bundles)','']
    if runtime.is_file():parts+=[runtime.read_text(encoding='utf-8',errors='replace'),'']
    for sdk in sorted((ROOT/'third_party').glob('starcitizen-sdk-*')):
        parts+=[bar,f'{sdk.name} (Cloud Imperium Games): telemetry schema compiled into sc_copilot/official_schema.py','']
        for name in ('LICENSE','NOTICE'):
            if (sdk/name).is_file():parts+=[f'--- {name} ---',(sdk/name).read_text(encoding='utf-8'),'']
    for r in rows:
        meta=r['dist'].metadata;home=meta.get('Home-page') or next((u.split(',',1)[-1].strip() for u in meta.get_all('Project-URL') or ()),'')
        parts+=[bar,f"{r['name']} {r['version']}",'Licence: '+r['licence']]+(['Project: '+home] if home else [])+['']
        # Reference texts are always added: some wheels ship only a pointer file (shiboken6 on Windows ships just
        # LicenseRef-Qt-Commercial.txt), which is not the licence Nexus uses them under.
        fallback=next((v for k,v in FALLBACK_TEXTS.items() if key(r['name']).startswith(k)),())
        texts=licence_texts(r['dist'])+[(f'third_party/licences/{name}',(ROOT/'third_party/licences'/name).read_text(encoding='utf-8')) for name in fallback]
        if not texts:parts+=['(The package ships no licence file; see the project link.)','']
        for file,text in texts:parts+=[f'--- {file} ---',text.rstrip(),'']
    path.write_text('\n'.join(parts)+'\n',encoding='utf-8')
    return path


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--requirements',action='append',help='requirements file to audit (default requirements-voice.txt)')
    parser.add_argument('--notices',help='write the combined third-party notices to this file')
    parser.add_argument('--strict',action='store_true',help='also fail on accepted copyleft entries (public release gate)')
    args=parser.parse_args(argv)
    rows,missing=audit(args.requirements or [ROOT/'requirements-voice.txt'])
    for r in rows:
        flag={'permissive':'ok','weak':'notice'}.get(r['kind'],'ACCEPTED' if r['accepted'] else 'FAIL')
        print(f"{flag:8} {r['name']:28} {r['version']:14} {r['licence'][:90]}")
        if r['accepted'] and r['kind'] in ('strong','unknown'):print(f"{'':8} reason: {r['accepted']}")
    for name,reason in EXCLUDED.items():print(f"{'excluded':8} {name:28} {'':14} {reason}")
    if missing:print('Not installed (not audited): '+', '.join(missing))
    if args.notices:print('Notices written: '+str(write_notices(rows,args.notices)))
    bad=problems(rows,args.strict)
    if bad:print('Licence audit failed: '+', '.join(r['name'] for r in bad));return 1
    if missing:print('Licence audit incomplete: install every requirement first.');return 1
    print(f'Licence audit passed: {len(rows)} distributions.');return 0


if __name__=='__main__':raise SystemExit(main())
