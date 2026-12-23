"""Your crew: add, change and remove crew members. Rules and storage are in crew_members.py, who answers in controller_qt.py.

CrewEditor is a plain widget that saves its own changes, so it fits in a dialog or on a page. The traffic controller is in the list
too: they can get another name, voice and story or go off duty, but always keep their job.
"""
import sqlite3
from dataclasses import replace

from PySide6.QtCore import QSize,Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QComboBox,QDialog,QFileDialog,QFrame,QHBoxLayout,QLabel,QLineEdit,QListWidget,QMessageBox,QPlainTextEdit,QPushButton,QScrollArea,QVBoxLayout,QWidget

from . import crew_members as crew,crew_skills
from .controller_qt import SAMPLE
from .kokoro_voice import VOICES
from .settings_qt import Switch
from .own_character import DEFAULT_MANNER,LIMITS,MANNERS


FACE=40


def note(text=''):
    label=QLabel(text);label.setWordWrap(True);return label


class CrewEditor(QWidget):
    def __init__(self,owner,parent=None):
        super().__init__(parent);self.owner=owner;self.people=[];self.row=-1;self.filling=False;self.turn=0
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0)
        outer.addWidget(note('Call them by name or job: "Mira, how are my shields?" or "Engineer, ...". Anything else is answered by your ship computer.'))
        columns=QHBoxLayout();outer.addLayout(columns,1)
        left=QVBoxLayout();columns.addLayout(left,2)
        self.list=QListWidget();self.list.setAccessibleName('Your crew');self.list.setMinimumWidth(170);self.list.setWordWrap(True);self.list.setSpacing(3);self.list.setIconSize(QSize(FACE,FACE))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.list.currentRowChanged.connect(self.choose);left.addWidget(self.list,1)
        self.add_button=self.button('Add someone',self.add);left.addWidget(self.add_button)
        self.remove_button=self.button('Remove',self.remove);left.addWidget(self.remove_button)
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.Shape.NoFrame);area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);columns.addWidget(area,5)
        page=QWidget();form=QVBoxLayout(page);area.setWidget(page);self.area=area
        self.on=Switch('On duty');form.addWidget(self.on)
        row=QHBoxLayout();form.addLayout(row);self.portrait=QLabel();self.portrait.setFixedSize(72,72);self.portrait.setAccessibleName('Their picture');row.addWidget(self.portrait)
        self.picture_button=self.button('Choose a picture',self.pick_picture);row.addWidget(self.picture_button);self.plain_button=self.button('Remove picture',self.drop_picture);row.addWidget(self.plain_button);row.addStretch(1)
        self.name=QLineEdit();self.name.setMaxLength(LIMITS['name']);self.name.setPlaceholderText('For example Mira')
        self.job=self.combo((key,value[0]) for key,value in crew.JOBS.items())
        self.title=QLineEdit();self.title.setMaxLength(crew.MAX_TITLE);self.title.setPlaceholderText('For example Bounty hunter')
        self.voice=self.combo(VOICES.items())
        self.attitude=QPlainTextEdit();self.attitude.setPlaceholderText('How they talk and treat you');self.attitude.setFixedHeight(96)
        self.backstory=QPlainTextEdit();self.backstory.setPlaceholderText('Where they come from and what they have been through');self.backstory.setFixedHeight(150)
        for field in (self.attitude,self.backstory):field.setTabChangesFocus(True)
        self.manner=self.combo((key,value[0]) for key,value in MANNERS.items())
        self.attitude_count=QLabel();self.backstory_count=QLabel();self.job_label=QLabel('Job');self.title_label=QLabel('Name of the job')
        for label,field in ((QLabel('Name'),self.name),(self.job_label,self.job),(self.title_label,self.title),(QLabel('Voice'),self.voice)):self.place(form,label,field)
        self.hear_button=self.button('Hear them',self.hear);form.addWidget(self.hear_button)
        self.about=note();form.addWidget(self.about)
        self.skills_button=self.button('',lambda:self.fold(not self.skills_box.isVisibleTo(self.skills_box.parentWidget())));form.addWidget(self.skills_button)
        self.skills_box=QFrame();box=QVBoxLayout(self.skills_box);box.setContentsMargins(12,4,4,8);form.addWidget(self.skills_box)
        self.skills_note=note();box.addWidget(self.skills_note);self.skills={}
        for key,(title,what,*_) in crew_skills.SKILLS.items():self.skills[key]=Switch(f'{title}: {what}');box.addWidget(self.skills[key])
        self.skills_box.hide()
        for label,field in ((self.attitude_count,self.attitude),(self.backstory_count,self.backstory),(QLabel('Quick replies'),self.manner)):self.place(form,label,field)
        form.addStretch(1)
        self.status=note();outer.addWidget(self.status)
        bottom=QHBoxLayout();outer.addLayout(bottom)
        self.save_button=self.button('Save',self.store);self.save_button.setProperty('primary',True);bottom.addWidget(self.save_button)
        self.example_button=self.button('Fill in an example',self.example);bottom.addWidget(self.example_button);bottom.addStretch(1);self.bottom=bottom
        for signal in (self.name.textChanged,self.title.textChanged,self.attitude.textChanged,self.backstory.textChanged,self.job.currentIndexChanged,
                       self.voice.currentIndexChanged,self.manner.currentIndexChanged,self.on.toggled,*(s.toggled for s in self.skills.values())):signal.connect(self.refresh)
        self.reload()

    @staticmethod
    def button(text,fn):
        made=QPushButton(text);made.setAutoDefault(False);made.clicked.connect(lambda _=False:fn());return made

    @staticmethod
    def combo(items):
        made=QComboBox();made.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);made.setMinimumContentsLength(12)
        for key,label in items:made.addItem(label,key)
        return made

    @staticmethod
    def place(form,label,field):label.setBuddy(field);form.addWidget(label);form.addWidget(field)

    def fold(self,shown):self.skills_box.setVisible(shown);self.refresh()

    # The list -----------------------------------------------------------------------------------------------------------
    def reload(self,ident=None):
        """Show the crew as it is saved; ident: the id of the member to select (None: the traffic controller)."""
        self.people=self.owner.crew.crew()
        self.show_list(next((i for i,m in enumerate(self.people) if ident is not None and m.id==ident and not m.control),0))

    def show_list(self,row):
        self.filling=True;self.list.clear()
        for i,m in enumerate(self.people):self.list.addItem(f'{m.name or "New"}\n{m.role.capitalize()}'+('' if m.enabled else ', off duty'));self.list.item(i).setIcon(QIcon(self.owner.portraits.face(m.name,FACE,self.devicePixelRatioF())))
        self.list.setCurrentRow(row);self.filling=False;self.show_member(row)

    def choose(self,row):
        if self.filling or row<0 or row==self.row:return
        if self.changed() and not self.store(reselect=False):      # what is wrong is on screen; stay with this member
            self.filling=True;self.list.setCurrentRow(self.row);self.filling=False;return
        self.status.setText('');self.show_list(row)

    def show_member(self,row):
        self.row=row;m=self.people[row];self.filling=True
        self.on.setChecked(m.enabled);self.name.setText(m.name);self.title.setText(m.title);self.attitude.setPlainText(m.attitude);self.backstory.setPlainText(m.backstory)
        for field,key in ((self.voice,m.voice),(self.manner,m.manner)):field.setCurrentIndex(max(0,field.findData(key)))
        for key,switch in self.skills.items():switch.setChecked(key not in m.off)
        if not m.control:self.job.setCurrentIndex(max(0,self.job.findData(m.job)))
        self.job.setVisible(not m.control);self.job_label.setVisible(not m.control);self.remove_button.setEnabled(not m.control)
        self.filling=False;self.original=self.values();self.show_face();self.refresh();self.area.verticalScrollBar().setValue(0)

    def values(self):
        return {'name':self.name.text(),'job':crew.CONTROL if self.people[self.row].control else self.job.currentData(),'title':self.title.text(),'voice':self.voice.currentData(),
                'enabled':self.on.isChecked(),'attitude':self.attitude.toPlainText(),'backstory':self.backstory.toPlainText(),'manner':self.manner.currentData(),
                'off':tuple(key for key,switch in self.skills.items() if not switch.isChecked())}

    def changed(self):return self.values()!=self.original

    def refresh(self,*_):
        if self.filling:return
        v=self.values();other=v['job']==crew.OTHER;self.title.setVisible(other);self.title_label.setVisible(other)
        self.example_button.setEnabled(v['job'] not in (crew.OTHER,crew.CONTROL))
        for key,field,label in (('attitude',self.attitude,self.attitude_count),('backstory',self.backstory,self.backstory_count)):
            used=len(' '.join(field.toPlainText().split()));label.setText(f'{key.title()} ({used} of {LIMITS[key]} characters)'+(': shorten it to save' if used>LIMITS[key] else ''))
        shown=self.skills_box.isVisibleTo(self.skills_box.parentWidget());on=len(crew_skills.SKILLS)-len(v['off'])
        self.skills_button.setText(('Hide' if shown else 'Choose')+' what they can do ('+('everything is on' if not v['off'] else f'{on} of {len(crew_skills.SKILLS)} on')+')')
        self.skills_note.setText('Switch off what they should leave to somebody else. They say so when you ask, and your ship computer can still do everything.'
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
        name=self.people[self.row].name;faces=self.owner.portraits;self.portrait.setPixmap(faces.face(name,72,self.devicePixelRatioF()))
        self.picture_button.setEnabled(bool(name));self.picture_button.setToolTip('' if name else 'Save them first.');self.plain_button.setVisible(faces.has(name))
        if self.list.item(self.row) is not None:self.list.item(self.row).setIcon(QIcon(faces.face(name,FACE,self.devicePixelRatioF())))
        self.owner.output.viewport().update()

    def pick_picture(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose a picture','','Pictures (*.png *.jpg *.jpeg)')
        if path:self.use_picture(path)

    def use_picture(self,path):
        name=self.people[self.row].name
        try:self.owner.portraits.choose(name,path);self.status.setText(f'{name} has a new picture. Nexus keeps its own copy.')
        except ValueError as exc:self.status.setText(str(exc).replace('screenshot','picture'))
        except OSError as exc:self.status.setText('That picture could not be saved ('+type(exc).__name__+').')
        self.show_face()

    def drop_picture(self):
        try:self.owner.portraits.remove(self.people[self.row].name)
        except OSError as exc:self.status.setText('Not removed ('+type(exc).__name__+'). Try again.')
        self.show_face()

    # Changes ------------------------------------------------------------------------------------------------------------
    def add(self):
        if self.changed() and not self.store():return
        if any(not m.name for m in self.people):self.name.setFocus();return
        used={m.voice for m in self.people}|{self.owner.kokoro_voice.currentData()}
        voice=next((v for v in VOICES if v not in used),next(iter(VOICES)))
        taken={m.job for m in self.people};job=next((j for j in crew.JOBS if j not in taken),crew.OTHER)
        self.people.append(crew.Member('',job,voice,manner=DEFAULT_MANNER));self.show_list(len(self.people)-1)
        self.status.setText('Give them a name, a voice and a job, or fill in an example. Then press Save.');self.name.setFocus()

    def example(self):
        v=self.values();made=crew.JOBS[v['job']][3]
        if any(v[k].strip() for k in ('attitude','backstory')) and not any(all(v[k]==sheet.get(k) for k in ('attitude','backstory')) for _,_,_,sheet in crew.JOBS.values()):
            self.status.setText('There is already writing here. Clear the attitude and backstory first if you want the example instead.');return
        self.name.setText(made['name']);self.attitude.setPlainText(made['attitude']);self.backstory.setPlainText(made['backstory']);self.manner.setCurrentIndex(self.manner.findData(made['manner']))
        self.status.setText('Change anything you like, then press Save.')

    def checked(self):
        try:return replace(crew.clean(self.values()),id=self.people[self.row].id)
        except ValueError as exc:self.status.setText(str(exc));return None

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
        except ValueError as exc:self.status.setText(str(exc));return False
        except sqlite3.Error as exc:self.status.setText('Not saved ('+type(exc).__name__+'). Try again.');return False
        who=self.owner.crew
        if member.control:      # their switch and voice are settings of their own, also shown in Settings > Character
            who.enabled.setChecked(member.enabled);who.voices.setCurrentIndex(who.voices.findData(member.voice));self.owner.remember_choice('controller_voice',member.voice)
        old=self.people[self.row].name
        if old and old!=member.name:
            try:self.owner.portraits.rename(old,member.name)
            except OSError:pass      # the picture stays behind; the member is saved
        who.reload();self.people[self.row]=member;self.original=self.values()
        self.status.setText(f'Saved. {member.name} is '+('on duty.' if member.enabled else 'off duty and does not answer.'))
        if reselect:self.reload(member.id if not member.control else None)
        return True

    def remove(self):
        member=self.people[self.row]
        if member.control:return
        if member.id:
            if QMessageBox.question(self,'Remove from the crew?',f'Remove {member.name}? Their story is deleted and can\'t be brought back.')!=QMessageBox.StandardButton.Yes:return
            try:crew.delete(self.owner.kb,member.id)
            except sqlite3.Error as exc:self.status.setText('Not removed ('+type(exc).__name__+'). Try again.');return
            try:self.owner.portraits.remove(member.name)
            except OSError:pass
            self.owner.crew.reload()
        self.reload();self.status.setText(f'{member.name} left the crew.' if member.name else '')


class CrewDialog(QDialog):
    """The editor in a window of its own."""
    def __init__(self,owner,parent=None):
        super().__init__(parent);self.setWindowTitle('Your crew');self.resize(860,820);self.warned=False
        layout=QVBoxLayout(self);self.editor=CrewEditor(owner,self);layout.addWidget(self.editor)
        self.close_button=CrewEditor.button('Close',self.close);self.editor.bottom.addWidget(self.close_button)

    def reject(self):
        """Close or Escape: the first press warns when there is unsaved writing."""
        if self.editor.changed() and not self.warned:
            self.warned=True;self.editor.status.setText('Not saved yet. Press Save to keep it, or close again to throw it away.');return
        super().reject()

    def closeEvent(self,event):
        if self.editor.changed() and not self.warned:self.reject();event.ignore();return
        super().closeEvent(event)
