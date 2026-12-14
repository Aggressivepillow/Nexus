"""Native crew scenario form; validates only and never assigns roles automatically."""
import json
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QTableWidget,
                               QPushButton,QLabel,QTabWidget,QWidget,QHBoxLayout,QMessageBox)
from .expedition_qt import ExpeditionEditor
from .crew_assignment import validate

class CrewEditor(QDialog):
    def __init__(self,parent=None,scenario=None):
        super().__init__(parent);self.setWindowTitle('Crew skills and role editor');self.resize(900,620)
        layout=QVBoxLayout(self);tabs=QTabWidget();layout.addWidget(tabs);self.tables={}
        for key,title,headers,limit in [
            ('crew','Crew',['Player','Available (yes/no)','Absent (yes/no)','Equipment (; separated)'],12),
            ('skills','Skills',['Player (exact name)','Skill','Score 0–100'],384),
            ('roles','Role slots',['Slot','Skill','Minimum','Required (yes/no)','Priority','Equipment (; separated)'],10)]:
            pane=QWidget();v=QVBoxLayout(pane);t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);v.addWidget(t)
            bar=QHBoxLayout();v.addLayout(bar);add=QPushButton('Add row');remove=QPushButton('Remove selected rows')
            bar.addWidget(add);bar.addWidget(remove)
            add.clicked.connect(lambda checked=False,t=t,limit=limit:ExpeditionEditor.add_row(t,limit))
            remove.clicked.connect(lambda checked=False,t=t:ExpeditionEditor.remove_row(t))
            self.tables[key]=t;tabs.addTab(pane,title)
        note=QLabel('Enter player-declared skills and equipment. Absent players cannot be assigned even when marked available. Accepting validates a local draft only; it does not run the optimizer or change the roster.');note.setWordWrap(True);layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate_draft);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.result_draft=None
        if scenario is not None:self.populate(scenario)

    def populate(self,obj):
        validate(obj)
        if any(';' in e for row in obj['crew']+obj['roles'] for e in row['equipment']):
            raise ValueError('Equipment names containing semicolons require the JSON editor.')
        # Reject noncanonical names that would change when the table trims cells.
        labels=[r['name'] for r in obj['crew']]+[r['slot'] for r in obj['roles']]+[r['skill'] for r in obj['roles']]
        labels.extend(k for r in obj['crew'] for k in r['skills'])
        labels.extend(e for r in obj['crew']+obj['roles'] for e in r['equipment'])
        if any(n!=n.strip() for n in labels):raise ValueError('Names with surrounding whitespace require the JSON editor.')
        absent={n.casefold() for n in obj['absent']}
        for row in obj['crew']:
            ExpeditionEditor.add_row(self.tables['crew'],12,[row['name'],'yes' if row['available'] else 'no','yes' if row['name'].casefold() in absent else 'no','; '.join(row['equipment'])])
            for skill,score in row['skills'].items():
                ExpeditionEditor.add_row(self.tables['skills'],384,[row['name'],skill,score])
        for row in obj['roles']:
            ExpeditionEditor.add_row(self.tables['roles'],10,[row['slot'],row['skill'],row['minimum'],'yes' if row['required'] else 'no',row['priority'],'; '.join(row['equipment'])])

    @staticmethod
    def boolean(text):
        if text.casefold() not in ('yes','no'):raise ValueError('Enter yes or no for all boolean fields.')
        return text.casefold()=='yes'

    @staticmethod
    def equipment(text):
        return [s.strip() for s in text.split(';') if s.strip()]

    def draft(self):
        obj={'crew':[],'roles':[],'absent':[]};people={}
        for n,available,absent,equipment in ExpeditionEditor.cells(self.tables['crew']):
            if n.casefold() in people:raise ValueError('Duplicate crew name.')
            row={'name':n,'available':self.boolean(available),'skills':{},'equipment':self.equipment(equipment)}
            people[n.casefold()]=row;obj['crew'].append(row)
            if self.boolean(absent):obj['absent'].append(n)
        for n,skill,score in ExpeditionEditor.cells(self.tables['skills']):
            if n.casefold() not in people:raise ValueError('Skill row references an unknown player.')
            skills=people[n.casefold()]['skills']
            if skill.casefold() in {s.casefold() for s in skills}:raise ValueError('Duplicate skill for player.')
            skills[skill]=ExpeditionEditor.integer(score)
        for slot,skill,minimum,required,priority,equipment in ExpeditionEditor.cells(self.tables['roles']):
            obj['roles'].append({'slot':slot,'skill':skill,'minimum':ExpeditionEditor.integer(minimum),'required':self.boolean(required),'priority':ExpeditionEditor.integer(priority),'equipment':self.equipment(equipment)})
        return obj

    def validate_draft(self):
        try:
            obj=self.draft();validate(obj)
            raw=json.dumps(obj,ensure_ascii=False,separators=(',',':'))
            if len(raw)>32000:raise ValueError('Scenario too large.')
        except (ValueError,TypeError,KeyError) as exc:QMessageBox.warning(self,'Invalid crew draft',str(exc)[:300]);return
        self.result_draft=raw;self.accept()
