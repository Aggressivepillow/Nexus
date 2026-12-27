"""Settings > Voice > Online voices: paste a key, choose who hears, load ElevenLabs voices, and the thinking sound."""
import json

from PySide6.QtWidgets import QInputDialog,QLineEdit,QMessageBox,QPushButton

from . import own_voice_qt,voice_cloud
from .core import DATA
from .wheel_guard import PageComboBox

ABOUT=('Optional, on your own accounts and bills. Keys are stored encrypted for your Windows user. ElevenLabs is sent what Nexus says '
       'aloud, which can include your money, cargo and what you asked; warnings stay with the voice on this PC. Online hearing sends '
       'recordings to the selected provider when you hold Talk or this PC hears Nexus or a crew name. With hints on, it can also send '
       'game names, custom vocabulary and your character name before typed review. Google may use free-tier '
       'recordings to improve its products. Nothing is sent in private mode. To speak with an ElevenLabs voice, load your voices, '
       'then pick one under "Ship computer speaks with" and save. Natural voice (Kokoro) must be on.')


def build(window,form,settings):
    from .desktop import WrappedNote
    from .settings_qt import Switch
    from .sections_qt import heading
    form.addRow(heading('Online voices (your own keys)'));form.addRow(WrappedNote(ABOUT))
    window.hearing=PageComboBox()
    for label,value in (('This PC (free, private)','pc'),('OpenAI (paid)','openai'),('Google Gemini','google')):window.hearing.addItem(label,value)
    window.hearing.setCurrentIndex(window.hearing.findData(voice_cloud.choices(DATA)['hearing']));form.addRow('Turn speech into text with',window.hearing)
    window.hearing.activated.connect(lambda _:choose_hearing(window))
    for service,name in voice_cloud.SERVICES.items():
        button=QPushButton(f'Paste your {name} key');button.clicked.connect(lambda _=False,s=service:paste_key(window,s));form.addRow(button)
    voices=QPushButton('Load my ElevenLabs voices');voices.clicked.connect(lambda:load_voices(window));form.addRow(voices);window.buttons.append(voices)
    gone=QPushButton('Delete all online keys');gone.clicked.connect(lambda:forget(window));form.addRow(gone)
    window.thinking_sound=Switch('Play a soft sound while Nexus is thinking');window.thinking_sound.setChecked(settings['thinking_sound']);form.addRow(window.thinking_sound)


def choose_hearing(window):
    value=window.hearing.currentData()
    if value!='pc' and not voice_cloud.key(DATA,value):
        window.settings_message(f'Paste your {voice_cloud.SERVICES[value]} key first.');value='pc';window.hearing.setCurrentIndex(0)
    try:voice_cloud.choose(DATA,hearing=value)
    except OSError:window.settings_message('That choice could not be saved.')


def paste_key(window,service):
    name=voice_cloud.SERVICES[service]
    text,ok=QInputDialog.getText(window,f'{name} key',f'Paste your {name} API key. It is stored encrypted on this PC.',QLineEdit.EchoMode.Password)
    if not ok or not text.strip():return
    try:voice_cloud.save_key(DATA,service,text)
    except ValueError as exc:window.settings_message(str(exc));return
    except OSError:window.settings_message('The key could not be stored encrypted, so it was not saved.');return
    window.settings_message(f'{name} key saved.')


def load_voices(window):
    api_key=voice_cloud.key(DATA,'elevenlabs')
    if not api_key:window.settings_message('Paste your ElevenLabs key first.');return
    if window.private_conversation.isChecked():window.settings_message('Private mode is on, so nothing is sent.');return
    def work():
        try:return json.dumps(voice_cloud.eleven_voices(api_key))
        except (OSError,ValueError):return ''
    def finished(result):
        try:found=json.loads(result)
        except ValueError:found=None
        if not found or not isinstance(found,dict):window.settings_message('ElevenLabs did not give a voice list. Check the key and your connection.');return
        try:voice_cloud.choose(DATA,voices=found)
        except OSError:window.settings_message('The voice list could not be saved.');return
        own_voice_qt.fill(window,window.own_voice.currentData() or '');window.settings_message(f'{len(found)} ElevenLabs voices added to the voice list.')
    if not window.run_job(work,finished,label='ElevenLabs voices'):window.settings_message('Another operation is running. Try again when it finishes.')


def forget(window):
    if QMessageBox.question(window,'Delete online keys','Delete every saved online voice key and go back to hearing on this PC?')!=QMessageBox.StandardButton.Yes:return
    window.stop_speech()
    try:voice_cloud.forget(DATA)
    except OSError:window.settings_message('The keys could not be deleted.');return
    window.hearing.setCurrentIndex(0);own_voice_qt.fill(window,'');window.settings_message('Online keys deleted.')
