"""Diagnostics > Check answers: runs answer_check on the self-test's worker slot, so closing Nexus stops it too."""
from pathlib import Path


def work(path,model,data_dir,progress,cancel,desktop=None,callsign=''):
    """Both parts, then the scrubbed report (and a copy on the Desktop). Returns the text for the Diagnostics pane."""
    from . import answer_check,bug_report
    results=answer_check.check_sources(path,progress=progress,cancel=cancel)
    if not cancel.is_set():
        progress('Records done. Now asking your AI model, one question at a time. Press Check answers again to stop.')
        asked=answer_check.check_model(path,model,progress=progress,cancel=cancel);results+=asked
        # With no answer from Ollama every wording would count as not understood.
        if not cancel.is_set() and any(r['status']!=answer_check.SKIP for r in asked):results+=answer_check.check_sayings(path,model,progress=progress,cancel=cancel)
    text=('Stopped early.\n' if cancel.is_set() else '')+answer_check.summary(results)
    secrets=bug_report.known_secrets()+((callsign,) if len(callsign)>=3 else ())
    try:
        body=answer_check.render(answer_check.report(results,model=model,secrets=secrets),secrets)
        name=answer_check.default_name();text+=f'\n\nReport saved: {bug_report.save(body,Path(data_dir)/"reports"/name)}'
    except (OSError,ValueError) as exc:return text+f'\n\nReport not saved ({type(exc).__name__}).'
    if desktop:
        try:
            if not Path(desktop).is_dir():raise FileNotFoundError
            text+=f'\nCopy on your Desktop: {bug_report.save(body,Path(desktop)/name)}'
        except (OSError,ValueError) as exc:text+=f'\nDesktop copy not saved ({type(exc).__name__}).'
    return text+'\nDrop that file into the project chat. It holds these fixed questions and the replies, not your own chat.'


def start(window):
    """Start the check, or stop it when it is already running."""
    import threading
    from PySide6.QtCore import QStandardPaths
    from .core import DATA
    from .desktop import Worker
    from .intelligence import preferences
    if window.closing:return False
    if getattr(window,'self_test_worker',None) is not None:
        if getattr(window,'answer_check_running',False):
            window.self_test_cancel.set();window.diagnostics.appendPlainText('Stopping after this question.')
        else:window.diagnostics.appendPlainText('A self-test is running. Try again when it is done.')
        return False
    if hasattr(window,'diagnostics_page'):window.tabs.setCurrentIndex(window.tabs.indexOf(window.diagnostics_page))
    window.diagnostics.setPlainText('Checking answers. The records take under a minute, then your AI model answers about 25 questions. '
                                    'Nothing is saved to your chat history and no game action is sent.')
    window.self_test_cancel=cancel=threading.Event();window.answer_check_running=True
    path,model=window.kb.path,window.model.text().strip()
    try:callsign=preferences(window.kb).get('callsign','')
    except Exception:callsign=''
    desktop=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    worker=Worker(lambda progress:work(path,model,DATA,progress,cancel,desktop=desktop,callsign=callsign),reports_progress=True)
    worker.progress.connect(window.diagnostics.appendPlainText)
    worker.done.connect(lambda text:window.diagnostics.appendPlainText('\n'+text) if not window.closing else None)
    def finished():
        window.self_test_worker=None;window.answer_check_running=False;worker.deleteLater()
        if hasattr(window,'self_test_button'):window.self_test_button.setEnabled(True)
    worker.finished.connect(finished)
    window.self_test_worker=worker
    if hasattr(window,'self_test_button'):window.self_test_button.setEnabled(False)
    worker.start();return True
