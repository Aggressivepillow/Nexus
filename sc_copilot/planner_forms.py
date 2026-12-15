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
SUPPORTED=('/cargo-basket','/repair-plan','/repair-material-plan','/ccu-chain','/cargo-risk','/engineering-timeline','/practice-compare','/shield-stress','/engineering-faults','/history-recommend','/industry-options','/crew-workload','/operation-decision')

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
        if verb in ('/shield-stress','/engineering-faults','/history-recommend'):
            from .recent_forms import validate
            validate(verb,scenario)
        if verb=='/industry-options':
            from .industry_options import compare
            compare(scenario,validate_only=True)
        if verb=='/crew-workload':
            from .crew_workload import plan
            plan(scenario,validate_only=True)
            if any(';' in v or v!=v.strip() for r in scenario['crew']+scenario['tasks'] for v in r['equipment']):
                raise ValueError('Equipment labels containing semicolons or outer whitespace require the JSON editor.')
        self.verb=verb;self.result_draft=None;self.fields={};self.tables={}
        self.setWindowTitle({'/cargo-basket':'Cargo basket editor','/cargo-risk':'Market risk editor','/ccu-chain':'CCU chain editor','/engineering-timeline':'Engineering timeline editor','/practice-compare':'Paired practice measurement editor','/shield-stress':'Shield stress editor','/engineering-faults':'Engineering fault review editor','/history-recommend':'Historical activity screening editor','/industry-options':'Industrial alternatives editor','/crew-workload':'Crew workload editor','/operation-decision':'Integrated operation decision editor'}.get(verb,'Engineering repair editor'))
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
        elif verb=='/industry-options':
            self.inputs(form,scenario,[('activity','Mining or salvage'),('patch','Exact patch'),('crew','Crew count'),('budget','Budget (aUEC)'),('raw_capacity','Raw capacity (SCU)'),('output_capacity','Output capacity (SCU)')])
            self.make_table('materials','Input materials',['Material','Raw SCU'],16,[[r['name'],r['raw_scu']] for r in scenario['materials']])
            self.make_table('options','Processing alternatives',['Method','Confirmed (yes/no)','Costs (aUEC)','Work min','Travel min','Handling min','Processing min'],12,[[r['name'],'yes' if r['confirmed'] else 'no',*[r[k] for k in ('costs','work','travel','handling','processing')]] for r in scenario['options']])
            self.make_table('outputs','Outputs per method',['Method (exact name)','Material (exact name)','Yield %','Price / SCU','Demand SCU'],192,[[r['name'],n,o['yield_pct'],o['price'],o['demand_scu']] for r in scenario['options'] for n,o in r['outputs'].items()])
        elif verb=='/crew-workload':
            self.inputs(form,scenario,[('minutes','Operation horizon (minutes)')])
            self.make_table('people','Crew members',['Name','Max workload min','Rest min','Personal equipment (; separated)'],8,[[r['name'],r['max_minutes'],r['rest'],'; '.join(r['equipment'])] for r in scenario['crew']])
            self.make_table('skills','Crew skills',['Crew (exact name)','Role','Skill score'],256,[[r['name'],k,v] for r in scenario['crew'] for k,v in r['skills'].items()])
            self.make_table('availability','Availability windows',['Crew (exact name)','Start min','End min'],96,[[r['name'],a,b] for r in scenario['crew'] for a,b in r['available']])
            self.make_table('tasks','Operational tasks',['Task','Role','Start min','End min','Minimum skill','Equipment (; separated)','Required (yes/no)','Priority'],12,[[r['name'],r['role'],r['start'],r['end'],r['minimum'],'; '.join(r['equipment']),'yes' if r['required'] else 'no',r['priority']] for r in scenario['tasks']])
        elif verb=='/shield-stress':
            self.inputs(form,scenario,[('patch','Exact game patch'),('seconds','Scenario seconds'),('initial_pct','Initial shield %')])
            self.make_table('events','Damage events',['Time (seconds)','Damage'],128,[[r['at'],r['damage']] for r in scenario['events']])
            self.make_table('shields','Shield alternatives',['Exact name or UUID selector','Capacity retained %','Regeneration retained %'],8,[[r['shield'],r['capacity_pct'],r['regen_pct']] for r in scenario['shields']])
        elif verb=='/engineering-faults':
            self.inputs(form,scenario,[('patch','Exact game patch')])
            if any(';' in d or d!=d.strip() for r in scenario['systems'] for d in r['requires']):
                raise ValueError('Dependency labels containing semicolons or outer whitespace require the JSON editor.')
            self.make_table('faults','Systems in dependency order',['System','Condition % (blank = unknown)','Minimum %','Observed (online/offline/unknown)','Earlier dependencies (; separated)','Weight'],24,
                [[r['name'],'' if r['condition'] is None else r['condition'],r['minimum'],r['observed'],'; '.join(r['requires']),r['weight']] for r in scenario['systems']])
        elif verb=='/operation-decision':
            from .recent_forms import validate
            validate(verb,scenario)
            if any(';' in role or role!=role.strip() for role in scenario['crew_roles']):raise ValueError('Role labels with semicolons or outer whitespace require the JSON editor.')
            h=scenario['history']
            self.inputs(form,h,[('patch','Exact patch'),('ship','Ship'),('location','Location'),('minutes','Available minutes'),('max_loss','Observed loss limit (aUEC)'),('min_attempts','Minimum attempts'),('min_completion','Minimum completion %')])
            self.inputs(form,{'profession':scenario['profession'],'roles':'; '.join(scenario['crew_roles']),**{'fuel_'+k:('' if v is None else v) for k,v in scenario['fuel'].items()}},[('profession','Profession'),('roles','Required crew roles (; separated)'),('fuel_remaining','Fuel remaining (blank = unknown)'),('fuel_required','Fuel required'),('fuel_reserve','Fuel reserve')])
            self.make_table('candidates','Historical candidates',['Activity','Availability confirmed (yes/no)'],19,[[r['activity'],'yes' if r['confirmed'] else 'no'] for r in h['candidates']])
            self.make_table('checks','Profession checks',['Check key','State (confirmed/blocked/unknown)'],20,list(scenario['checks'].items()))
            from .profession_workflow import requirements
            hint=QLabel('Check keys for the initial profession: '+', '.join(requirements(scenario['profession'].strip().casefold()))+'. Missing checks remain unknown. If changing profession, consult /profession-workflow.');hint.setWordWrap(True);layout.addWidget(hint)
        elif verb=='/history-recommend':
            self.inputs(form,scenario,[('patch','Exact game patch'),('ship','Ship'),('location','Location'),('minutes','Available minutes'),('max_loss','Maximum observed loss (aUEC)'),('min_attempts','Minimum attempts'),('min_completion','Minimum completion %')])
            self.make_table('candidates','Candidate activities',['Activity','Availability confirmed (yes/no)'],19,[[r['activity'],'yes' if r['confirmed'] else 'no'] for r in scenario['candidates']])
            from .activity_history import ACTIVITIES
            hint=QLabel('Activity keys: '+', '.join(ACTIVITIES));hint.setWordWrap(True);layout.addWidget(hint)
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
        if self.verb=='/industry-options':
            from .industry_options import compare
            obj={k:w.text().strip() for k,w in self.fields.items()}
            obj['crew']=whole(obj['crew'])
            for k in ('budget','raw_capacity','output_capacity'):obj[k]=decimal(obj[k])
            obj['materials']=[{'name':n,'raw_scu':decimal(q)} for n,q in ExpeditionEditor.cells(self.tables['materials'])]
            options={}
            for n,y,*v in ExpeditionEditor.cells(self.tables['options']):
                if n in options:raise ValueError('Duplicate processing method.')
                options[n]={'name':n,'confirmed':CrewEditor.boolean(y),**dict(zip(('costs','work','travel','handling','processing'),map(decimal,v))),'outputs':{}}
            for n,m,y,p,d in ExpeditionEditor.cells(self.tables['outputs']):
                if n not in options or m in options[n]['outputs']:raise ValueError('Unknown method or duplicate output.')
                options[n]['outputs'][m]={'yield_pct':decimal(y),'price':decimal(p),'demand_scu':decimal(d)}
            obj['options']=list(options.values());compare(obj,validate_only=True);return obj
        if self.verb=='/crew-workload':
            from .crew_workload import plan
            def gear(v):return [s.strip() for s in v.split(';') if s.strip()]
            people={}
            for n,m,r,g in ExpeditionEditor.cells(self.tables['people']):
                if n in people:raise ValueError('Duplicate crew member.')
                people[n]={'name':n,'max_minutes':whole(m),'rest':whole(r),'equipment':gear(g),'skills':{},'available':[]}
            for n,k,v in ExpeditionEditor.cells(self.tables['skills']):
                if n not in people or k in people[n]['skills']:raise ValueError('Unknown crew member or duplicate skill.')
                people[n]['skills'][k]=whole(v)
            for n,a,b in ExpeditionEditor.cells(self.tables['availability']):
                if n not in people:raise ValueError('Unknown crew member for availability.')
                people[n]['available'].append([whole(a),whole(b)])
            obj={'minutes':whole(self.fields['minutes'].text().strip()),'crew':list(people.values()),'tasks':[{'name':n,'role':r,'start':whole(a),'end':whole(b),'minimum':whole(m),'equipment':gear(g),'required':CrewEditor.boolean(y),'priority':whole(p)} for n,r,a,b,m,g,y,p in ExpeditionEditor.cells(self.tables['tasks'])]}
            plan(obj,validate_only=True);return obj
        if self.verb=='/operation-decision':
            from .recent_forms import validate
            h={k:self.fields[k].text().strip() for k in ('patch','ship','location','minutes','max_loss','min_attempts','min_completion')}
            for k in ('minutes','max_loss','min_attempts','min_completion'):h[k]=whole(h[k])
            h['candidates']=[{'activity':a,'confirmed':CrewEditor.boolean(y)} for a,y in ExpeditionEditor.cells(self.tables['candidates'])]
            checks={}
            for k,v in ExpeditionEditor.cells(self.tables['checks']):
                if k in checks:raise ValueError('Duplicate profession check.')
                checks[k]=v
            fuel={k:(decimal(v) if v else None) for k in ('remaining','required','reserve') for v in [self.fields['fuel_'+k].text().strip()]}
            obj={'history':h,'profession':self.fields['profession'].text().strip(),'checks':checks,'fuel':fuel,'crew_roles':[s.strip() for s in self.fields['roles'].text().split(';') if s.strip()]}
            validate(self.verb,obj);return obj
        if self.verb in ('/shield-stress','/engineering-faults','/history-recommend'):
            from .recent_forms import validate
            obj={k:w.text().strip() for k,w in self.fields.items()}
            if self.verb=='/shield-stress':
                for k in ('seconds','initial_pct'):obj[k]=decimal(obj[k])
                obj['events']=[{'at':decimal(t),'damage':decimal(d)} for t,d in ExpeditionEditor.cells(self.tables['events'])]
                obj['shields']=[{'shield':n,'capacity_pct':decimal(c),'regen_pct':decimal(r)} for n,c,r in ExpeditionEditor.cells(self.tables['shields'])]
            elif self.verb=='/engineering-faults':
                obj['systems']=[{'name':n,'condition':decimal(c) if c else None,'minimum':decimal(m),'observed':o,'requires':[s.strip() for s in deps.split(';') if s.strip()],'weight':decimal(w)} for n,c,m,o,deps,w in ExpeditionEditor.cells(self.tables['faults'])]
            else:
                for k in ('minutes','max_loss','min_attempts','min_completion'):obj[k]=whole(obj[k])
                obj['candidates']=[{'activity':a,'confirmed':CrewEditor.boolean(y)} for a,y in ExpeditionEditor.cells(self.tables['candidates'])]
            validate(self.verb,obj);return obj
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
