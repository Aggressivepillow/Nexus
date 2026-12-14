"""Editable player-entered expedition form; acceptance returns a draft only."""
import json
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QFormLayout,QLineEdit,
                               QSpinBox,QTableWidget,QTableWidgetItem,QPushButton,QLabel,
                               QTabWidget,QWidget,QHBoxLayout,QMessageBox)


class ExpeditionEditor(QDialog):
    def __init__(self,parent=None,scenario=None):
        super().__init__(parent)
        self.setWindowTitle('Expedition and mission editor');self.resize(850,650)
        layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.start=QLineEdit();self.start.setMaxLength(100);form.addRow('Departure',self.start)
        self.destinations=QLineEdit();self.destinations.setMaxLength(410);form.addRow('Final destinations (semicolon separated)',self.destinations)
        self.fields={}
        for key,title,lo,hi,default in [('minutes','Total minutes',1,10080,30),('capacity','Fuel capacity (ticks)',1,1000,10),
                                        ('fuel','Starting fuel (ticks)',0,1000,8),('reserve','Reserve (ticks)',0,999,2)]:
            field=QSpinBox();field.setRange(lo,hi);field.setValue(default);self.fields[key]=field;form.addRow(title,field)
        tabs=QTabWidget();layout.addWidget(tabs);self.tables={}
        for key,title,headers,limit in [('legs','Travel legs',['Origin','Destination','Minutes','Fuel ticks'],144),
                                        ('refuel','Refueling',['Location','Full refill minutes'],12),
                                        ('tasks','Missions',['Name','Location','Minutes','Fuel ticks','Deadline min','Net aUEC','Prerequisites (; separated)','Confirmed (yes/no)'],8)]:
            pane=QWidget();v=QVBoxLayout(pane);table=QTableWidget(0,len(headers));table.setHorizontalHeaderLabels(headers);v.addWidget(table)
            bar=QHBoxLayout();v.addLayout(bar)
            add=QPushButton('Add row');remove=QPushButton('Remove selected row');bar.addWidget(add);bar.addWidget(remove)
            add.clicked.connect(lambda checked=False,t=table,m=limit:self.add_row(t,m))
            remove.clicked.connect(lambda checked=False,t=table:self.remove_row(t))
            tabs.addTab(pane,title);self.tables[key]=table
        note=QLabel('Enter measured or explicitly assumed values. Deadlines are minutes from departure; tasks are local to their stated location. No automatic route or mission availability verification.');note.setWordWrap(True);layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate_draft);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.result_draft=None
        if scenario is not None:self.populate(scenario)

    @staticmethod
    def add_row(table,limit,values=None):
        if table.rowCount()>=limit:return
        row=table.rowCount();table.insertRow(row)
        if values is not None:
            for col,value in enumerate(values):table.setItem(row,col,QTableWidgetItem(str(value)))

    @staticmethod
    def remove_row(table):
        for row in sorted({i.row() for i in table.selectedIndexes()},reverse=True):table.removeRow(row)

    def populate(self,obj):
        if any(';' in n for n in obj['destinations']) or any(';' in n for t in obj['tasks'] for n in t['requires']):
            raise ValueError('Semicolons in destination or prerequisite names require the structured JSON editor.')
        self.start.setText(obj['start']);self.destinations.setText('; '.join(obj['destinations']))
        for k,w in self.fields.items():w.setValue(obj[k])
        for leg in obj['legs']:self.add_row(self.tables['legs'],144,leg)
        for loc,minutes in obj['refuel'].items():self.add_row(self.tables['refuel'],12,[loc,minutes])
        for t in obj['tasks']:
            self.add_row(self.tables['tasks'],8,[t['name'],t['location'],t['minutes'],t['fuel'],t['deadline'],t['net'],'; '.join(t['requires']),'yes' if t['confirmed'] else 'no'])

    @staticmethod
    def cells(table):
        for row in range(table.rowCount()):
            yield [(table.item(row,col).text().strip() if table.item(row,col) else '') for col in range(table.columnCount())]

    @staticmethod
    def integer(text):
        if len(text)>12 or not text or not text.removeprefix('-').isascii() or not text.removeprefix('-').isdigit():
            raise ValueError('Enter whole numbers in all numeric cells.')
        return int(text)

    def draft(self):
        obj={'start':self.start.text().strip(),'destinations':[v.strip() for v in self.destinations.text().split(';') if v.strip()],
             **{k:w.value() for k,w in self.fields.items()},'legs':[],'refuel':{},'tasks':[]}
        for a,b,m,f in self.cells(self.tables['legs']):obj['legs'].append([a,b,self.integer(m),self.integer(f)])
        for loc,m in self.cells(self.tables['refuel']):
            if loc in obj['refuel']:raise ValueError('Duplicate refueling location.')
            obj['refuel'][loc]=self.integer(m)
        for n,loc,m,f,d,net,req,yes in self.cells(self.tables['tasks']):
            if yes.casefold() not in ('yes','no'):raise ValueError('Confirmed must be yes or no.')
            obj['tasks'].append({'name':n,'location':loc,'minutes':self.integer(m),'fuel':self.integer(f),'deadline':self.integer(d),
                                 'net':self.integer(net),'requires':[v.strip() for v in req.split(';') if v.strip()],'confirmed':yes.casefold()=='yes'})
        return obj

    def validate_draft(self):
        try:
            obj=self.draft()
            from .expedition import validate
            validate(obj)
            raw=json.dumps(obj,ensure_ascii=False,separators=(',',':'))
            if len(raw)>32000:raise ValueError('Scenario too large.')
        except (ValueError,TypeError,KeyError) as exc:QMessageBox.warning(self,'Invalid draft',str(exc)[:300]);return
        self.result_draft=raw;self.accept()
