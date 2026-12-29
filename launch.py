"""Desktop entrypoint and packaged smoke test. Do not log user data."""
import os
import sys
import time
from pathlib import Path


def hold_smoke(path,limit=60,sleep=time.sleep):
    """The self-update check (scripts/verify_self_update.py) needs a Nexus that is still running: wait while its file exists, at most `limit` seconds."""
    end=time.monotonic()+limit
    while path and os.path.exists(path) and time.monotonic()<end:sleep(.2)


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
            from PySide6.QtCore import Qt
            QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
            from sc_copilot.desktop import Window
            from sc_copilot.release import diagnostic_report
            app=QApplication([])
            window=Window()
            assert window.hangar.currentWidget() is window.loadout_page
            assert window.hangar.live.browser is None
            if getattr(sys,'frozen',False) and sys.platform=='win32':
                from PySide6.QtWebEngineWidgets import QWebEngineView
                from PySide6.QtCore import QLibraryInfo
                helper=Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.LibraryExecutablesPath))/'QtWebEngineProcess.exe'
                assert QWebEngineView and helper.is_file(), 'Missing Qt browser runtime'
                if os.environ.get('SC_COPILOT_BROWSER_SMOKE')=='1':
                    from PySide6.QtCore import QEventLoop,QTimer
                    from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile
                    import shiboken6
                    profile=QWebEngineProfile()
                    page=QWebEnginePage(profile)
                    view=QWebEngineView()
                    view.setPage(page)
                    loop=QEventLoop()
                    result=[]
                    page.loadFinished.connect(lambda ok:(result.append(ok),loop.quit()))
                    QTimer.singleShot(20000,loop.quit)
                    page.setHtml('<title>Offline check</title><p>Offline browser check</p>')
                    loop.exec()
                    passed=result==[True] and page.title()=='Offline check'
                    for obj in (view,page,profile):shiboken6.delete(obj)
                    assert passed, 'Offline browser check failed'
            assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == [
                "Command deck", "Operations", "Settings", "Diagnostics", "Knowledge", "Loadout", "Outfit", "3D view", "Planner", "Dashboards", "Voice Training", "Performance"]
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
            if importlib.util.find_spec('sentencepiece'):  # reads text for voices made from a recording
                import sentencepiece
                assert sentencepiece.SentencePieceProcessor
            from sc_copilot.voice_clips import plan  # without its recordings the app silently falls back to the live voice
            assert plan(['Shields down!','Break off.']) is not None,'voice_clips.zip is missing from the package'
            hold_smoke(os.environ.get('SC_COPILOT_SMOKE_HOLD'))
            window.close(); app.processEvents()
        return 0
    from sc_copilot import data_home
    data_home.move()      # before anything imports core, which fixes the data folder
    if os.environ.get('SC_COPILOT_MOVE_SMOKE')=='1':return 0      # CI: the installed program renames the folder and stops
    from sc_copilot.desktop import main
    return main()


def show_failure(kind):
    """The installed app has no console, so without this a failed start looks like nothing happened."""
    advice=('Your saved records file looks damaged. Nexus has not changed it. Keep a copy before you try anything else.' if kind=='DatabaseError' else
            'Restart your PC and try again. Your saved records have not been removed.')
    from sc_copilot import data_home
    text=f'Nexus could not start ({kind}).\n\n{advice}\n\nThe data folder is {data_home.locate().name} inside %LOCALAPPDATA%.'
    try:
        from PySide6.QtWidgets import QApplication,QMessageBox
        app=QApplication.instance() or QApplication([])
        QMessageBox.critical(None,'Nexus could not start',text)
    except Exception:pass   # Qt itself may be what failed; startup-error.log still has the type


if __name__=='__main__':
    try:
        raise SystemExit(launch())
    except Exception as exc:
        # Exception type only: messages and stack traces can include personal paths or data.
        try:
            from sc_copilot import data_home
            root=Path(os.environ.get('SC_COPILOT_DATA') or data_home.locate())
            root.mkdir(parents=True,exist_ok=True)
            (root/'startup-error.log').write_text('Startup failure: '+type(exc).__name__+'\n',encoding='utf-8')
        except OSError:pass
        if not any(os.environ.get(name)=='1' for name in ('SC_COPILOT_SMOKE','SC_COPILOT_UPGRADE_SMOKE','SC_COPILOT_MOVE_SMOKE')):show_failure(type(exc).__name__)
        raise SystemExit(1)
