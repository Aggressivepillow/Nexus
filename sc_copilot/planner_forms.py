"""Graphical drafts for local planners. No optimizer runs until explicit execution."""
import json
import re
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QFormLayout,QLineEdit,
    QTableWidget,QPushButton,QLabel,QTabWidget,QWidget,QHBoxLayout,QMessageBox)
from .expedition_qt import ExpeditionEditor
from .condition_planner import validate as validate_repair
from .mission_economy import validate_cargo
from .ccu_chain import validate as validate_ccu
from .cargo_risk import validate as validate_risk
from .engineering import validate_timeline
from .crew_qt import CrewEditor
from .practice_compare import validate as validate_practice, METRICS

TIMELINE_FIELDS=('power','cooling','seconds','heat','shield','shield_max','shield_regen')
SUPPORTED=('/cargo-basket','/repair-plan','/repair-material-plan','/ccu-chain','/cargo-risk','/engineering-timeline','/practice-compare')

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
        if verb not in SUPPORTED:raise ValueError('Unsupported graphical planner.')
        self.verb=verb;self.result_draft=None;self.fields={};self.tables={}
        self.setWindowTitle({'/cargo-basket':'Cargo basket editor','/cargo-risk':'Market risk editor','/ccu-chain':'CCU chain editor','/engineering-timeline':'Engineering timeline editor','/practice-compare':'Paired practice measurement editor'}.get(verb,'Engineering repair editor'))
        self.resize(960,600)
        layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.tabs=QTabWidget();layout.addWidget(self.tabs)
        if verb=='/cargo-basket':
            validate_cargo(scenario)
            self.inputs(form,scenario,[('capacity','Cargo capacity (SCU)'),('budget','Budget (aUEC)'),('fees','Trip costs (aUEC)')])
            self.make_table('items','Commodities',['Name','Buy / SCU','Sell / SCU','Stock (SCU)','Demand (SCU)'],8,[[r[k] for k in CARGO_FIELDS] for r in scenario['items']])
        elif verb=='/ccu-chain':
            validate_ccu(scenario)
            self.inputs(form,scenario,[('currency','Currency code'),('start','Starting ship'),('target','Target ship'),('credit','Available store credit')])
            self.make_table('ships','Ship values',['Ship','Declared value'],64,[[r['name'],r['value']] for r in scenario['ships']])
            self.make_table('upgrades','Upgrade options',['From','To','Additional price','Kind (owned / credit-eligible / cash-only)','Confirmed (yes/no)'],256,
                [[r['from'],r['to'],r['price'],r['kind'],'yes' if r['confirmed'] else 'no'] for r in scenario['upgrades']])
        elif verb=='/cargo-risk':
            validate_risk(scenario)
            self.inputs(form,scenario,[('capacity','Cargo capacity (SCU)'),('budget','Budget (aUEC)')])
            self.make_table('cases','Market cases',['Case name','Trip fees'],5,[[s['name'],s['fees']] for s in scenario['scenarios']])
            self.make_table('quotes','Case commodity inputs',['Case (exact name)','Commodity','Buy / SCU','Sell / SCU','Stock','Demand'],40,
                [[s['name'],*[r[k] for k in CARGO_FIELDS]] for s in scenario['scenarios'] for r in s['items']])
        elif verb=='/practice-compare':
            validate_practice(scenario)
            self.inputs(form,scenario,[('version','Exact game patch'),('ship','Ship'),('test','Test name'),('baseline','Baseline configuration'),('variant','Variant configuration')])
            self.make_table('metrics','Selected metrics',['Metric key'],6,[[k] for k in scenario['metrics']])
            self.make_table('pairs','Paired measurements',['Trial number (1–30)','Metric key','Baseline value','Variant value'],180,
                [[i,k,pair['baseline'][k],pair['variant'][k]] for i,pair in enumerate(scenario['pairs'],1) for k in scenario['metrics']])
            hint=QLabel('Metric keys: '+', '.join(METRICS));hint.setWordWrap(True);layout.addWidget(hint)
        elif verb=='/engineering-timeline':
            base,stages=validate_timeline(scenario)
            stage_names=[r['name'] for r in stages]
            if any(n!=n.strip() for n in stage_names) or len({n.casefold() for n in stage_names})!=len(stage_names):
                raise ValueError('Graphical stages require distinct names without outer whitespace; use the JSON editor otherwise.')
            if any(';' in d or d!=d.strip() for r in base['systems'] for d in r['requires']):
                raise ValueError('Dependency labels containing semicolons or outer whitespace require the JSON editor.')
            self.inputs(form,base,[(k,k.replace('_',' ').title()) for k in TIMELINE_FIELDS])
            self.make_table('baseline_systems','Baseline systems (priority order)',['System','Power','Cooling','Condition %','Earlier dependencies (; separated)','Shield regeneration (yes/no)'],32,
                [[r['name'],r['power'],r['cooling'],r['condition'],'; '.join(r['requires']),'yes' if r['shield'] else 'no'] for r in base['systems']])
            self.make_table('stages','Timeline stages',['Stage','Seconds','Power override (blank = retain)','Cooling override (blank = retain)'],24,
                [[r['name'],r['seconds'],'' if r['power'] is None else r['power'],'' if r['cooling'] is None else r['cooling']] for r in stages])
            self.make_table('conditions','Condition overrides',['Stage (exact name)','System','Condition %'],768,
                [[r['name'],k,v] for r in stages for k,v in r['conditions'].items()])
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
        if self.verb=='/ccu-chain':
            obj={k:w.text().strip() for k,w in self.fields.items()}
            obj['credit']=decimal(obj['credit'])
            obj['ships']=[{'name':n,'value':decimal(v)} for n,v in ExpeditionEditor.cells(self.tables['ships'])]
            obj['upgrades']=[{'from':a,'to':b,'price':decimal(p),'kind':k,'confirmed':CrewEditor.boolean(y)} for a,b,p,k,y in ExpeditionEditor.cells(self.tables['upgrades'])]
            validate_ccu(obj);return obj
        if self.verb=='/cargo-risk':
            obj={k:whole(w.text().strip()) for k,w in self.fields.items()}
            cases={}
            for n,fees in ExpeditionEditor.cells(self.tables['cases']):
                if n in cases:raise ValueError('Duplicate market case.')
                cases[n]={'name':n,'fees':whole(fees),'items':[]}
            for n,*row in ExpeditionEditor.cells(self.tables['quotes']):
                if n not in cases:raise ValueError('Quote references unknown market case.')
                cases[n]['items'].append(dict(zip(CARGO_FIELDS,[row[0],*[whole(v) for v in row[1:]]])))
            obj['scenarios']=list(cases.values());validate_risk(obj);return obj
        if self.verb=='/practice-compare':
            obj={k:w.text().strip() for k,w in self.fields.items()}
            metrics=[k for k, in ExpeditionEditor.cells(self.tables['metrics'])]
            pairs={}
            for index,k,x,y in ExpeditionEditor.cells(self.tables['pairs']):
                i=whole(index)
                if not 1<=i<=30 or k not in metrics:raise ValueError('Unknown metric or invalid trial number.')
                pair=pairs.setdefault(i,{'baseline':{},'variant':{}})
                if k in pair['baseline']:raise ValueError('Duplicate trial metric.')
                pair['baseline'][k]=decimal(x);pair['variant'][k]=decimal(y)
            if sorted(pairs)!=list(range(1,len(pairs)+1)):raise ValueError('Trial numbers must be consecutive from 1.')
            obj.update(metrics=metrics,pairs=[pairs[i] for i in sorted(pairs)])
            validate_practice(obj);return obj
        if self.verb=='/engineering-timeline':
            base={k:decimal(w.text().strip()) for k,w in self.fields.items()}
            base['systems']=[{'name':n,'power':decimal(p),'cooling':decimal(c),'condition':decimal(h),
                'requires':[s.strip() for s in deps.split(';') if s.strip()],'shield':CrewEditor.boolean(y)}
                for n,p,c,h,deps,y in ExpeditionEditor.cells(self.tables['baseline_systems'])]
            stages=[{'name':n,'seconds':decimal(t),'power':decimal(p) if p else None,'cooling':decimal(c) if c else None,'conditions':{}}
                for n,t,p,c in ExpeditionEditor.cells(self.tables['stages'])]
            by_name={r['name']:r for r in stages}
            if len({n.casefold() for n in by_name})!=len(stages):raise ValueError('Distinct stage names required.')
            for stage,n,v in ExpeditionEditor.cells(self.tables['conditions']):
                if stage not in by_name or n in by_name[stage]['conditions']:raise ValueError('Unknown stage or duplicate condition override.')
                by_name[stage]['conditions'][n]=decimal(v)
            obj={'baseline':base,'stages':stages};validate_timeline(obj);return obj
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
