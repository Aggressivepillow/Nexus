"""Settings rows for the small choices in everyday.py and whats_new.py, the Audio devices and Star Citizen pages, and what they do.

Window.everyday. Each choice is saved the moment it changes; Save settings keeps them too, because it only replaces the settings it holds.
"""
import random
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFileDialog,QLabel,QLineEdit,QPushButton

from . import everyday,whats_new
from .release import VERSION
from .settings_qt import Chips,Fold,Slider,Switch

LISTEN_MS=3000


class Everyday:
    def __init__(self,owner,settings,data_dir):
        self.owner=owner;self.data=data_dir;self.settings=settings;self.words=settings['own_words'];self.phrases=settings['stop_phrases'];self.recorder=None;self.slow_token=None
        owner.stop_listener.phrases=tuple(self.phrases);owner.stop_listener.sensitivity=settings['mic_sensitivity']
        self.updated=not settings['whats_new_seen'] and not owner.first_start      # an install from before the notes existed

    def switch(self,key,text,tip=''):
        made=Switch(text);made.setChecked(self.settings[key]);made.setToolTip(tip);made.toggled.connect(lambda on:self.owner.remember_choice(key,on));return made

    # Rows ---------------------------------------------------------------------------------------------------------------
    def listening(self,form):
        """Under "Microphone and listening"."""
        owner=self.owner
        self.sensitivity=Slider(0,100,self.settings['mic_sensitivity'],'%',5,{50:'Normal'});self.sensitivity.setToolTip('Higher hears a softer voice and more background noise. Lower ignores more noise.')
        self.sensitivity.valueChanged.connect(self.sensed);form.addRow('Microphone sensitivity',self.sensitivity)
        self.longest=Slider(5,25,self.settings['longest_speech'],' s');self.longest.setToolTip('Always listening stops and answers after this long, even when you are still talking.')
        self.longest.valueChanged.connect(lambda v:owner.remember_choice('longest_speech',v));form.addRow('Longest sentence',self.longest)
        self.stops=Chips(self.phrases,everyday.phrases,'Type a phrase and press Enter','Use 3 to 40 letters, not one that is there already, and 12 at most.');self.stops.changed.connect(self.stop_words)
        form.addRow('Also stop talking when I say',self.stops)

    def devices(self,form,heading):
        """The Audio devices page. The two lists themselves belong to the window."""
        owner=self.owner;form.addRow(heading('Microphone'));form.addRow('Microphone',owner.mic)
        refresh=QPushButton('Refresh microphones');refresh.clicked.connect(lambda:owner.refresh_mics(True));form.addRow(refresh)
        self.mic_test=QPushButton('Test microphone');self.mic_test.clicked.connect(self.listen);form.addRow(self.mic_test)
        self.mic_note=QLabel('Records three seconds, says how loud it was and throws it away.');self.mic_note.setWordWrap(True);form.addRow(self.mic_note)
        form.addRow(heading('Speaker'));form.addRow('Speaker for Kokoro and Piper',owner.audio_output)
        again=QPushButton('Refresh speakers');again.clicked.connect(lambda:owner.refresh_outputs(True));form.addRow(again)
        test=QPushButton('Test speaker');test.clicked.connect(lambda:owner.speak('This is your speaker. I am coming through here.'));form.addRow(test)
        form.addRow(Fold('Why does the Windows voice ignore this?','Windows plays its own voices on its default device. Change that in Windows under Sound, or use the Kokoro voice.'))
        for key,box in (('mic_name',owner.mic),('speaker_name',owner.audio_output)):box.activated.connect(lambda _,key=key,box=box:owner.remember_choice(key,'' if box.currentData() is None else self.name(box.currentText())))

    def game(self,form,heading):
        """Top of the Star Citizen page."""
        form.addRow(heading('Game folder'));self.folder=QLabel('Looking for Star Citizen…');self.folder.setWordWrap(True);self.folder.setObjectName('gameFolder');form.addRow(self.folder)
        choose=QPushButton('Choose folder');choose.clicked.connect(self.choose_folder);form.addRow(choose)
        look=QPushButton('Look again');look.clicked.connect(self.show_folder);form.addRow(look)
        form.addRow(Fold('What does Nexus read there?','The log the game writes while you play, your exported key bindings and flight stick order, and the text file StarStrings changes. '
                         'It never reads the game\'s memory, and it only writes there when you install or restore StarStrings yourself.'))

    def names(self,form,heading):
        form.addRow(heading('Names and words'))
        self.own=Chips(self.words,everyday.words,'Type a name and press Enter, for example Quantanium','Use 2 to 64 letters or digits, not one that is there already, and 20 at most.');self.own.changed.connect(self.own_words)
        form.addRow('Names I should recognise when you speak',self.own)
        say=QPushButton('How names are said');say.clicked.connect(self.owner.edit_pronunciations);form.addRow(say)

    def answers(self,form):
        self.slow=self.switch('slow_line','Say a short line when an answer takes a while','For answers from the AI model with the Kokoro voice, after about four seconds.');form.addRow(self.slow)

    def model(self,form):
        self.sizes=self.switch('answer_stats','Show size and speed under each AI answer','How many tokens the model read and wrote, and how fast.');form.addRow(self.sizes)

    def display(self,form,heading):
        form.addRow(heading('Privacy on screen'));self.hide=self.switch('hide_private','Hide my callsign, home, folders and ChatGPT account on screen');self.hide.toggled.connect(self.cover);form.addRow(self.hide)
        note=QLabel('For streaming. It covers the chat, the results box and the settings fields. Nexus can still say your callsign out loud, and the game shows what it shows.');note.setWordWrap(True);form.addRow(note)

    def updates(self,form,heading):
        form.addRow(heading("What's new"));self.news=self.switch('whats_new','Tell me what is new after an update');form.addRow(self.news)
        show=QPushButton("Show what's new");show.clicked.connect(lambda:self.tell(whats_new.news('')));form.addRow(show)

    # Listening ----------------------------------------------------------------------------------------------------------
    def sensed(self,value):self.owner.stop_listener.sensitivity=value;self.owner.remember_choice('mic_sensitivity',value)
    def stop_words(self,values):self.phrases=values;self.owner.stop_listener.phrases=tuple(values);self.owner.remember_choice('stop_phrases',values)
    def own_words(self,values):self.words=values;self.owner.remember_choice('own_words',values)

    def listen(self):
        owner=self.owner
        if self.recorder is not None:return
        if owner.capturing() or owner.voice_worker is not None or owner.talking():self.mic_note.setText('Wait until I am done listening or talking, then try again.');return
        from .voice import Recorder
        owner.listening_hold+=1
        if not owner.stop_wake():owner.listening_hold-=1;self.mic_note.setText('The microphone is still in use. Try again.');return
        recorder=Recorder()
        try:recorder.start(owner.mic.currentData())
        except Exception as exc:owner.listening_hold-=1;self.mic_note.setText('Microphone unavailable: '+type(exc).__name__);return
        self.recorder=recorder;self.mic_test.setEnabled(False);self.mic_note.setText('Say something now…');QTimer.singleShot(LISTEN_MS,owner,self.heard)

    def heard(self):
        recorder,self.recorder=self.recorder,None
        if recorder is None:return
        from .voice_training import audio_metrics
        try:pcm=recorder.stop();text=everyday.level(audio_metrics(pcm)) if pcm else 'Nothing came in. Check that the right microphone is picked and not muted.'
        except Exception as exc:text='The test did not work: '+type(exc).__name__
        self.owner.listening_hold-=1;self.mic_test.setEnabled(True);self.mic_note.setText(text)

    def close(self):
        recorder,self.recorder=self.recorder,None
        if recorder is not None:
            try:recorder.stop()
            except Exception:pass

    # Devices ------------------------------------------------------------------------------------------------------------
    @staticmethod
    def name(label):
        """The device's name without its number, which changes when something is plugged in."""
        number,_,rest=label.partition(': ');return rest if number.isdigit() and rest else label

    def start(self):
        """Once the window is up: pick the remembered devices, and tell what is new."""
        owner=self.owner
        if owner.closing:return
        self.show_folder()
        for key,box,refresh in (('mic_name',owner.mic,owner.refresh_mics),('speaker_name',owner.audio_output,owner.refresh_outputs)):
            wanted=self.settings[key]
            if not wanted:continue
            refresh();at=next((i for i in range(1,box.count()) if self.name(box.itemText(i))==wanted),0);box.setCurrentIndex(at)
            if not at and key=='mic_name':owner.sound.missing=wanted      # picked again when it is plugged in
            if not at and key=='speaker_name':owner.sound.speaker=wanted
            if not at:owner.voice_status.setText(f'{"Microphone" if key=="mic_name" else "Speaker"} not found: {wanted}. Using the Windows default.')
        owner.mic.activated.connect(lambda _:owner.sound.chosen());owner.audio_output.activated.connect(lambda _:setattr(owner.sound,'speaker',''))
        seen=self.settings['whats_new_seen']
        if seen!=VERSION:
            if self.news.isChecked():self.tell(whats_new.news(seen or (whats_new.BEFORE if self.updated else '')))
            owner.remember_choice('whats_new_seen',VERSION)

    def tell(self,found):
        self.owner.output.appendPlainText(whats_new.text(found) if found else 'There are no notes for this version.')
        if self.owner.settings_sections.isVisible():self.owner.tabs.setCurrentIndex(0)      # the notes are in the chat

    # Game folder ----------------------------------------------------------------------------------------------------------
    def show_folder(self):
        from .starstrings import load_state,resolve_game_dir
        try:folder,how=resolve_game_dir(load_state(self.data))
        except (OSError,ValueError):folder=how=None
        found=folder is not None;self.folder.setText(('Found: '+self.covered(str(folder))) if found else 'Star Citizen was not found. Choose its LIVE folder.')
        self.folder.setProperty('found',found);self.folder.style().unpolish(self.folder);self.folder.style().polish(self.folder)

    def choose_folder(self):
        from . import starstrings
        path=QFileDialog.getExistingDirectory(self.owner,'Choose the Star Citizen LIVE folder (or the StarCitizen folder above it)')
        if not path:return
        try:starstrings.set_option(self.data,'game_dir',path)
        except (OSError,ValueError) as exc:self.folder.setText(str(exc) if isinstance(exc,ValueError) else f'Folder not saved ({type(exc).__name__}).');return
        feed=self.owner.reactions;feed.reader=None;feed.looked=None;feed.show_status();self.show_folder()

    # Privacy --------------------------------------------------------------------------------------------------------------
    def secrets(self):
        home=Path.home();owner=self.owner
        plan=getattr(owner,'chatgpt',None)
        return (plan.plan.session.email if plan is not None else '',owner.callsign.text(),owner.home_location.text(),str(home),home.as_posix(),home.name)
    def covered(self,text):
        hide=getattr(self,'hide',None)      # other cards may ask before this page is built; cover() then brings them up to date
        return everyday.cover(text,self.secrets()) if hide is not None and hide.isChecked() else text
    def cover(self,on):
        owner=self.owner;mode=QLineEdit.EchoMode.Password if on else QLineEdit.EchoMode.Normal
        for field in (owner.callsign,owner.home_location,owner.whisper_path,owner.piper_executable,owner.piper_model,*owner.piper_personas.values()):field.setEchoMode(mode)
        for box in (owner.output,owner.diagnostics):
            box.cover=self.covered;box.draft=not on
            if on:self.wipe(box)
        self.show_folder()
        if getattr(owner,'chatgpt',None) is not None:owner.chatgpt.show()
    def wipe(self,box):
        """Cover what is on screen already. The cards and bold text stay as they are."""
        block=box.document().firstBlock()
        while block.isValid():
            text=block.text();new=everyday.cover(text,self.secrets())
            if new!=text:cursor=QTextCursor(block);cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock,QTextCursor.MoveMode.KeepAnchor);cursor.insertText(new)
            block=block.next()

    # Answers ----------------------------------------------------------------------------------------------------------------
    def size(self,metrics):
        text=everyday.stats(metrics[-1]) if metrics and self.sizes.isChecked() else ''
        if text:self.owner.output.appendPlainText(text)

    def waiting(self,cancel):
        """An answer was sent to the model. Say a short line if it is slow; the answer follows on in the same breath."""
        if not self.slow.isChecked() or self.owner.stream_sentences is None:return
        token=self.owner.stream_token;QTimer.singleShot(everyday.SLOW_MS,self.owner,lambda:self.still_waiting(cancel,token))
    def still_waiting(self,cancel,token):
        owner=self.owner
        if owner.closing or cancel.is_set() or token!=owner.stream_token or owner.stream_sentences is None or owner.stream_speaking or owner.talking():return
        if owner.begin_stream():
            line=random.choice(everyday.SLOW);owner.stream_filler=True;owner.kokoro.add(line);owner.spoken_text+=' '+line
