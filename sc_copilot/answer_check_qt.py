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
    return text+saved(answer_check.report(results,model=model,secrets=secrets),answer_check.default_name(),data_dir,desktop,secrets,'these fixed questions and the replies')


def work_long(path,model,data_dir,progress,cancel,hearing=None,voice=('',0,80),desktop=None,callsign=''):
    """The long voice check (voice_sweep): hearing is (transcriber, (Whisper folder, threads, words to expect)), or None."""
    import tempfile,time
    from . import answer_check,bug_report,keep_awake,voice_sweep
    note='';hear=None
    with tempfile.TemporaryDirectory(prefix='nexus-voice-check-') as folder:
        if hearing is not None:
            transcriber,(whisper,threads,terms)=hearing
            def hear(sentence,pace=0):
                name,rate,volume=voice
                return transcriber.transcribe(voice_sweep.speak(sentence,folder,name,max(-10,min(10,rate+pace)),volume),whisper,cpu_threads=threads,vocabulary=terms)
            try:hear(voice_sweep.cases()[0][2])
            except Exception as exc:hear=None;note=f'The voice part did not start ({type(exc).__name__}), so only the written words were checked. Run the self-test to see why.\n'
        else:note='Checked the written words only: the voice part needs Windows and a Whisper folder in Settings > Listening.\n'
        if note:progress(note.strip())
        secrets=bug_report.known_secrets()+((callsign,) if len(callsign)>=3 else ())
        partial=Path(data_dir)/'reports'/'Nexus-voice-check-unfinished.json'
        def keep(done):
            try:
                body=answer_check.render(voice_sweep.report(done,model=model,spoken=hear is not None,secrets=secrets),secrets)
                partial.unlink(missing_ok=True);bug_report.save(body,partial)
            except (OSError,ValueError):pass
        with keep_awake.awake() as held:                      # the owner leaves it to run overnight
            if held:progress('Your PC will not go to sleep until the check ends. The screen may still turn off.')
            results=voice_sweep.check(path,hear=hear,model=model,progress=progress,cancel=cancel,extras=True,
                                      seconds=voice_sweep.SECONDS,seed=int(time.time()),keep=keep,paces=voice_sweep.PACES)
    text=('Stopped early.\n' if cancel.is_set() else '')+note+voice_sweep.summary(results)
    value=voice_sweep.report(results,model=model,spoken=hear is not None,secrets=secrets)
    where=saved(value,voice_sweep.default_name(),data_dir,desktop,secrets,'these test sentences, what was heard and the replies')
    if 'Report saved:' in where:
        try:partial.unlink(missing_ok=True)
        except OSError:pass
    return text+where


def saved(value,name,data_dir,desktop,secrets,holds):
    """Write the report, with a copy on the Desktop, and say where."""
    from . import answer_check,bug_report
    text=''
    try:
        body=answer_check.render(value,secrets)
        text+=f'\n\nReport saved: {bug_report.save(body,Path(data_dir)/"reports"/name)}'
    except (OSError,ValueError) as exc:return f'\n\nReport not saved ({type(exc).__name__}).'
    if desktop:
        try:
            if not Path(desktop).is_dir():raise FileNotFoundError
            text+=f'\nCopy on your Desktop: {bug_report.save(body,Path(desktop)/name)}'
        except (OSError,ValueError) as exc:text+=f'\nDesktop copy not saved ({type(exc).__name__}).'
    return text+f'\nDrop that file into the project chat. It holds {holds}, not your own chat.'


def start(window,long=False):
    """Start a check, or stop the one that is running."""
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
    window.diagnostics.setPlainText(('Long voice check: runs for about five hours. The Windows voice reads sentences, without sound, and Whisper hears them: first the fixed list, then questions about the names in your records, and once those are done, the same again read faster and slower. You can walk away; only problems are listed. ' if long
                                     else 'Checking answers. The records take under a minute, then your AI model answers about 25 questions. ')+
                                    'Nothing is saved to your chat history and no game action is sent. Press either check button again to stop.')
    window.self_test_cancel=cancel=threading.Event();window.answer_check_running=True
    path,model=window.kb.path,window.model.text().strip()
    try:callsign=preferences(window.kb).get('callsign','')
    except Exception:callsign=''
    desktop=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    run=lambda progress:work(path,model,DATA,progress,cancel,desktop=desktop,callsign=callsign)
    if long:
        import sys
        heard=window.listening_settings()[0];voice=(window.voice.text().strip(),window.rate.value(),window.volume.value())
        hearing=(window.transcriber,heard) if sys.platform=='win32' and heard[0] else None
        run=lambda progress:work_long(path,model,DATA,progress,cancel,hearing=hearing,voice=voice,desktop=desktop,callsign=callsign)
    worker=Worker(run,reports_progress=True)
    worker.progress.connect(window.diagnostics.appendPlainText)
    worker.done.connect(lambda text:window.diagnostics.appendPlainText('\n'+text) if not window.closing else None)
    def finished():
        window.self_test_worker=None;window.answer_check_running=False;worker.deleteLater()
        if hasattr(window,'self_test_button'):window.self_test_button.setEnabled(True)
    worker.finished.connect(finished)
    window.self_test_worker=worker
    if hasattr(window,'self_test_button'):window.self_test_button.setEnabled(False)
    worker.start();return True
