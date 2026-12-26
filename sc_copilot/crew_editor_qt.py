"""Settings > Crew: add, change and remove crew members. Rules and storage are in crew_members.py, who answers in controller_qt.py.

CrewEditor fills the page with cards and saves its own changes: with Save, with Save settings, and by itself when the player picks somebody else or
leaves the page. The traffic controller is in the list too: they can get another name, voice and story or go off duty, but always keep their job.
"""
import sqlite3
from dataclasses import replace

from pathlib import Path

from PySide6.QtCore import QEvent,QObject,QSize,Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFileDialog,QHBoxLayout,QInputDialog,QLabel,QLineEdit,QListWidget,QMessageBox,QPlainTextEdit,QPushButton,QSizePolicy,QWidget

from . import crew_members as crew,crew_skills
from .controller_qt import SAMPLE
from .kokoro_voice import VOICES
from .own_character import DEFAULT_MANNER,LIMITS,MANNERS
from .sections_qt import heading
from .settings_qt import Flow,Switch
from .wheel_guard import PageComboBox

FACE=44
ROWS=5          # people below each other before the list scrolls by itself


class CrewList(QListWidget):
    """Everyone as tiles, as many beside each other as fit, and as tall as it needs to be."""
    def __init__(self):
        super().__init__();self.setObjectName('crewList');self.setAccessibleName('Your crew');self.setIconSize(QSize(FACE,FACE));self.setWordWrap(True);self.setUniformItemSizes(True)
        self.setFlow(QListWidget.Flow.LeftToRight);self.setWrapping(True);self.setResizeMode(QListWidget.ResizeMode.Adjust);self.setMovement(QListWidget.Movement.Static)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.setTextElideMode(Qt.TextElideMode.ElideRight);self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    def fit(self):
        fm=self.fontMetrics();tall=max(FACE,fm.lineSpacing()*2)+18;room=self.viewport().width()-4
        across=max(1,room//(FACE+fm.averageCharWidth()*17+24));rows=-(-max(1,self.count())//across);tile=QSize(max(60,room//across),tall)
        for i in range(self.count()):self.item(i).setSizeHint(tile-QSize(6,6))
        if tile!=self.gridSize():self.setGridSize(tile)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if rows>ROWS else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rim=self.height()-self.viewport().height();self.setFixedHeight(min(rows,ROWS)*tall+(rim if 0<=rim<=40 else 14)+4)      # before it is shown the difference means nothing
        if rows<=ROWS:self.verticalScrollBar().setValue(0)
    def resizeEvent(self,event):super().resizeEvent(event);self.fit()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange,QEvent.Type.StyleChange):self.fit()


class CrewEditor(QObject):
    def __init__(self,owner,page):
        super().__init__(owner);self.owner=owner;self.page=page;self.people=[];self.row=-1;self.filling=False;self.turn=0;self.said=''
        def note(text=''):
            from .desktop import WrappedNote
            made=WrappedNote(text);made.setObjectName('cardNote');page.addRow(made);return made
        page.addRow(heading('Your crew'))
        note('Call them by name or job: "Mira, how are my shields?" or "Engineer, ...". The traffic controller handles landing calls. Anything else is answered by your ship computer.')
        self.list=CrewList();self.list.currentRowChanged.connect(self.choose);page.addRow(self.list)
        self.add_button=self.button('Add someone',self.add);page.addRow(self.add_button)
        self.remove_button=self.button('Remove',self.remove);page.addRow(self.remove_button)

        self.title_row=heading('Name and voice');page.addRow(self.title_row)
        self.on=Switch('On duty');page.addRow(self.on)
        face=QWidget();face.setObjectName('cardButtons');row=QHBoxLayout(face);row.setContentsMargins(0,0,0,0);row.setSpacing(14)
        self.portrait=QLabel();self.portrait.setFixedSize(72,72);self.portrait.setAccessibleName('Their picture');row.addWidget(self.portrait)
        holder=QWidget();holder.setObjectName('cardButtons');flow=Flow(holder);row.addWidget(holder,1)
        self.picture_button=self.button('Choose a picture',self.pick_picture);flow.addWidget(self.picture_button)
        self.draw_button=self.button('Draw a face (OpenAI, paid)',self.draw_picture);flow.addWidget(self.draw_button)
        self.plain_button=self.button('Remove picture',self.drop_picture);flow.addWidget(self.plain_button);page.addRow(face)
        self.name=QLineEdit();self.name.setMaxLength(LIMITS['name']);self.name.setPlaceholderText('For example Mira');page.addRow('Name',self.name)
        self.job=self.combo((key,value[0]) for key,value in crew.JOBS.items());page.addRow('Job',self.job)
        self.title=QLineEdit();self.title.setMaxLength(crew.MAX_TITLE);self.title.setPlaceholderText('For example Bounty hunter');page.addRow('Name of the job',self.title)
        self.voice=self.combo(VOICES.items());page.addRow('Voice',self.voice);self.form=page.cards[-1].form
        self.about=note()
        self.hear_button=self.button('Hear them',self.hear);page.addRow(self.hear_button)
        self.example_button=self.button('Fill in an example',self.example);page.addRow(self.example_button)

        page.addRow(heading('Attitude and story'))
        self.attitude=QPlainTextEdit();self.attitude.setPlaceholderText('How they talk and treat you');self.attitude.setFixedHeight(96)
        self.backstory=QPlainTextEdit();self.backstory.setPlaceholderText('Where they come from and what they have been through');self.backstory.setFixedHeight(150)
        for name,field in (('Attitude',self.attitude),('Backstory',self.backstory)):field.setTabChangesFocus(True);page.addRow(name,field)
        words=page.cards[-1].form;self.attitude_count,self.backstory_count=(words.labelForField(field) for field in (self.attitude,self.backstory))
        self.manner=self.combo((key,value[0]) for key,value in MANNERS.items());page.addRow('Quick replies',self.manner)

        page.addRow(heading('What they can do'));self.skills_note=note();self.skills={}
        for key,(title,what,*_) in crew_skills.SKILLS.items():self.skills[key]=Switch(f'{title}: {what}');page.addRow(self.skills[key])
        self.save_button=self.button('Save',self.store);self.save_button.setProperty('primary',True);page.addRow(self.save_button)
        self.undo_button=self.button('Undo changes',self.undo);page.addRow(self.undo_button)
        for signal in (self.name.textChanged,self.title.textChanged,self.attitude.textChanged,self.backstory.textChanged,self.job.currentIndexChanged,
                       self.voice.currentIndexChanged,self.manner.currentIndexChanged,self.on.toggled,*(s.toggled for s in self.skills.values())):signal.connect(self.refresh)
        self.reload();page.installEventFilter(self)
        owner.crew.enabled.toggled.connect(self.elsewhere);owner.crew.voices.currentIndexChanged.connect(self.elsewhere)      # "controller off" by voice

    @staticmethod
    def button(text,fn):
        made=QPushButton(text);made.setAutoDefault(False);made.clicked.connect(lambda _=False:fn());return made

    @staticmethod
    def combo(items):
        made=PageComboBox()
        for key,label in items:made.addItem(label,key)
        return made

    def say(self,text):
        """What happened, on the line beside Save settings, which is always in view."""
        self.said=text
        if hasattr(self.owner,'settings_status'):self.owner.settings_status.setText(text)

    # The page comes and goes ----------------------------------------------------------------------------------------------
    def eventFilter(self,target,event):
        if target is self.page and not event.spontaneous():
            if event.type()==QEvent.Type.Show:self.elsewhere()
            elif event.type()==QEvent.Type.Hide and not self.owner.closing:self.leave()
        return super().eventFilter(target,event)

    def elsewhere(self,*_):
        """The crew may have changed outside this page. Unsaved writing stays."""
        if not self.changed():self.reload(self.people[self.row].id)

    def who(self):return self.people[self.row].name or self.name.text().strip() or 'The new crew member'

    def leave(self):
        """Keep what was written. What can't be saved stays in the fields, with the reason on screen."""
        if not self.changed():return True
        name=self.who()
        if self.store():return True
        self.say(f'{name} is not saved yet. {self.said}');return False

    def save_with_settings(self):
        if not self.changed():return
        name=self.who()
        if not self.store():self.say(f'Settings saved, but {name} is not: {self.said}')

    def undo(self):self.show_member(self.row);self.say('Back to how it was.')

    # The list -----------------------------------------------------------------------------------------------------------
    def reload(self,ident=None):
        """Show the crew as it is saved; ident: the id of the member to select (None: the traffic controller)."""
        self.people=self.owner.crew.crew()
        self.show_list(next((i for i,m in enumerate(self.people) if ident is not None and m.id==ident and not m.control),0))

    def show_list(self,row):
        self.filling=True;self.list.clear()
        for i,m in enumerate(self.people):self.list.addItem(f'{m.name or "New"}\n{m.role.capitalize()}'+('' if m.enabled else ', off duty'));self.list.item(i).setIcon(QIcon(self.owner.portraits.face(m.name,FACE,self.owner.devicePixelRatioF())))
        self.list.fit();self.list.setCurrentRow(row);self.filling=False;self.show_member(row)

    def choose(self,row):
        if self.filling or row<0 or row==self.row:return
        if self.changed() and not self.store(reselect=False):      # what is wrong is on screen; stay with this member
            self.filling=True;self.list.setCurrentRow(self.row);self.filling=False;return
        self.say('');self.show_list(row)

    def show_member(self,row):
        self.row=row;m=self.people[row];self.filling=True
        self.on.setChecked(m.enabled);self.name.setText(m.name);self.title.setText(m.title);self.attitude.setPlainText(m.attitude);self.backstory.setPlainText(m.backstory)
        for field,key in ((self.voice,m.voice),(self.manner,m.manner)):field.setCurrentIndex(max(0,field.findData(key)))
        for key,switch in self.skills.items():switch.setChecked(key not in m.off)
        if not m.control:self.job.setCurrentIndex(max(0,self.job.findData(m.job)))
        self.form.setRowVisible(self.job,not m.control);self.remove_button.setEnabled(not m.control);self.title_row.setText('Name and voice'+(f': {m.name}' if m.name else ''))
        self.filling=False;self.original=self.values();self.show_face();self.refresh()

    def values(self):
        return {'name':self.name.text(),'job':crew.CONTROL if self.people[self.row].control else self.job.currentData(),'title':self.title.text(),'voice':self.voice.currentData(),
                'enabled':self.on.isChecked(),'attitude':self.attitude.toPlainText(),'backstory':self.backstory.toPlainText(),'manner':self.manner.currentData(),
                'off':tuple(key for key,switch in self.skills.items() if not switch.isChecked())}

    def changed(self):return self.values()!=self.original

    def refresh(self,*_):
        if self.filling:return
        v=self.values();other=v['job']==crew.OTHER;self.form.setRowVisible(self.title,other)
        self.example_button.setEnabled(v['job'] not in (crew.OTHER,crew.CONTROL))
        for key,field,label in (('attitude',self.attitude,self.attitude_count),('backstory',self.backstory,self.backstory_count)):
            used=len(' '.join(field.toPlainText().split()));label.setText(f'{key.title()} ({used} of {LIMITS[key]} characters)'+(': shorten it to save' if used>LIMITS[key] else ''))
        on=len(crew_skills.SKILLS)-len(v['off']);self.undo_button.setEnabled(self.changed())
        self.skills_note.setText(('Everything is on. ' if not v['off'] else f'{on} of {len(crew_skills.SKILLS)} on. ')+'Switch off what they should leave to somebody else. They say so when you ask, and your ship computer can still do everything.'
                                 +(' Landing and departure calls always stay with them.' if v['job']==crew.CONTROL else ''))
        if v['job']==crew.CONTROL:lines=['Handles landing and departure calls. Answers to '+(v['name'].strip() or 'their name')+', Control, Tower and ATC.']
        else:
            words=[v['name'].strip() or 'their name']+([v['title'].strip() or 'their job'] if other else [crew.JOBS[v['job']][0],*crew.JOBS[v['job']][1]])
            lines=['Answers to '+', '.join(words[:-1])+' and '+words[-1]+'.']
            first=next((m for i,m in enumerate(self.people) if i!=self.row and m.enabled and m.job==v['job']!=crew.OTHER),None)
            if first:lines.append(f'{first.name} has the same job, so call this one by name.' if self.people.index(first)<self.row else f'{first.name} has the same job; "{crew.JOBS[v["job"]][0]}" gets this one.')
            if self.is_ship(v['name']):lines.append('This is also a ship, so pause after the name or say "hey" first.')
        if v['voice']==self.owner.kokoro_voice.currentData():lines.append('Your ship computer has this voice, so another one is used until you change it.')
        else:
            same=[m.name for i,m in enumerate(self.people) if i!=self.row and m.voice==v['voice'] and m.name]
            if same:lines.append('Same voice as '+' and '.join(same)+'.')
        if not self.owner.kokoro_enabled.isChecked():lines.append('Without the Kokoro voice everyone sounds the same, and says their name first.')
        self.about.setText(' '.join(lines))

    def is_ship(self,name):
        from .intelligence import ship_names
        try:return bool(name.strip()) and bool(ship_names(self.owner.kb,name.strip(),{}))
        except (sqlite3.Error,ValueError):return False

    # Their picture ------------------------------------------------------------------------------------------------------
    def show_face(self):
        name=self.people[self.row].name;faces=self.owner.portraits;self.portrait.setPixmap(faces.face(name,72,self.owner.devicePixelRatioF()))
        self.picture_button.setEnabled(bool(name));self.draw_button.setEnabled(bool(name));self.picture_button.setToolTip('' if name else 'Save them first.');self.plain_button.setVisible(faces.has(name))
        if self.list.item(self.row) is not None:self.list.item(self.row).setIcon(QIcon(faces.face(name,FACE,self.owner.devicePixelRatioF())))
        self.owner.output.viewport().update()

    def pick_picture(self):
        path,_=QFileDialog.getOpenFileName(self.owner,'Choose a picture','','Pictures (*.png *.jpg *.jpeg)')
        if path:self.use_picture(path)

    def use_picture(self,path):
        name=self.people[self.row].name
        try:self.owner.portraits.choose(name,path);self.say(f'{name} has a new picture. Nexus keeps its own copy.')
        except ValueError as exc:self.say(str(exc).replace('screenshot','picture'))
        except OSError as exc:self.say('That picture could not be saved ('+type(exc).__name__+').')
        self.show_face()

    def draw_picture(self):
        from . import voice_cloud
        from .core import DATA
        name=self.people[self.row].name;owner=self.owner
        api_key=voice_cloud.key(DATA,'openai')
        if not api_key:self.say('Paste your OpenAI key first, in Settings > Voice > Online voices.');return
        if owner.private_conversation.isChecked():self.say('Private mode is on, so nothing is sent.');return
        text,ok=QInputDialog.getText(owner,'Draw a face',f'Describe {name}. Only these words are sent to OpenAI, which bills your account for the picture.')
        if not ok or not text.strip():return
        def work():
            import tempfile
            try:
                fd,path=tempfile.mkstemp(suffix='.png')
                with open(fd,'wb') as f:f.write(voice_cloud.draw_face(api_key,text))
                return path
            except (OSError,ValueError,KeyError,IndexError,TypeError):return ''
        def finished(path):
            if not path or not Path(path).is_file():self.say('OpenAI did not return a picture. Check the key and your account.');return
            try:owner.portraits.choose(name,path);self.say(f'{name} has a new picture.')
            except (ValueError,OSError) as exc:self.say('That picture could not be saved ('+type(exc).__name__+').')
            finally:Path(path).unlink(missing_ok=True)
            self.show_face()
        if owner.run_job(work,finished,label='Drawing a face'):self.say('Drawing. This can take a minute.')
        else:self.say('Another operation is running. Try again when it finishes.')

    def drop_picture(self):
        try:self.owner.portraits.remove(self.people[self.row].name)
        except OSError as exc:self.say('Not removed ('+type(exc).__name__+'). Try again.')
        self.show_face()

    # Changes ------------------------------------------------------------------------------------------------------------
    def add(self):
        if self.changed() and not self.store():return
        if any(not m.name for m in self.people):self.name.setFocus();return
        used={m.voice for m in self.people}|{self.owner.kokoro_voice.currentData()}
        voice=next((v for v in VOICES if v not in used),next(iter(VOICES)))
        taken={m.job for m in self.people};job=next((j for j in crew.JOBS if j not in taken),crew.OTHER)
        self.people.append(crew.Member('',job,voice,manner=DEFAULT_MANNER));self.show_list(len(self.people)-1)
        self.say('Give them a name, a voice and a job, or fill in an example. Then press Save.');self.name.setFocus()

    def example(self):
        v=self.values();made=crew.JOBS[v['job']][3]
        if any(v[k].strip() for k in ('attitude','backstory')) and not any(all(v[k]==sheet.get(k) for k in ('attitude','backstory')) for _,_,_,sheet in crew.JOBS.values()):
            self.say('There is already writing here. Clear the attitude and backstory first if you want the example instead.');return
        self.name.setText(made['name']);self.attitude.setPlainText(made['attitude']);self.backstory.setPlainText(made['backstory']);self.manner.setCurrentIndex(self.manner.findData(made['manner']))
        self.say('Change anything you like, then press Save.')

    def checked(self):
        try:return replace(crew.clean(self.values()),id=self.people[self.row].id)
        except ValueError as exc:self.say(str(exc));return None

    def hear(self):
        member=self.checked()
        if member is None:return
        who=self.owner.crew
        voice=crew.spare_voice(member,[],self.owner.kokoro_voice.currentData());self.turn+=1
        text=SAMPLE.replace('Marlow',member.name) if member.control else (crew.pack(member.sheet()).greeting,crew.small_answer(member,'hello',self.turn))[self.turn%2]
        who.last=None;self.owner.speak(text,voice=voice,who=member.name)

    def computer(self):
        owner=self.owner;return owner.character['name'] if owner.character and owner.pack.currentData()=='own' else ''

    def store(self,reselect=True):
        """Save this member. True when it worked."""
        member=self.checked()
        if member is None:return False
        try:member=crew.save(self.owner.kb,member,self.computer())
        except ValueError as exc:self.say(str(exc));return False
        except sqlite3.Error as exc:self.say('Not saved ('+type(exc).__name__+'). Try again.');return False
        who=self.owner.crew
        if member.control:      # their switch and voice are settings of their own, which "controller off" by voice also changes
            who.enabled.setChecked(member.enabled);who.voices.setCurrentIndex(who.voices.findData(member.voice));self.owner.remember_choice('controller_voice',member.voice)
        old=self.people[self.row].name
        if old and old!=member.name:
            try:self.owner.portraits.rename(old,member.name)
            except OSError:pass      # the picture stays behind; the member is saved
        who.reload();self.people[self.row]=member;self.original=self.values()
        self.say(f'Saved. {member.name} is '+('on duty.' if member.enabled else 'off duty and does not answer.'))
        if reselect:self.reload(member.id if not member.control else None)
        return True

    def remove(self):
        member=self.people[self.row]
        if member.control:return
        if member.id:
            if QMessageBox.question(self.owner,'Remove from the crew?',f'Remove {member.name}? Their story is deleted and can\'t be brought back.')!=QMessageBox.StandardButton.Yes:return
            try:crew.delete(self.owner.kb,member.id)
            except sqlite3.Error as exc:self.say('Not removed ('+type(exc).__name__+'). Try again.');return
            try:self.owner.portraits.remove(member.name)
            except OSError:pass
            self.owner.crew.reload()
        self.reload();self.say(f'{member.name} left the crew.' if member.name else '')
