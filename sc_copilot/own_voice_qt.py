"""Settings > Voice > Your own voices: add a voice from a short recording, choose it, delete it."""
from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox,QPushButton
from . import pocket_setup,pocket_voice,voice_cloud
from .core import DATA
from .wheel_guard import PageComboBox

RECORD_SECONDS=20
SCRIPT=('The route is set and all systems are green. We should reach the station in about four minutes. '
        'Fuel is a little low, so I would top up before the next jump. Whenever you are ready, we can head out.')
PERMISSION=('Is this your own voice, or has the person whose voice it is clearly agreed to you copying it?\n\n'
            'Do not add the voice of anyone else: no actors, streamers or other people without their permission, '
            'and never to pass off speech as theirs.')


def build(window,form,chosen,warnings=False):
    """Add the controls to the voice form and set ``window.own_voice`` and ``window.own_voice_warnings``."""
    from .desktop import WrappedNote
    from .settings_qt import Switch
    from .sections_qt import heading
    form.addRow(heading('Your own voices (from a recording)'))
    window.own_voice=PageComboBox();fill(window,chosen);form.addRow('Ship computer speaks with',window.own_voice)
    window.own_voice.currentIndexChanged.connect(lambda _:window.stop_speech())
    window.own_voice_warnings=Switch('Say warnings in your own voice too (instead of the acted recordings)')
    window.own_voice_warnings.setChecked(warnings);form.addRow(window.own_voice_warnings)
    window.own_voice_warnings.toggled.connect(lambda _:window.stop_speech())
    for label,action,busy in ((f'Download voice copying (internet, about {pocket_setup.SIZE_MB} MB)',download,True),
                              (f'Record a new voice ({RECORD_SECONDS} seconds)',record,True),
                              ('Add a voice from a WAV file',from_file,False),
                              ('Test the chosen voice',test,False),
                              ('Delete the chosen voice',delete,False)):
        button=QPushButton(label);button.clicked.connect(lambda _=False,a=action:a(window));form.addRow(button)
        if busy:window.buttons.append(button)
    form.addRow(WrappedNote('Nexus can copy a voice from a short recording and speak with it on this PC. Use only your own voice, '
                            'or one you have clear permission to use. It needs Natural voice (Kokoro) on. It has no emotion or speed '
                            'setting; warnings stay in the acted recordings unless you switch that above, and crew members keep their own voices. '
                            'Choose a voice, then Save settings to keep it.'))


def fill(window,chosen):
    combo=window.own_voice;combo.blockSignals(True);combo.clear();combo.addItem('The Kokoro voice chosen above','')
    for key,name in pocket_voice.listing(DATA).items():combo.addItem(name,key)
    for key,name in voice_cloud.choices(DATA)['voices'].items():combo.addItem('ElevenLabs: '+name,voice_cloud.ELEVEN+key)
    combo.setCurrentIndex(max(0,combo.findData(chosen)));combo.blockSignals(False)


def ready(window):
    if pocket_setup.installed(pocket_setup.target(DATA)):return True
    window.settings_message('Download voice copying first (Settings > Voice).');return False


def download(window):
    text=(f'Download the Pocket TTS voice model (about {pocket_setup.SIZE_MB} MB) from Hugging Face into the Nexus data folder?\n\n'
          'It is Kyutai\'s model (CC BY 4.0), in an ONNX copy published by KevinAHM. Every file is checked against a pinned '
          'SHA-256 value. It then runs on this PC with no internet.\n\nChoosing Yes means you agree to Kyutai\'s terms:\n\n'+pocket_setup.TERMS)
    if QMessageBox.question(window,'Download voice copying',text)!=QMessageBox.StandardButton.Yes:return
    def finished(result):
        window.settings_message('Voice copying downloaded. Now record a voice or add a WAV file.' if result.startswith('POCKET_OK ') else result[:300])
    window.settings_message('Downloading voice copying…')
    if not window.run_job(lambda report:pocket_setup.run(DATA,report=report),finished,progress=window.settings_message,label='Voice copying download'):
        window.settings_message('Another operation is running. Try the download again when it finishes.')


def confirmed(window):
    return QMessageBox.question(window,'Whose voice is it?',PERMISSION,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes


def save_voice(window,samples):
    name,ok=QInputDialog.getText(window,'Name the voice','Name for this voice:')
    if not ok:return None
    try:key=pocket_voice.add(DATA,name,samples,confirmed=True)
    except (OSError,ValueError) as exc:
        window.settings_message(str(exc) if isinstance(exc,ValueError) else 'The voice could not be saved.');return None
    fill(window,key);window.stop_speech()
    window.settings_message('Voice added and chosen. Use Test the chosen voice, then Save settings to keep it.')
    return key


def from_file(window):
    if not ready(window) or not confirmed(window):return
    path,_=QFileDialog.getOpenFileName(window,'Choose a recording of the voice','','WAV recordings (*.wav)')
    if not path:return
    try:samples=pocket_voice.prepare(pocket_voice.read_wav(path))
    except (OSError,ValueError) as exc:
        window.settings_message(str(exc) if isinstance(exc,ValueError) else 'The file could not be read.');return
    save_voice(window,samples)


def capture(device,seconds=RECORD_SECONDS):
    """Record from the chosen microphone at the model's rate."""
    import sounddevice as sd
    from .voice import closed,opened,options
    stream=opened(sd.InputStream,samplerate=pocket_voice.SR,channels=1,dtype='float32',device=device,**options(sd,device,'input'))
    try:audio,_=stream.read(seconds*pocket_voice.SR)
    finally:closed(stream)
    return audio.reshape(-1)


def record(window):
    if ready(window):
        with window.hold_listening():start_recording(window)      # always listening would answer what is read out


def start_recording(window):
    if window.recorder.stream is not None or window.wake_armed:
        window.settings_message('The microphone is still in use. Wait until Nexus is done listening, then try again.');return
    if not confirmed(window):return
    if QMessageBox.question(window,'Record a voice',f'Press Yes, then read this aloud in your normal voice for {RECORD_SECONDS} seconds, in a quiet room:\n\n'+SCRIPT)!=QMessageBox.StandardButton.Yes:return
    window.stop_speech();device=window.mic.currentData()
    taken=[]                          # the job hands back text only, so the samples travel here
    def work(report):
        report(f'Recording for {RECORD_SECONDS} seconds. Read now.')
        try:taken.append(pocket_voice.prepare(capture(device)));return ''
        except ValueError as exc:return str(exc)
        except Exception as exc:return 'The microphone could not be recorded ('+type(exc).__name__+').'
    def finished(problem):
        if taken:save_voice(window,taken[0])
        else:window.settings_message(problem[:300])
    if not window.run_job(work,finished,progress=window.settings_message,label='Voice recording'):
        window.settings_message('Another operation is running. Try again when it finishes.')


def test(window):
    if not window.own_voice.currentData():window.settings_message('Choose one of your own voices first.');return
    if not window.own_voice.currentData().startswith(voice_cloud.ELEVEN) and not ready(window):return
    window.speak('Nexus online. Quantum drive is spooled and the route is plotted.')


def delete(window):
    key=window.own_voice.currentData()
    if not key:window.settings_message('Choose the voice to delete first.');return
    if key.startswith(voice_cloud.ELEVEN):window.settings_message('That voice is on your ElevenLabs account. Delete it there.');return
    name=window.own_voice.currentText()
    if QMessageBox.question(window,'Delete voice',f'Delete the voice "{name}" and its recording from this PC?')!=QMessageBox.StandardButton.Yes:return
    window.stop_speech()
    try:pocket_voice.remove(DATA,key)
    except (OSError,ValueError):window.settings_message('The voice could not be deleted.');return
    fill(window,'');window.settings_message('Voice deleted. Save settings to keep the Kokoro voice.')
