import sys
import time
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QPlainTextEdit,QLineEdit,QPushButton,QLabel,QFileDialog,QInputDialog,QCheckBox)
from .core import DATA, Knowledge, Ollama, answer
from .intelligence import preferences, clear_preferences
from .awareness import LogMonitor, discover_logs, notification, process_status

class Worker(QThread):
    done = Signal(str)
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
    def run(self):
        try: self.done.emit(str(self.operation()))
        except Exception as exc: self.done.emit(f'Operation failed: {type(exc).__name__}')

class Watcher(QThread):
    state = Signal(str)
    alert = Signal(str)
    def __init__(self,path):
        super().__init__(); self.monitor=LogMonitor(path)
    def run(self):
        ticks=0; process='unknown'; last_alert={}
        while not self.isInterruptionRequested():
            if ticks%10==0: process=process_status()
            events=self.monitor.poll()
            self.state.emit('Process: '+process+'; '+self.monitor.summary())
            for event in events:
                message=notification(event)
                if message:
                    now=time.monotonic(); key=event.kind
                    if now-last_alert.get(key,-1e9)>=30:
                        last_alert[key]=now; self.alert.emit(message)
            ticks+=1; self.msleep(1000)

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Star Citizen Co-Pilot | Local')
        self.resize(980,720)
        self.kb = Knowledge(DATA/'knowledge.sqlite')
        self.watcher = None
        self.context = 'Monitoring disabled.'
        self.worker = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('LOCAL CO-PILOT  /  Unofficial fan project'))
        self.model = QLineEdit('qwen2.5:3b'); layout.addWidget(QLabel('Installed Ollama model')); layout.addWidget(self.model)
        self.status = QLabel(self.context); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.alerts = QCheckBox('Display new disconnect/build notifications'); layout.addWidget(self.alerts)
        self.output = QPlainTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output)
        self.question = QLineEdit(); self.question.setPlaceholderText('Ask about Star Citizen…'); layout.addWidget(self.question)
        row = QHBoxLayout(); layout.addLayout(row)
        self.buttons=[]
        for name,cb in [('Ask',self.ask),('Import knowledge',self.import_kb),('Find game log',self.find_log),('Select log',self.select_log),('Stop monitoring',self.stop_watch),('Clear memory',self.clear)]:
            b=QPushButton(name); b.clicked.connect(cb); row.addWidget(b); self.buttons.append(b)
        self.question.returnPressed.connect(self.ask)
        self.output.appendPlainText('Import the supplied knowledge ZIP and start Ollama with your selected model. Log monitoring is opt-in and read-only; only recognized markers enter AI context. Enter /help for commands or /profile to view player preferences. Try “Compare Gladius vs Arrow” without an AI model.')
    def run_job(self, operation):
        if self.worker and self.worker.isRunning(): return
        for b in self.buttons: b.setEnabled(False)
        self.worker=Worker(operation)
        self.worker.done.connect(self.output.appendPlainText)
        self.worker.finished.connect(self.enable)
        self.worker.start()
    def enable(self):
        for b in self.buttons: b.setEnabled(True)
    def ask(self):
        if self.worker and self.worker.isRunning(): return
        q=self.question.text().strip()
        if not q: return
        model=self.model.text().strip(); context=self.context
        self.question.clear(); self.output.appendPlainText('\nYou: '+q)
        def work():
            profile=preferences(self.kb)
            return answer(q,self.kb,Ollama(model,profile.get('performance','light')),context)
        self.run_job(work)
    def import_kb(self):
        path,_=QFileDialog.getOpenFileName(self,'Import snapshot','','Knowledge (*.json *.zip)')
        if path: self.run_job(lambda: f'Imported {self.kb.ingest(path)} records.')
    def find_log(self):
        paths=discover_logs()
        if not paths:
            self.output.appendPlainText('No conventional installation log found. Select your custom installation Game.log manually.'); return
        path,ok=QInputDialog.getItem(self,'Choose a game channel','Game.log',list(map(str,paths)),0,False)
        if ok: self.start_watch(path)
    def select_log(self):
        path,_=QFileDialog.getOpenFileName(self,'Select game log','','Logs (*.log);;All files (*)')
        if path: self.start_watch(path)
    def start_watch(self,path):
        if not self.stop_watch(): return
        self.watcher=Watcher(path); self.watcher.state.connect(self.update_context); self.watcher.alert.connect(self.show_alert); self.watcher.start()
        self.output.appendPlainText('Read-only monitor started. Initial history does not produce notifications.')
    def update_context(self,state):
        if self.sender() is self.watcher:
            self.context=state; self.status.setText(state[:500])
    def show_alert(self,message):
        if self.sender() is self.watcher and self.alerts.isChecked(): self.output.appendPlainText('Notice: '+message)
    def stop_watch(self):
        if self.watcher:
            self.watcher.requestInterruption()
            if not self.watcher.wait(6500):
                self.output.appendPlainText('Monitor is still stopping; try again.'); return False
            self.watcher=None
        self.context='Monitoring disabled.'; self.status.setText(self.context)
        return True
    def clear(self):
        self.kb.clear_history(); clear_preferences(self.kb); self.output.clear()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():
            self.output.appendPlainText('Please finish the current operation before closing.'); event.ignore()
        elif not self.stop_watch(): event.ignore()
        else: event.accept()

def main():
    app=QApplication(sys.argv); window=Window(); window.show(); return app.exec()
