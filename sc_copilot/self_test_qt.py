"""Diagnostics > Run self-test: runs self_test on its own worker, so it can report what else is holding Nexus."""
from pathlib import Path
from PySide6.QtCore import QProcess


def busy_operations(window):
    """What is running right now, by name only. Read on the UI thread."""
    speech=getattr(window,'speech',None);neural=getattr(window,'neural',None);recorder=getattr(window,'recorder',None)
    waiting=getattr(window,'open_listening_only',None);listening=waiting is not None and bool(waiting())   # always-listening with nobody speaking holds nothing up
    checks=(('a question or background job',getattr(window,'worker',None) is not None),
            ('voice transcription',getattr(window,'voice_worker',None) is not None),
            ('microphone recording',recorder is not None and getattr(recorder,'stream',None) is not None and not listening),
            ('local reminders',getattr(window,'reminder_worker',None) is not None),
            ('resource monitor',getattr(window,'resource_worker',None) is not None),
            ('a game action',getattr(window,'action_worker',None) is not None),
            ('speech output',(speech is not None and speech.state()!=QProcess.ProcessState.NotRunning) or bool(neural is not None and neural.active)))
    return tuple(name for name,active in checks if active)


def inputs(window):
    from .self_test import Inputs
    from .settings import load
    try:settings=load(window.settings_path)
    except Exception:settings={}
    worker=getattr(window,'live_worker',None)
    private,gemini_key,openai_key,hints=hearing(window)
    return Inputs(private=private,gemini_key=gemini_key,openai_key=openai_key,hints=hints,kb=window.kb,model=window.model.text().strip(),voice=window.voice.text().strip(),rate=window.rate.value(),
                  volume=window.volume.value(),whisper_path=window.whisper_path.text().strip(),busy=busy_operations(window),
                  telemetry_connected=worker is not None and worker.isRunning(),live_state=getattr(window,'live_state',None),
                  passphrase=getattr(window,'telemetry_passphrase',None),settings=settings,session=session(window))


def hearing(window):
    """(private mode, saved Gemini key, saved OpenAI key, expected words). Private unless it can be shown to be off: then nothing is sent."""
    private,gemini,openai,hints=True,'','',()
    try:
        from .intelligence import preferences
        private=window.private_conversation.isChecked() or preferences(window.kb).get('private')=='on'
    except Exception:pass
    try:hints=window.listening_settings()[0][2]
    except Exception:pass
    if not private:
        from .core import DATA
        from .voice_cloud import key as saved_key
        try:gemini=saved_key(DATA,'google')
        except Exception:pass
        try:openai=saved_key(DATA,'openai')
        except Exception:pass
    return private,gemini,openai,hints


def session(window):
    """Live voice/AI state on the UI thread. Never raises: a missing widget just leaves the key out."""
    out={}
    def put(key,read):
        try:out[key]=read()
        except Exception:pass
    put('copilot_mode',lambda:window.copilot_button.isChecked())
    put('speak_replies',lambda:window.speak_replies.isChecked())
    put('speak_alerts',lambda:window.speak_alerts.isChecked())
    put('wake_listening',lambda:bool(window.background_wake_active()))
    put('whisper_selected',lambda:bool(window.whisper_path.text().strip()))
    try:
        from .intelligence import preferences,ai_own_gpu
        prefs=preferences(window.kb)
        out.update(performance=prefs.get('performance','light'),workload=prefs.get('workload','manual'),ai_own_gpu=ai_own_gpu(prefs))
    except Exception:pass
    return out


def work(values,data_dir,progress=None,desktop=None,**kwargs):
    """Run every check, fill play-test steps, save the scrubbed report (and a copy on the Desktop when given).
    Returns the text for the Diagnostics pane."""
    from . import bug_report,self_test
    results=self_test.run(values,progress=progress,**kwargs)
    try:filled=self_test.fill_playtest(data_dir/'playtest-results.json',results)
    except (OSError,ValueError):filled=[]
    text=self_test.summary(results,filled)
    try:
        body=self_test.render(self_test.report(results,values,filled),values.passphrase)
        name=self_test.default_name();path=bug_report.save(body,data_dir/'reports'/name)
        text+=f'\n\nReport saved: {path}'
    except (OSError,ValueError) as exc:
        return text+f'\n\nReport not saved ({type(exc).__name__}).'
    if desktop:
        try:
            if not Path(desktop).is_dir():raise FileNotFoundError
            text+=f'\nCopy on your Desktop: {bug_report.save(body,Path(desktop)/name)}'
        except (OSError,ValueError) as exc:text+=f'\nDesktop copy not saved ({type(exc).__name__}).'
    text+='\nDrop that file into the project chat. It has no passphrase, paths, chat or audio.'
    return text


def start(window):
    from .core import DATA
    from .desktop import Worker
    if getattr(window,'self_test_worker',None) is not None or window.closing:
        window.diagnostics.appendPlainText('A self-test is already running.');return False
    values=inputs(window)
    window.tabs.setCurrentIndex(window.tabs.indexOf(window.diagnostics_page)) if hasattr(window,'diagnostics_page') else None
    window.diagnostics.setPlainText('Self-test started. It sends no game actions. It checks this PC; with a Gemini or OpenAI key saved it ends by comparing Whisper with '
                                    'them on up to 200 computer-made sentences. That uses most of a free Gemini day, costs a few cents on OpenAI and '
                                    'can take 15 minutes.')
    import threading
    window.self_test_cancel=cancel=threading.Event()  # set on close: remaining checks are skipped
    from PySide6.QtCore import QStandardPaths
    desktop=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)  # follows OneDrive redirection
    worker=Worker(lambda progress:work(values,DATA,progress,desktop=desktop,cancel=cancel),reports_progress=True)
    worker.progress.connect(window.diagnostics.appendPlainText)
    worker.done.connect(lambda text:window.diagnostics.appendPlainText('\n'+text) if not window.closing else None)
    def finished():
        window.self_test_worker=None;worker.deleteLater()
        if hasattr(window,'self_test_button'):window.self_test_button.setEnabled(True)
    worker.finished.connect(finished)
    window.self_test_worker=worker
    if hasattr(window,'self_test_button'):window.self_test_button.setEnabled(False)
    worker.start();return True
