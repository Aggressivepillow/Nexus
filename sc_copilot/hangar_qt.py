"""Native ship fitting, optional isolated Erkul page, and offline reference atlas."""
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QDesktopServices,QColor
from PySide6.QtWidgets import (QWidget,QLabel,QHBoxLayout,QVBoxLayout,QPushButton,QFrame)
from . import loadout_board as b,model_view as mv,ship_hologram as sh,hull_schematic
from .loadout_board_qt import LoadoutPage
from .model_view_qt import ModelView as BaseView,Renderer
from .wheel_guard import PageComboBox,ClickTabWidget
from .mission_lifecycle import private_mode
from .atlas_qt import Atlas

def label(text,name=''):
    w=QLabel(str(text));w.setObjectName(name);w.setTextFormat(Qt.PlainText);w.setWordWrap(True);return w
def button(text,fn):
    w=QPushButton(text);w.clicked.connect(lambda:fn());return w
def addrow(layout,*widgets):
    row=QHBoxLayout()
    for w in widgets:row.addWidget(w)
    layout.addLayout(row)
def select(items):
    box=PageComboBox();box.addItems(items);return box
def panel():
    w=QFrame();w.setObjectName('panel');l=QVBoxLayout(w);l.setContentsMargins(16,14,16,14);return w,l
class SoftRenderer(Renderer):
    def draw(self,w,h,yaw,pitch,zoom,hidden,background,glow,picked,holo):
        return super().draw(w,h,yaw,pitch,zoom,hidden,background,(QColor('#28a6d2') if (self.model or {}).get('schematic') else QColor('#0d3644')) if holo else glow,picked,holo)
class ModelView(BaseView):
    def open(self,model,keep=False):
        if not self.renderer:
            try:self.renderer=SoftRenderer()
            except RuntimeError as exc:
                self.close_model(str(exc));return False
        return super().open(model,keep)
def add_model(view,entry,folder,models):
    if not entry:
        view.close_model('No matching local model.\nUse Holograms to inspect the available ships.')
        return
    try:
        model=sh.build(folder,entry,models) if entry['kind']=='ship' else mv.load(entry['path'])
        view.holo=True;view.open(model);view.zoom=1.43;view.pitch=29.;view.again()
    except (ValueError,OSError,RuntimeError) as e:view.close_model(str(e))
class Fit(LoadoutPage):
    def __init__(self,owner,folder=None):
        super().__init__(owner,folder)
        self.models=[]
        self.group=select(['All components',*b.ORDER,'Changed only'])
        self.group.currentIndexChanged.connect(self.redraw)
        self.undoStack={}
        self.undo=button('Undo',self.reverse)
        self.layout().itemAt(0).layout().insertWidget(2,self.group)
        self.layout().itemAt(0).layout().insertWidget(3,self.undo)
        self.mid,mid=panel()
        self.title=label('','sectionHeading');self.title.hide();mid.addWidget(self.title)
        self.model=ModelView();mid.addWidget(self.model,1)
        self.summary=label('','summary');mid.addWidget(self.summary,1)
        self.caption=label('','quiet');mid.addWidget(self.caption)
        self.headline=label('','cardNote');self.headline.setProperty('ink','accent');mid.addWidget(self.headline)
        self.cart=label('','note');mid.addWidget(self.cart)
        self.split.insertWidget(1,self.mid);self.split.setSizes([420,340,420])
        self.current_model=None;self.rendered=None;self.model.ringed.connect(self.pick_socket)
    def refresh(self):
        self.models=mv.listing(self.folder)
        self.rendered=self.current_model=None
        super().refresh()
        if self.ship and self.current_model is None:self.draw()

    def pick_socket(self,name):
        path=self.links.get(name)
        if path:
            if path not in self.combos:self.group.setCurrentIndex(0)
            if path in self.combos:
                widget=self.combos[path]
                self.left.ensureWidgetVisible(widget,20,90);widget.setFocus()
                self.model.mark(self.model.marks,(name,self.indices[name]))
                widget.setStyleSheet('border:2px solid #62eccb')
    def sync(self,entry,rows):
        arrow=entry['id']=='anvl_arrow'
        paths={'Nose gun':'hardpoint_gun_nose'}
        for side in ('left','right'):
            paths[side.title()+' gun']='hardpoint_weapon_wing_'+side if arrow else f'hardpoint_gun_{side}_wing'
            for pos in ('inner','outer'):
                paths[side.title()+' '+pos+' missile rack']=f'hardpoint_missile_wing_{side}_{pos}' if arrow else f'hardpoint_missilerack_{side}_wing_{pos}'
        def code(slot):return ((slot.get('part') or {}).get('class_name') or '').lower()
        items={m['id']:m for m in self.models if m['kind']=='item'}
        sig=[];self.links={}
        for pt in entry['points']:
            name=pt['name'];root=paths.get(name)
            if not root: sig.append('');continue
            below=[s for s in rows if s['path']==root or s['path'].startswith(root+'/')]
            guns=[s for s in below if s['kind']=='WeaponGun']
            target=guns[0] if len(guns)==1 else next((s for s in below if s['path']==root),{})
            self.links[name]=target.get('path',root)
            ident=code(target)
            if pt['type']=='missile_rack':
                rounds={code(s) for s in below if s['path']!=root}
                if len(rounds)==1 and '' not in rounds:ident+='__'+next(iter(rounds))
                else:ident=''
            sig.append(ident if ident in items and mv.fits(pt,items[ident]) else '')
        key=(entry['id'],tuple(sig))
        if self.rendered==key:return
        keep=self.rendered and self.rendered[0]==entry['id']
        try:
            base=mv.load(entry['path']);attached=[];marks=[];self.indices={}
            for pt,ident in zip(entry['points'],sig):
                item=mv.load(items[ident]['path']) if ident else None
                self.indices[pt['name']]=len(base['parts'])+len(attached)
                attached.append((pt,ident,item))
                center=tuple((a+b)/2 for a,b in zip(item['low'],item['high'])) if item else (0,0,0)
                marks.append((pt['name'],tuple(mv.apply(pt['matrix'],center)),bool(item)))
            self.model.holo=True
            if not self.model.open(mv.compose(base,attached),keep=bool(keep)):return
            if not keep:self.model.zoom=1.43;self.model.pitch=29.
            self.model.mark(marks);self.rendered=key
            self.caption.setText(f"{sum(bool(s) for s in sig)} of {len(sig)} model sockets shown. Click a ring to focus its slot. Missing or mixed attachments are omitted.")
        except (ValueError,OSError,RuntimeError) as e:
            self.rendered=None;self.model.close_model(str(e));self.caption.setText('Local model unavailable.')
    def remember(self,*,last=None,picks=None):
        if picks is not None:
            stack=self.undoStack.setdefault(self.ship['name'],[])
            stack.append(dict(self.chosen()));del stack[:-40]
        super().remember(last=last,picks=picks)
    def reverse(self):
        name=self.ship['name']
        if self.undoStack.get(name):
            super().remember(picks=self.undoStack[name].pop());self.draw()
    def redraw(self,*_):
        if self.ship:self.draw()
    def choose(self,name):
        self.group.blockSignals(True);self.group.setCurrentIndex(0);self.group.blockSignals(False)
        super().choose(name)
    def draw(self):
        ship=self.ship
        stock=b.slots(self.parts,ship);rows=b.slots(self.parts,ship,self.chosen())
        mode=self.group.currentText()
        shown=[s for s in rows if mode in ('All components',s['group']) or mode=='Changed only' and s['changed']]
        self.about.setText(b.note(ship,rows)+('  Private mode: changes are not saved.' if private_mode(self.owner) else '')+f"   /   {len(rows)} slots   /   {sum(s['editable'] for s in rows)} editable   /   {sum(s['changed'] for s in rows)} changes")
        self.reset.setEnabled(bool(self.chosen()))
        self.undo.setEnabled(bool(self.undoStack.get(ship['name'])))
        self.draw_slots(ship,shown)
        if not shown:self.left.setWidget(label('No matching slots in this view.','quiet'))
        cart=b.shopping(rows)
        self.draw_sheet(b.sheet(ship,stock,rows),cart)
        self.title.setText(ship['name']);self.title.show()
        key=str(ship.get('class_name') or ship['name'])
        entry=sh.find(key,self.models)
        if self.current_model!=key:
            self.current_model=key
            self.model.close_model('')
            self.rendered=None
            self.model.holo=True
            if not entry:
                size=hull_schematic.dimensions(ship)
                if size:
                    self.model.open(hull_schematic.build(ship));self.model.pitch=31.;self.model.zoom=1.05;self.model.again()
                    self.caption.setText('Approximate schematic • '+ ' × '.join(f'{v:g}' for v in size)+' m (length, width, height).')
                else:
                    self.caption.setText('No model or hull measurements available.')
            elif key.lower() not in ('anvl_arrow','aegs_gladius'):
                add_model(self.model,entry,self.folder,self.models)
                self.caption.setText('Local model • independent 3D view attachments')
        if entry and key.lower() in ('anvl_arrow','aegs_gladius'):
            self.sync(entry,rows)
        available=self.model.renderer is not None and self.model.renderer.model is not None
        self.summary.setVisible(not available);self.model.setVisible(available)
        self.summary.setText('COMPONENT GROUPS\n\n'+'\n'.join(f"{g}     {sum(s['group']==g for s in rows)}" for g in b.ORDER if any(s['group']==g for s in rows)))
        totals=b.totals(stock,rows)
        self.headline.setText('\n'.join(f"{s['name'].replace('Pilot damage per second','Pilot DPS').replace('Pilot sustained damage per second','Sustained DPS')}   {s['value']}"+(f"   (stock {s['was']})" if s['was'] else '') for s in totals if s['name'] in ('Pilot damage per second','Pilot sustained damage per second','Shield HP, all generators','Power made (segments)')))
        self.cart.setText(f"SHOPPING   /   Parts  {cart['parts']}  •  Stops  {len(cart['stops'])}\nUnpriced  {len(cart['unpriced'])}" if cart['parts'] else 'FACTORY FIT   /   No purchases')
    def combo(self,ship,slot,options):
        box=super().combo(ship,slot,options);box.setMaxVisibleItems(12)
        if slot['changed']:box.setStyleSheet('border:1px solid #57d9c5')
        return box
class Erkul(QWidget):
    def __init__(self):
        super().__init__()
        self.layoutBox=QVBoxLayout(self)
        self.status=label('Offline   /   Third-party site','quiet')
        self.load=button('Load Erkul',self.start)
        self.unload=button('Close site',self.stop)
        self.unload.setEnabled(False)
        self.browser=None
        addrow(self.layoutBox,label('https://erkul.games/','accent'),self.status,self.load,self.unload,
               button('Open in browser  ↗',lambda:QDesktopServices.openUrl(QUrl('https://erkul.games/'))))
        self.intro=label('Erkul   /   Live calculator\n\nLoad the official site in a temporary browser session. Erkul and its providers receive normal web requests.\n\nNexus does not send your build or read the page. Use the external browser for sign-in, downloads and external links.\nClosing the site clears the temporary session.','summary')
        self.layoutBox.addWidget(self.intro,1)
    def start(self):
        if self.browser:return
        try:
            from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage,QWebEngineSettings
            from PySide6.QtWebEngineWidgets import QWebEngineView
        except (ImportError,OSError):
            self.status.setText('Web engine unavailable. Use the external browser.');return
        class Site(QWebEnginePage):
            def acceptNavigationRequest(page,url,kind,main):
                if not main:return True
                ok=url.scheme()=='https' and url.host()=='erkul.games' and url.port(443)==443
                if not ok:self.status.setText('Outside link blocked')
                return ok
            def javaScriptConsoleMessage(page,*args):pass
            def chooseFiles(page,*args):return []
            def createWindow(page,*args):return None
        self.profile=QWebEngineProfile(self)
        if not self.profile.isOffTheRecord():
            self.status.setText('Temporary browser unavailable.');self.profile.deleteLater();return
        self.profile.downloadRequested.connect(lambda d:d.cancel())
        self.page=Site(self.profile)
        if hasattr(self.page,'permissionRequested'):
            self.page.permissionRequested.connect(lambda permission:permission.deny())
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard,False)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,False)
        self.browser=QWebEngineView(self);self.browser.setPage(self.page)
        self.browser.setContextMenuPolicy(Qt.NoContextMenu)
        self.intro.hide();self.layoutBox.addWidget(self.browser,1)
        self.load.setEnabled(False);self.unload.setEnabled(True)
        self.status.setText('Connecting…')
        self.browser.loadFinished.connect(lambda ok:self.status.setText('Temporary session' if ok else 'Could not load. Try the external browser.'))
        self.browser.load(QUrl('https://erkul.games/'))
    def stop(self):
        if self.browser is None:return
        import shiboken6
        self.browser.stop();self.layoutBox.removeWidget(self.browser)
        for w in (self.browser,self.page,self.profile):shiboken6.delete(w)
        self.browser=None;self.status.setText('Offline');self.intro.show()
        self.load.setEnabled(True);self.unload.setEnabled(False)

class Hangar(ClickTabWidget):
    def __init__(self,owner):
        super().__init__()
        self.fit=Fit(owner)
        self.live=Erkul()
        self.atlas=Atlas()
        self.addTab(self.fit,'Ship fitting')
        self.addTab(self.atlas,'Star map')
        self.addTab(self.live,'Erkul Live')
        self.setCurrentIndex(0)
