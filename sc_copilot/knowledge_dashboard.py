"""Read-only, on-demand knowledge inventory and local scheduler view."""
import json
import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QProgressBar, QHeaderView,
                               QAbstractItemView, QPlainTextEdit)
from . import eastern
from .knowledge_sync import audit_snapshot, TARGETS, next_target, outcome_kind
from .wheel_guard import ClickTabWidget


def size(value):
    return 'Unavailable' if value is None else f'{value/1048576:,.2f} MiB'


def table(headers):
    view=QTableWidget(0,len(headers))
    view.setHorizontalHeaderLabels(headers)
    view.verticalHeader().hide()
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    view.horizontalHeader().setStretchLastSection(True)
    view.setAlternatingRowColors(True)
    return view


def fill(view,rows):
    view.setRowCount(0)
    view.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            item=QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            view.setItem(i,j,item)


class Dashboard(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self.setWindowTitle('Knowledge dashboard')
        self.resize(940,610)
        layout=QVBoxLayout(self)
        heading=QHBoxLayout()
        self.summary=QLabel('Local knowledge')
        self.summary.setWordWrap(True)
        heading.addWidget(self.summary,1)
        self.reload=QPushButton('Refresh from disk')
        self.reload.clicked.connect(self.refresh)
        heading.addWidget(self.reload)
        layout.addLayout(heading)
        def label():
            widget=QLabel()
            widget.setTextFormat(Qt.TextFormat.PlainText)
            widget.setWordWrap(True)
            layout.addWidget(widget)
            return widget
        self.storage=label()
        self.sync=label()
        self.note=label()
        self.pages=ClickTabWidget()
        layout.addWidget(self.pages,1)
        self.coverage=table(['Collection','Version','Coverage','Stored / indexed','Missing','Missing ID sample'])
        self.coverage.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Fixed)
        self.coverage.setColumnWidth(2,155)
        self.categories=table(['Category','Records'])
        self.jobs=table(['Sync target','Last success (local)','Next eligible','Last outcome'])
        self.audit=QPlainTextEdit()
        self.audit.setReadOnly(True)
        for widget,title in ((self.coverage,'Indexed details'),(self.categories,'All categories'),
                             (self.jobs,'Sync activity'),(self.audit,'Audit report')):
            self.pages.addTab(widget,title)
        self.timer=QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.update_sync)

    def showEvent(self,event):
        super().showEvent(event)
        self.update_sync()
        self.timer.start()

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def update_sync(self):
        owner=self.owner
        settings=owner.knowledge_sync_settings
        enabled=settings.value('enabled','no')=='yes'
        now=int(time.time())
        deadlines={t:owner.sync_number('due/'+t) for t in TARGETS}
        due=next_target(deadlines,now,owner.sync_number('cursor')%len(TARGETS))
        rows=[]
        for t in TARGETS:
            success=owner.sync_number('success/'+t)
            last=f'{eastern.wall(success):%b %d} {eastern.clock(success)}' if 0<success<=now else 'No record'
            delay=max(deadlines[t],owner.sync_number('due'))-now
            state=str(settings.value('result/'+t,''))
            rows.append((t,last,('Due' if delay<=0 else f'In {(delay+59)//60} min') if enabled else 'Paused',
                         outcome_kind(t,state) if state else 'No attempt'))
        fill(self.jobs,rows)
        successful=sum(0<owner.sync_number('success/'+t)<=now for t in TARGETS)
        status='Enabled' if enabled else 'Disabled'
        if enabled:status+=' · Next due target when idle: '+(due[1] if due else 'none due')
        self.sync.setText(f'Automatic sync: {status} · {successful}/{len(TARGETS)} targets with a recorded success')

    def refresh(self):
        kb=self.owner.kb
        if self.owner.run_job(lambda:json.dumps(audit_snapshot(kb)),self.render):
            self.reload.setEnabled(False)
            self.note.setText('Reading the local database…')
        else:
            self.note.setText('Another task is running. Refresh when it finishes.')

    def render(self,raw):
        self.reload.setEnabled(True)
        try:data=json.loads(raw)
        except ValueError:
            self.note.setText('Audit failed. Any previous readings are stale.')
            return
        counts=data['counts']
        self.summary.setText(f"{sum(counts.values()):,} records  ·  {len(counts)} populated categories  ·  {len(data['empty'])} empty tracked categories")
        self.storage.setText(f"Database file {size(data['database'])}  ·  Write-ahead log {size(data['wal'])}  ·  Wiki cache {size(data['cache'])}")
        self.note.setText(f'Snapshot at {eastern.clock(time.time(),True)}. '+'Percentages cover locally indexed IDs only. '+'. '.join(data['warnings']))
        fill(self.categories,[(k,f'{counts.get(k,0):,}') for k in sorted(set(counts)|set(data['empty']))])
        rows=[]
        for d in data['details']:
            name=d['target'].removesuffix('_details').replace('_',' ').title()
            scope=d['version'] or ('Unknown' if name=='Commodities' else 'Archive')
            if not d.get('indexed'):
                rows.append((name,scope,d.get('error','No index'),'—','—','—'))
            else:
                rows.append((name,scope,'',f"{d['covered']:,} / {d['indexed']:,}",f"{d['missing']:,}",
                             ', '.join(x[:128] for x in d['next_ids'][:8]) or 'None'))
        fill(self.coverage,rows)
        for i,d in enumerate(data['details']):
            if not d.get('indexed'):continue
            bar=QProgressBar()
            bar.setRange(0,d['indexed'])
            bar.setValue(d['covered'])
            bar.setFormat(str(100*d['covered']//d['indexed'])+'%')
            self.coverage.setCellWidget(i,2,bar)
        self.audit.setPlainText(data['report'])
        self.update_sync()
