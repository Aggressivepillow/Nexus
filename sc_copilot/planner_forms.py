"""Graphical drafts for local planners. No optimizer runs until explicit execution."""
import json
import re
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QFormLayout,QLineEdit,
    QTableWidget,QPushButton,QLabel,QTabWidget,QWidget,QHBoxLayout,QMessageBox)
from .expedition_qt import ExpeditionEditor
from .condition_planner import validate as validate_repair
from .mission_economy import validate_cargo

REPAIR_NUMBERS=('condition','minimum','wear_per_hour','hours','repair_to','repair_minutes','materials','weight')
CARGO_FIELDS=('name','buy','sell','stock','demand')

def decimal(text):
    if len(text)>32 or not re.fullmatch(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?',text):
        raise ValueError('Enter a numeric value without units or thousands separators.')
    value=json.loads(text)
    from math import isfinite
    if not isfinite(value):raise ValueError('Numeric value must be finite.')
    return value

def whole(text):
    value=decimal(text)
    if type(value) is not int:raise ValueError('Enter whole numbers for cargo values.')
    return value

class PlannerForm(QDialog):
    def __init__(self,parent=None,*,verb,scenario):
        super().__init__(parent)
        if verb not in ('/cargo-basket','/repair-plan','/repair-material-plan'):raise ValueError('Unsupported graphical planner.')
        self.verb=verb;self.result_draft=None;self.fields={};self.tables={}
        self.setWindowTitle('Cargo basket editor' if verb=='/cargo-basket' else 'Engineering repair editor')
        self.resize(960,600)
        layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.tabs=QTabWidget();layout.addWidget(self.tabs)
        if verb=='/cargo-basket':
            validate_cargo(scenario)
            self.inputs(form,scenario,[('capacity','Cargo capacity (SCU)'),('budget','Budget (aUEC)'),('fees','Trip costs (aUEC)')])
            self.make_table('items','Commodities',['Name','Buy / SCU','Sell / SCU','Stock (SCU)','Demand (SCU)'],8,[[r[k] for k in CARGO_FIELDS] for r in scenario['items']])
        else:
            if verb=='/repair-material-plan':
                if not isinstance(scenario,dict) or set(scenario)!={'scenario','stock','demands'} or not isinstance(scenario['stock'],dict):raise ValueError('Expected scenario, stock and demands.')
                base=scenario['scenario'];stock=scenario['stock'];demands=scenario['demands']
                validate_repair(base,stock=stock,demands=demands)
            else:
                base=scenario;validate_repair(base)
            if any(';' in dep or dep!=dep.strip() for row in base['systems'] for dep in row['requires']):
                raise ValueError('Dependency labels containing semicolons or outer whitespace require the JSON editor.')
            self.inputs(form,base,[('minutes','Repair time budget (minutes)'),('materials','Aggregate material budget')])
            self.make_table('systems','Systems in dependency order',
                ['System','Condition %','Minimum %','Wear %/h','Hours','Repair to %','Repair minutes','Material units','Priority weight','Earlier dependencies (; separated)'],
                14,[[r['name'],*[r[k] for k in REPAIR_NUMBERS],'; '.join(r['requires'])] for r in base['systems']])
            if verb=='/repair-material-plan':
                self.make_table('stock','Declared material stock',['Material','Available units'],16,list(stock.items()))
                self.make_table('demands','Per-system consumption',['System (exact name)','Material (exact name)','Units per repair'],224,
                    [[system,k,v] for system,row in demands.items() for k,v in row.items()])
        note=QLabel('All values are player-entered assumptions. Accepting validates the draft only. Run the selected advisor separately; no game action, purchase or repair occurs.');note.setWordWrap(True);layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate_draft);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def inputs(self,form,obj,fields):
        for key,title in fields:
            field=QLineEdit(str(obj[key]));form.addRow(title,field);self.fields[key]=field

    def make_table(self,key,title,headers,limit,rows):
        pane=QWidget();v=QVBoxLayout(pane);t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);v.addWidget(t)
        bar=QHBoxLayout();v.addLayout(bar);add=QPushButton('Add row');remove=QPushButton('Remove selected rows');bar.addWidget(add);bar.addWidget(remove)
        add.clicked.connect(lambda checked=False:ExpeditionEditor.add_row(t,limit))
        remove.clicked.connect(lambda checked=False:ExpeditionEditor.remove_row(t))
        for values in rows:ExpeditionEditor.add_row(t,limit,values)
        self.tabs.addTab(pane,title);self.tables[key]=t

    def draft(self):
        if self.verb=='/cargo-basket':
            obj={k:whole(w.text().strip()) for k,w in self.fields.items()}
            obj['items']=[dict(zip(CARGO_FIELDS,[row[0],*[whole(v) for v in row[1:]]])) for row in ExpeditionEditor.cells(self.tables['items'])]
            validate_cargo(obj);return obj
        base={k:decimal(w.text().strip()) for k,w in self.fields.items()}
        base['systems']=[]
        for row in ExpeditionEditor.cells(self.tables['systems']):
            base['systems'].append({'name':row[0],**dict(zip(REPAIR_NUMBERS,map(decimal,row[1:-1]))),'requires':[s.strip() for s in row[-1].split(';') if s.strip()]})
        if self.verb=='/repair-plan':
            validate_repair(base);return base
        stock={};demands={r['name']:{} for r in base['systems']}
        for k,v in ExpeditionEditor.cells(self.tables['stock']):
            if k in stock:raise ValueError('Duplicate material stock.')
            stock[k]=decimal(v)
        for system,k,v in ExpeditionEditor.cells(self.tables['demands']):
            if system not in demands or k not in stock:raise ValueError('Unknown system or material in consumption table.')
            if k in demands[system]:raise ValueError('Duplicate per-system material consumption.')
            demands[system][k]=decimal(v)
        validate_repair(base,stock=stock,demands=demands)
        return {'scenario':base,'stock':stock,'demands':demands}

    def validate_draft(self):
        try:
            obj=self.draft();raw=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            if len(raw)>32000:raise ValueError('Scenario too large.')
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            QMessageBox.warning(self,'Invalid draft',str(exc)[:300]);return
        self.result_draft=raw;self.accept()
