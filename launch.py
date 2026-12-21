"""Desktop entrypoint and packaged smoke test. Do not log user data."""
import os
import sys
from pathlib import Path


def launch():
    if os.environ.get('SC_COPILOT_UPGRADE_SMOKE')=='1':
        from sc_copilot.upgrade_fixture import window_check
        return window_check()
    if os.environ.get('SC_COPILOT_SMOKE') == '1':
        import tempfile
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        with tempfile.TemporaryDirectory() as temp:
            os.environ['SC_COPILOT_DATA']=temp
            from PySide6.QtWidgets import QApplication
            from sc_copilot.desktop import Window
            from sc_copilot.release import diagnostic_report
            app=QApplication([])
            window=Window()
            assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == [
                "Command deck", "Operations", "Settings", "Diagnostics", "Knowledge", "Planner", "Dashboards", "Voice Training"]
            from sc_copilot.desktop_tools import dashboard
            assert not hasattr(window,'send_peer')
            for section in ("Missions", "Engineering", "Pledges", "Fleet", "Knowledge"):
                assert dashboard(window.kb, section)[1] == []
            from sc_copilot.editor_qt import LoadoutEditor
            editor=LoadoutEditor(window.kb,window)
            editor.close()
            assert diagnostic_report(window.kb)['database_ok']
            import importlib.util
            if importlib.util.find_spec('faster_whisper'):  # Windows build leaves out PyAV; the import must still work
                from sc_copilot.voice import whisper_model_class
                assert whisper_model_class().__name__=='WhisperModel'
            if importlib.util.find_spec('misaki'):  # Kokoro text-to-phoneme: misaki data and num2words must be bundled
                from sc_copilot.kokoro_g2p import Phonemizer
                assert Phonemizer().phonemize('Nexus online, 40 SCU.').startswith('nˈɛksəs')
            window.close(); app.processEvents()
        return 0
    from sc_copilot.desktop import main
    return main()


if __name__=='__main__':
    try:
        raise SystemExit(launch())
    except Exception as exc:
        # Exception type only: messages and stack traces can include personal paths or data.
        try:
            root=Path(os.environ.get('SC_COPILOT_DATA',Path(os.environ.get('LOCALAPPDATA',Path.home()))/'SC-CoPilot'))
            root.mkdir(parents=True,exist_ok=True)
            (root/'startup-error.log').write_text('Startup failure: '+type(exc).__name__+'\n',encoding='utf-8')
        except OSError:pass
        raise SystemExit(1)
