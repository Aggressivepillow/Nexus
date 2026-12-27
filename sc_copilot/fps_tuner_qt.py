"""The Performance page: pick graphics settings by hand, or let Nexus try them one at a time and keep what is faster.

The rules are in fps_tuner. The timer only reads: whether the game runs and the frame rate it reports. The one thing it
writes is the settings file, and only while the game is closed, during a test run the player started."""
import threading
import time

from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QDoubleSpinBox,QHBoxLayout,QLabel,QLineEdit,QPushButton,QVBoxLayout,QWidget

from . import fps_tuner,game_backup,starstrings
from .keybinds import game_dir
from .ready_records_qt import game_running
from .settings_qt import Switch,card_page

EVERY=2000          # milliseconds
NO_FPS=240          # seconds of the game running without a frame rate before saying so
INTRO=('Nexus changes only your game\'s own graphics settings file, only while Star Citizen is closed, and keeps a copy of it first. '
       'It never presses keys or touches the running game.')
HOW=('Find my best settings: each test is one launch. Start the game, go to the same busy place each time (a city landing zone is good), '
     'play for about 5 minutes until Nexus says it has the number, then close the game. Nexus sets up the next test by itself.')
LIVE=('Test while playing: one launch. Nexus measures, you change one thing in the game\'s Options menu, go back to the same spot and '
      'press Measure now or say "measure now". Nexus writes nothing. Some options may only apply after a restart.')
NO_LIVE_FPS=30      # seconds without a frame rate before asking for the number, in a live test
LEARN=('Upscaling and other settings that are not listed: change one in the game\'s own menu (try each choice you would accept), '
       'close the game and press Reload after each. It then shows up here and can be tested.')


class PerformancePage(QWidget):
    def __init__(self,owner,data,heading,*,running=None,live=None,clock=time.monotonic):
        super().__init__();self.owner=owner;self.data=data;self.clock=clock
        self.running=running or (lambda:game_running(owner));self.live=live or (lambda:game_dir(data))
        self.state=fps_tuner.load(data);self.rows={};self.sampler=None;self.closed_seen=0;self.seen_running=None;self.worker=None;self.answer=[];self.told_no_fps=False;self.session=None;self.measuring=None
        column=card_page(self)
        column.addWidget(heading('Automatic test'))
        for text in (INTRO,HOW):column.addWidget(self.note(text))
        self.status=self.note('');column.addWidget(self.status)
        self.start_button=self.button('Find my best settings',self.start);self.stop_button=self.button('Stop and keep the best so far',self.stop)
        column.addWidget(self.start_button);column.addWidget(self.stop_button)
        column.addWidget(self.note(LIVE));self.live_button=self.button('Test while playing (one launch)',self.start_live);column.addWidget(self.live_button)
        self.live_row=QWidget();row=QHBoxLayout(self.live_row);row.setContentsMargins(0,0,0,0)
        self.what=QLineEdit();self.what.setMaxLength(80);self.what.setPlaceholderText('What you changed')
        row.addWidget(self.what,1)
        for text,action in (('Measure now',self.measure_now),('Skip this one',self.skip),('Finish',self.finish_live)):row.addWidget(self.button(text,action))
        column.addWidget(self.live_row)
        self.manual=QWidget();line=QHBoxLayout(self.manual);line.setContentsMargins(0,0,0,0)
        self.fps=QDoubleSpinBox();self.fps.setRange(0,1000);self.fps.setDecimals(0);self.fps.setSuffix(' FPS')
        line.addWidget(QLabel('No automatic number? Type what you saw:'));line.addWidget(self.fps);line.addWidget(self.button('Use this number',self.typed));line.addStretch(1)
        column.addWidget(self.manual)
        self.results=self.note('');column.addWidget(self.results)
        column.addWidget(heading('Settings'))
        column.addWidget(self.note('Ticked settings are part of the automatic test. Pick a value and press Apply to change one by hand.'))
        holder=QWidget();self.list=QVBoxLayout(holder);self.list.setContentsMargins(0,0,0,0);column.addWidget(holder)
        column.addWidget(self.note(LEARN))
        column.addWidget(self.button('Apply my choices',self.apply));column.addWidget(self.button('Reload from the game',self.reload))
        self.undo_button=self.button('Put back the settings from before the last test',self.undo);column.addWidget(self.undo_button)
        self.timer=QTimer(self);self.timer.setInterval(EVERY);self.timer.timeout.connect(self.tick)
        self.reload()
        if self.run_now():self.fresh_test();self.timer.start()

    def note(self,text):
        label=QLabel(text);label.setWordWrap(True);return label

    def button(self,text,action):
        button=QPushButton(text);button.clicked.connect(lambda _=False:action());return button

    def run_now(self):return self.state.get('run')

    def say(self,text,aloud=False):
        self.status.setText(text)
        owner=self.owner
        if aloud and owner.speak_alerts.isChecked() and not owner.capturing() and owner.voice_worker is None:owner.speak(text)

    def keep(self):
        try:fps_tuner.save(self.data,self.state)
        except OSError as exc:self.say(f'The test could not be saved ({type(exc).__name__}).')

    def path(self):
        path=fps_tuner.settings_file(self.live())
        if path is None:raise ValueError('I could not find your game settings. Choose the Star Citizen folder under Diagnostics, and start the game once.')
        return path

    def closed(self):
        """True only when Windows says the game is not running."""
        return self.running() is False

    def reload(self):
        while self.list.count():
            widget=self.list.takeAt(0).widget()
            if widget:widget.setParent(None);widget.deleteLater()
        self.rows={}
        try:values=fps_tuner.read(self.path())
        except (OSError,ValueError) as exc:
            self.say(str(exc) if isinstance(exc,ValueError) else f'Game settings not read ({type(exc).__name__}).');self.show_state(False);return
        seen=fps_tuner.learn(self.state.setdefault('seen',{}),values);self.keep()
        from .desktop import PageComboBox
        picked=self.state.get('picked')
        for name,label,choices in fps_tuner.tunable(values,seen):
            row=QWidget();line=QHBoxLayout(row);line.setContentsMargins(0,0,0,0)
            tick=Switch(label);tick.setChecked(name in picked if picked is not None else name in fps_tuner.KNOWN or name in fps_tuner.NAMED)
            box=PageComboBox()
            for value,words in choices.items():box.addItem(words,value)
            box.setCurrentIndex(box.findData(values[name]))
            line.addWidget(tick,1);line.addWidget(box,0,Qt.AlignmentFlag.AlignRight);self.list.addWidget(row);self.rows[name]=(tick,box,values[name])
        if not self.run_now():self.say('Ready.' if self.rows else 'No graphics settings found in your game settings file yet.')
        self.show_state()

    def show_state(self,found=True):
        run=self.run_now();live=self.session is not None;free=not run and not live
        self.start_button.setEnabled(free and bool(self.rows));self.stop_button.setEnabled(bool(run));self.manual.setVisible(not free)
        self.live_button.setEnabled(free);self.live_row.setVisible(live)
        self.undo_button.setEnabled(free and bool(self.state.get('original')))
        if live:lines=[fps_tuner.live_line(r) for r in self.session['results']]
        else:lines=[fps_tuner.line(r) for r in (run or self.state.get('last') or {}).get('results') or []]
        self.results.setText('\n'.join(lines));self.results.setVisible(bool(lines))

    def put(self,changes):
        """Copy first, then write. The game must be closed."""
        if not self.closed():raise ValueError('Close Star Citizen first: it saves over its settings when it closes.')
        path=self.path();game_backup.backup(self.live(),self.data/'game_backups');fps_tuner.write(path,changes)

    def attempt(self,action):
        try:action();return True
        except (OSError,ValueError) as exc:self.say(str(exc) if isinstance(exc,ValueError) else f'Settings not changed ({type(exc).__name__}).');return False

    def apply(self):
        if self.run_now():self.say('Stop the automatic test before changing settings by hand.');return
        changes={name:box.currentData() for name,(_,box,current) in self.rows.items() if box.currentData()!=current}
        if not changes:self.say('Nothing to change.');return
        if self.attempt(lambda:self.put(changes)):self.reload();self.say('Saved. It applies the next time you start the game.')

    def undo(self):
        original=self.state.get('original')
        if original and not self.run_now() and self.attempt(lambda:self.put(original)):self.reload();self.say('Your earlier settings are back.')

    def start_live(self):
        if self.run_now() or self.session is not None:return
        def begin():
            values=fps_tuner.read(self.path())
            picked=[name for name,(tick,_,_) in self.rows.items() if tick.isChecked()]
            self.session=fps_tuner.live_plan(values,self.state.get('seen',{}),picked)
        if not self.attempt(begin):return
        self.what.clear();self.show_state();self.measure_now()

    def measure_now(self):
        if self.session is None or self.measuring is not None:return
        self.measuring=fps_tuner.Sampler(*fps_tuner.LIVE_TIMES);self.seen_running=self.clock();self.told_no_fps=False;self.fps.setValue(0);self.timer.start()
        self.say('Measuring. Stay in one spot for about a minute.',aloud=True)

    def suggestion(self):
        return f'Next: {self.session["suggest"][0]}.' if self.session['suggest'] else 'Change anything else you like, and type what it was.'

    def live_measured(self,fps):
        test=self.session;first=test['best_fps'] is None;kept=fps_tuner.live_record(test,self.what.text().strip() or 'Your change',fps)
        self.measuring=None;self.timer.stop()
        if not first and test['suggest'] and self.what.text()==test['suggest'][0]:test['suggest'].pop(0)
        self.what.setText(test['suggest'][0] if test['suggest'] else '');self.show_state()
        verdict='' if first else ' Faster: keep that change.' if kept else ' No clear gain: put it back.'
        self.say(f'{fps:.0f} FPS.{verdict} {self.suggestion()} Then go back to the same spot and say measure now.',aloud=True)

    def skip(self):
        if self.session is None or self.measuring is not None or not self.session['suggest']:return
        self.session['suggest'].pop(0);self.what.setText(self.session['suggest'][0] if self.session['suggest'] else '')
        self.say(self.suggestion(),aloud=True)

    def finish_live(self):
        test=self.session
        if test is None:return
        kept=[r['what'] for r in test['results'] if r['kept']];best=test['best_fps']
        self.session=None;self.measuring=None;self.timer.stop();self.show_state()
        self.results.setText('\n'.join(fps_tuner.live_line(r) for r in test['results']));self.results.setVisible(bool(test['results']))
        self.say(('Done. Best: '+f'{best:.0f} FPS. ' if best else 'Done. Nothing was measured. ')+('Kept: '+', '.join(kept)+'.' if kept else 'No change was clearly faster.' if best else ''),aloud=True)

    def take(self,text,origin,who=None,heard=None):
        """True when text was a live test command and was dealt with here."""
        command=fps_tuner.spoken(text) if self.session is not None else None
        if command is None:return False
        if origin=='typed':self.owner.question.clear()
        {'measure':self.measure_now,'skip':self.skip,'finish':self.finish_live}[command]()
        return True

    def live_sample(self):
        if self.measuring is None:self.timer.stop();return
        now=self.clock();values,fresh=self.owner.live_state.snapshot()[1:]
        if fresh:self.measuring.add(now,values.get('perf_fps'))
        if self.measuring.done():self.live_measured(self.measuring.score());return
        if self.measuring.first is None and now-self.seen_running>NO_LIVE_FPS and not self.told_no_fps:
            self.told_no_fps=True;self.say('The game is not giving me a frame rate. Type the number you see below instead.',aloud=True)

    def start(self):
        if self.run_now() or self.session is not None:return
        def begin():
            picked=[name for name,(tick,_,_) in self.rows.items() if tick.isChecked()]
            values=fps_tuner.read(self.path());run=fps_tuner.plan(values,self.state.get('seen',{}),picked)
            if not self.closed():raise ValueError('Close Star Citizen first, then press Find my best settings.')
            game_backup.backup(self.live(),self.data/'game_backups')
            self.state.update(run=run,picked=picked,original=run['original'],phase='waiting');self.state.pop('last',None);self.keep()
        if not self.attempt(begin):return
        self.fresh_test();self.timer.start();self.show_state()
        self.say(f'Test 1 of {self.run_now()["total"]}, your settings as they are. Start Star Citizen.',aloud=True)

    def fresh_test(self):
        self.sampler=fps_tuner.Sampler();self.closed_seen=0;self.seen_running=None;self.told_no_fps=False;self.fps.setValue(0)

    def typed(self):
        if self.session is not None:
            if self.measuring is not None and self.fps.value()>=1:self.live_measured(self.fps.value())
            return
        if not self.run_now() or self.fps.value()<1:return
        if self.state.get('phase')!='waiting':return
        self.measured(self.fps.value())

    def measured(self,fps):
        self.state.update(phase='measured',score=fps);self.keep()
        self.say(f'Got it: {fps:.0f} FPS. Close Star Citizen and I will set up the next test.',aloud=True)

    def stop(self):
        if not self.run_now():return
        self.state['phase']='stopping';self.keep();self.timer.start()
        self.say('Stopping. Close Star Citizen and I will save the best settings found.')

    def check(self):
        """The last answer about the game, asked for off the window's thread (it can take a few seconds)."""
        if self.worker is None or not self.worker.is_alive():
            self.worker=threading.Thread(target=lambda:self.answer.append(self.running()),daemon=True,name='fps-tuner');self.worker.start()
        if not self.answer:return None
        state=self.answer[-1];self.answer.clear();return state

    def tick(self,running='ask'):
        if self.session is not None:self.live_sample();return
        run=self.run_now()
        if not run:self.timer.stop();return
        if running=='ask':running=self.check()
        if running is None:return
        phase=self.state.get('phase')
        if running:
            self.closed_seen=0
            if phase=='waiting':self.sample()
            return
        self.closed_seen+=1
        if self.closed_seen<3:return        # give the game time to finish saving its file
        if phase=='stopping':self.finish()
        elif phase=='measured':self.advance()
        elif self.seen_running is not None:
            self.fresh_test();self.say('The game closed before I had a number. Start it again for the same test.',aloud=True)

    def sample(self):
        now=self.clock()
        if self.seen_running is None:self.seen_running=now
        values,fresh=self.owner.live_state.snapshot()[1:]
        if fresh:self.sampler.add(now,values.get('perf_fps'))
        if self.sampler.done():self.measured(self.sampler.score());return
        left=self.sampler.left(now)
        if left is not None:self.status.setText(f'Measuring. About {max(1,round(left/60))} min to go; stay in the same place.')
        elif now-self.seen_running>NO_FPS and not self.told_no_fps:
            self.told_no_fps=True;self.say('The game is not giving me a frame rate. Type the number you see below instead.',aloud=True)

    def advance(self):
        run=self.run_now()
        def step():
            path=self.path();values=fps_tuner.read(path);trial=run['trial']
            reverted=bool(trial) and values.get(trial[0])!=trial[1]
            if fps_tuner.record(run,self.state['score'],reverted):
                fps_tuner.write(path,fps_tuner.wanted(run));self.state['phase']='waiting';self.keep()
                self.fresh_test();self.show_state()
                self.say(f'Test {len(run["results"])+1} of {run["total"]}: {fps_tuner.label(*run["trial"])}. Start Star Citizen.',aloud=True)
            else:self.finish()
        if not self.attempt(step):self.state['phase']='stopping';self.keep()

    def finish(self):
        run=self.run_now()
        if not self.attempt(lambda:fps_tuner.write(self.path(),run['best'])):return
        changes=[fps_tuner.label(n,v) for n,v in run['best'].items() if v!=run['original'][n]]
        self.state.pop('run');self.state.pop('score',None);self.state['phase']='done';self.state['last']={'results':run['results']};self.keep()
        self.timer.stop();self.reload()
        best=f'{run["best_fps"]:.0f} FPS' if run['best_fps'] else 'not measured'
        self.say(f'Done. Best: {best}. '+('Changed: '+', '.join(changes)+'.' if changes else 'Your settings were already the fastest I found.'),aloud=True)
