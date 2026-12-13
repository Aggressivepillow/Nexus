"""Native tree editor for explicit, locally saved configuration drafts."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLineEdit,QTreeWidget,QTreeWidgetItem,
                               QPushButton,QPlainTextEdit,QLabel,QHBoxLayout,QComboBox,QInputDialog)
from .configurations import ALLOWED, MAX_DEPTH, MAX_NODES, canonical, command, parse

class ConfigurationEditor(QDialog):
    def __init__(self,kb,parent=None):
        super().__init__(parent);self.kb=kb
        self.setWindowTitle('Recursive equipment drafts');self.resize(880,650)
        layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.ship=QLineEdit();self.draft=QLineEdit();self.saved=QLineEdit()
        for title,field in [('Exact snapshot ship',self.ship),('New draft name',self.draft),('Existing draft name',self.saved)]:
            field.setMaxLength(100);form.addRow(title,field)
        self.tree=QTreeWidget();self.tree.setColumnCount(3);self.tree.setHeaderLabels(['Exact port','Equipment type','Exact item / uuid:… / stock']);layout.addWidget(self.tree)
        self.port=QLineEdit();self.kind=QComboBox();self.kind.addItems(sorted(ALLOWED));self.item=QLineEdit('stock')
        for title,field in [('Port to add',self.port),('Type',self.kind),('Item selector',self.item)]:
            if isinstance(field,QLineEdit):field.setMaxLength(100)
            form.addRow(title,field)
        self.result=QPlainTextEdit();self.result.setReadOnly(True)
        def buttons(items):
            row=QHBoxLayout();layout.addLayout(row)
            for title,fn in items:
                b=QPushButton(title);b.clicked.connect(lambda checked=False,f=fn:self.guard(f));row.addWidget(b)
        buttons([('Find root candidates',lambda:self.pick(False)),('Find child candidates',lambda:self.pick(True))])
        buttons([('Add root',lambda:self.add(False)),('Add child',lambda:self.add(True)),('Remove selected',self.remove)])
        buttons([('Open saved draft',self.open_saved),('Validate draft',self.check),('Save as new',self.save_draft)])
        note=QLabel('Find compatible root or child candidates, or enter exact port and item selectors manually. Unspecified ports are unvalidated. No game changes. Save as a new name; existing drafts are not overwritten.');note.setWordWrap(True);layout.addWidget(note);layout.addWidget(self.result)
    def guard(self,fn):
        try:fn()
        except (ValueError,ArithmeticError) as e:self.result.setPlainText(str(e))
    def append(self,node,parent=None):
        row=QTreeWidgetItem([node[k] for k in ('port','kind','item')]);row.setFlags(row.flags()|Qt.ItemFlag.ItemIsEditable)
        if parent is None:self.tree.addTopLevelItem(row)
        else:parent.addChild(row);parent.setExpanded(True)
        for child in node['children']:self.append(child,row)
        return row
    def manifest(self):
        total=0
        def read(row,depth):
            nonlocal total
            total+=1
            if total>MAX_NODES or depth>MAX_DEPTH:raise ValueError('Configuration node/depth limit exceeded.')
            return dict(port=row.text(0),kind=row.text(1),item=row.text(2),children=[read(row.child(i),depth+1) for i in range(row.childCount())])
        return [read(self.tree.topLevelItem(i),1) for i in range(self.tree.topLevelItemCount())]
    def add(self,child):
        parent=self.tree.currentItem() if child else None
        if child and parent is None:raise ValueError('Select a parent first.')
        def size(nodes):return sum(1+size(n['children']) for n in nodes)
        if size(self.manifest())>=MAX_NODES:raise ValueError('Node limit reached.')
        depth=1;cur=parent
        while cur is not None:depth+=1;cur=cur.parent()
        if depth>MAX_DEPTH:raise ValueError('Depth limit reached.')
        if not self.port.text().strip() or not self.item.text().strip():raise ValueError('Enter port and item selector.')
        row=self.append(dict(port=self.port.text(),kind=self.kind.currentText(),item=self.item.text(),children=[]),parent);self.tree.setCurrentItem(row)
    def pick(self,child):
        from .configurations import compatible_choices
        parent=self.tree.currentItem() if child else None
        if child and parent is None:raise ValueError('Select a parent first.')
        ancestors=[];cursor=parent
        while cursor is not None:
            ancestors.insert(0,dict(port=cursor.text(0),kind=cursor.text(1),item=cursor.text(2)))
            cursor=cursor.parent()
        used=[parent.child(i).text(0) for i in range(parent.childCount())] if parent is not None else [self.tree.topLevelItem(i).text(0) for i in range(self.tree.topLevelItemCount())]
        def choose(title,options):
            if not options:raise ValueError('No documented candidates for this selection.')
            value,ok=QInputDialog.getItem(self,title,title,options,0,False)
            return value if ok else None
        # Each modal selection releases the database connection before displaying.
        with self.kb.connect() as db:ports=compatible_choices(db,self.ship.text(),ancestors,used)
        port=choose('Select unassigned editable port',ports)
        if port is None:return
        with self.kb.connect() as db:kinds=compatible_choices(db,self.ship.text(),ancestors,used,port)
        kind=choose('Select documented component type',kinds)
        if kind is None:return
        with self.kb.connect() as db:choices=compatible_choices(db,self.ship.text(),ancestors,used,port,kind)
        options={f'{name} — {uid}'+(' (stock)' if stock else ''):uid for name,uid,stock in choices}
        selected=choose('Select snapshot-compatible candidate',list(options))
        if selected is None:return
        self.port.setText(port);self.kind.setCurrentText(kind);self.item.setText(options[selected])
        self.result.setPlainText('Candidate filled. Use Add child or Add root as appropriate; validate the entire draft before saving.')
    def remove(self):
        row=self.tree.currentItem()
        if row is None:raise ValueError('Select a node first.')
        parent=row.parent()
        if parent is None:self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(row))
        else:parent.removeChild(row)
    def open_saved(self):
        # Read stored data only, including stale drafts; validation is explicit before saving.
        from .configurations import name_text,tables
        with self.kb.connect() as db:
            tables(db);r=db.execute('SELECT ship,body FROM recursive_configurations WHERE name=?',(name_text(self.saved.text()),)).fetchone()
        if not r:raise ValueError('Saved draft not found.')
        nodes=parse(r[1]);self.tree.clear();self.ship.setText(r[0]);self.draft.clear()
        for n in nodes:self.append(n)
        self.result.setPlainText('Opened stored draft. Validate against current data before saving under a new name.')
    def check(self):self.result.setPlainText(command(self.kb,'/configuration-check',[self.ship.text(),canonical(self.manifest())]))
    def save_draft(self):self.result.setPlainText(command(self.kb,'/configuration-save',[self.draft.text(),self.ship.text(),canonical(self.manifest())]))
