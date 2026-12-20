import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import licence_audit as la


class ClassifyTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(la.classify('MIT'),'permissive')
        self.assertEqual(la.classify('Apache-2.0 OR BSD-2-Clause'),'permissive')
        self.assertEqual(la.classify('LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only'),'weak')
        self.assertEqual(la.classify('MPL-2.0 AND MIT'),'weak')
        self.assertEqual(la.classify('GNU General Public License v3 or later (GPLv3+)'),'strong')
        self.assertEqual(la.classify(la.OVERRIDES['espeakng-loader']),'strong')
        self.assertEqual(la.classify(la.OVERRIDES['av']),'strong')
        self.assertEqual(la.classify('UNKNOWN'),'unknown')
        self.assertEqual(la.classify('Proprietary'),'unknown')

    def test_problems_respects_accepted_unless_strict(self):
        rows=[dict(name='phonemizer',kind='strong',accepted='reason'),dict(name='x',kind='permissive',accepted=None),
              dict(name='mystery',kind='unknown',accepted=None)]
        self.assertEqual([r['name'] for r in la.problems(rows)],['mystery'])
        self.assertEqual([r['name'] for r in la.problems(rows,strict=True)],['phonemizer','mystery'])


class RequirementTests(unittest.TestCase):
    def test_follows_includes_and_ignores_options(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)/'base.txt';base.write_text('PySide6>=6.7,<7\n# comment\n--index-url https://x\n',encoding='utf-8')
            top=Path(temp)/'top.txt';top.write_text('-r base.txt\nkokoro-onnx>=0.6  # voice\n-r top.txt\n',encoding='utf-8')
            self.assertEqual(la.requirement_names(top),['PySide6','kokoro-onnx'])

    def test_marker_extra_is_skipped(self):
        self.assertFalse(la.marker_applies('extra == "dev"'))

    def test_excluded_distribution_is_not_walked(self):
        fake=mock.Mock();fake.requires=['av>=11','numpy']
        def dist(name):
            if name=='faster-whisper':return fake
            if name=='av':raise AssertionError('excluded distributions must not be audited')
            raise la.md.PackageNotFoundError(name)
        with mock.patch.object(la.md,'distribution',side_effect=dist):
            found,missing=la.closure(['faster-whisper'])
        self.assertEqual(list(found),['faster-whisper']);self.assertEqual(missing,['numpy'])


class RealEnvironmentTests(unittest.TestCase):
    def test_base_requirements_audit_and_notices(self):
        rows,missing=la.audit([ROOT/'requirements.txt'])
        if missing:self.skipTest('n/a on this platform: base requirements not installed')
        kinds={la.key(r['name']):r['kind'] for r in rows}
        self.assertEqual(kinds['pyside6'],'weak');self.assertEqual(kinds['grpcio'],'permissive')
        self.assertEqual(la.problems(rows,strict=True),[])
        with tempfile.TemporaryDirectory() as temp:
            text=la.write_notices(rows,Path(temp)/'n'/'NOTICES.txt').read_text(encoding='utf-8')
        self.assertIn('Star Citizen Developer Terms and Licence',text)
        self.assertIn('GNU LESSER GENERAL PUBLIC LICENSE',text)  # reference text, whatever file the wheel ships
        self.assertIn('PyInstaller bootloader',text)
        self.assertNotIn('ships no licence file',text)


class FallbackTextTests(unittest.TestCase):
    def test_reference_text_added_even_when_wheel_ships_a_pointer_file(self):
        from email.message import Message
        meta=Message();meta['Name']='shiboken6';dist=mock.Mock();dist.metadata=meta;dist.files=None
        rows=[dict(name='shiboken6',version='6',licence='LGPL-3.0-only',kind='weak',accepted=None,dist=dist)]
        with tempfile.TemporaryDirectory() as temp,mock.patch.object(la,'licence_texts',return_value=[('x/LicenseRef-Qt-Commercial.txt','pointer')]):
            text=la.write_notices(rows,Path(temp)/'N.txt').read_text(encoding='utf-8')
        self.assertIn('pointer',text);self.assertIn('GNU LESSER GENERAL PUBLIC LICENSE',text);self.assertIn('GNU GENERAL PUBLIC LICENSE',text)


class PackagingTests(unittest.TestCase):
    def test_installer_shows_notice_and_ships_licences(self):
        iss=(ROOT/'installer/SC-CoPilot.iss').read_text(encoding='utf-8')
        self.assertIn('InfoBeforeFile=INSTALL-NOTICE.txt',iss)
        self.assertIn('THIRD-PARTY-NOTICES.txt',iss);self.assertIn('starcitizen-sdk-5.0.4\\LICENSE',iss)
        notice=(ROOT/'installer/INSTALL-NOTICE.txt').read_text(encoding='utf-8')
        for phrase in ('unofficial','not endorsed','Support and privacy','StarStrings'):self.assertIn(phrase,notice)
        for name in ('LGPL-3.0-only.txt','GPL-3.0-only.txt','Apache-2.0.txt','ctranslate2-LICENSE.txt'):
            self.assertTrue((ROOT/'third_party/licences'/name).is_file(),name)

    def test_windows_build_audits_and_leaves_out_pyav(self):
        yml=(ROOT/'.github/workflows/windows.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/licence_audit.py --strict --notices dist/licenses/THIRD-PARTY-NOTICES.txt',yml)
        self.assertIn('--exclude-module av',yml);self.assertIn("'cudnn*.dll'",yml)
        self.assertIn("'av.libs'",yml);self.assertNotIn("'avcodec*.dll'",yml)  # Qt Multimedia's own LGPL FFmpeg is allowed
        for gone in ('kokoro_onnx','phonemizer','espeakng_loader'):self.assertNotIn('--collect-all '+gone,yml)
        self.assertEqual(la.ACCEPTED,{})
        self.assertLess(yml.index('licence_audit.py'),yml.index('pyinstaller --noconfirm'))


class WhisperWithoutPyAVTests(unittest.TestCase):
    def test_stub_stands_in_for_missing_av(self):
        from sc_copilot import voice
        fake=types.ModuleType('faster_whisper')
        class WhisperModel:pass
        fake.WhisperModel=WhisperModel
        real_find=importlib.util.find_spec
        saved={k:sys.modules.pop(k) for k in ('av','faster_whisper') if k in sys.modules}
        try:
            sys.modules['faster_whisper']=fake
            with mock.patch('importlib.util.find_spec',side_effect=lambda n,*a:None if n=='av' else real_find(n,*a)):
                self.assertIs(voice.whisper_model_class(),WhisperModel)
            import av
            with self.assertRaisesRegex(RuntimeError,'not included'):av.open('clip.wav')
            self.assertFalse(hasattr(av,'__path__'))
        finally:
            sys.modules.pop('av',None);sys.modules.pop('faster_whisper',None);sys.modules.update(saved)


if __name__=='__main__':unittest.main()
