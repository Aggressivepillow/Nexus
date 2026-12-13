import sys
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QPlainTextEdit,QLineEdit,QPushButton,QLabel,QFileDialog)
from .core import DATA, Knowledge, Ollama, answer, log_tail

class Worker(QThread):
    done = Signal(str)
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
    def run(self):
        try: self.done.emit(str(self.operation()))
        except Exception as exc: self.done.emit(f'Operation failed: {exc}')

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Star Citizen Co-Pilot | Local')
        self.resize(900,650)
        self.kb = Knowledge(DATA/'knowledge.sqlite')
        self.log_path = None
        self.worker = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('LOCAL CO-PILOT  /  Unofficial fan project'))
        self.model = QLineEdit('qwen2.5:3b'); layout.addWidget(QLabel('Installed Ollama model')); layout.addWidget(self.model)
        self.output = QPlainTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output)
        self.question = QLineEdit(); self.question.setPlaceholderText('Ask about Star Citizen…'); layout.addWidget(self.question)
        row = QHBoxLayout(); layout.addLayout(row)
        self.buttons=[]
        for name,cb in [('Ask',self.ask),('Import knowledge',self.import_kb),('Select Game.log',self.select_log),('Clear memory',self.clear)]:
            b=QPushButton(name); b.clicked.connect(cb); row.addWidget(b); self.buttons.append(b)
        self.question.returnPressed.connect(self.ask)
        self.output.appendPlainText('Import the supplied knowledge ZIP and start Ollama with your selected model. Game.log access is optional and read-only. Enter /help for offline gameplay and hangar commands.')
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
        model=self.model.text().strip(); path=self.log_path
        self.question.clear(); self.output.appendPlainText('\nYou: '+q)
        def work():
            context=''
            if path:
                try: context=log_tail(path)
                except OSError: context='Selected game log unavailable'
            return answer(q,self.kb,Ollama(model),context)
        self.run_job(work)
    def import_kb(self):
        path,_=QFileDialog.getOpenFileName(self,'Import snapshot','','Knowledge (*.json *.zip)')
        if path: self.run_job(lambda: f'Imported {self.kb.ingest(path)} records.')
    def select_log(self):
        path,_=QFileDialog.getOpenFileName(self,'Select game log','','Logs (*.log);;All files (*)')
        if path: self.log_path=path; self.output.appendPlainText('Read-only log selected.')
    def clear(self):
        self.kb.clear_history(); self.output.clear()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():
            self.output.appendPlainText('Please finish the current operation before closing.'); event.ignore()
        else: event.accept()

def main():
    app=QApplication(sys.argv); window=Window(); window.show(); return app.exec()
