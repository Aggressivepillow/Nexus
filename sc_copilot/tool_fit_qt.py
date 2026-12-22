"""Tools tab of the Live displays window: mining lasers, modules, salvage heads and tractor beams, plus the fit editor.

Each tool gets an animated head drawn in Nexus's own style: a beam in the tool's own colour, as wide as its power and
as unsteady as its instability; salvage heads sweep scraper beams as wide as their modules' radius; tractor beams
pulse rings out to their range. Module sockets glow, and active modules pulse while you are mining or salvaging.
The Gadget box picks the mining gadget you placed on the rock; it is drawn on the rock and counted in each laser's figures.
"""
import math
import sqlite3
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QPainterPath,QPen,QPolygonF
from PySide6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QFormLayout,QLabel,QPushButton,QScrollArea,QVBoxLayout,QWidget
from .paint_qt import Display,SEV_COLOR,card,halo,text
from .theme import SCREEN as COLORS      # a cockpit screen: dark in the light look too
from .wheel_guard import PageComboBox
from .tool_fit import Catalog,KIND_LABEL,beam_color,gadget_text,modifier_text,mounts,resolve

SOURCE={'game':('GAME','ok'),'yours':('YOUR FIT','accent'),'stock':('STOCK','muted')}
EMPTY='(empty)'


def ship_record(kb,ship_class):
    if kb is None or not ship_class:return None
    from .ship_catalog import by_class
    try:return by_class(kb,ship_class)
    except (sqlite3.Error,ValueError):return None   # Missing or damaged knowledge only hides the tab's contents.


class ToolsView(Display):
    def __init__(self,kb=None,fits=None,parent=None):
        super().__init__(parent);self.kb=kb;self.fits=fits;self.catalog=Catalog(kb);self.key=None;self.ship=None;self.fitted=[]
        self.edit=QPushButton('Edit my fit',self);self.edit.setToolTip('Pick the laser, head and modules you actually fitted on this ship.')
        self.edit.clicked.connect(self.open_editor);self.edit.hide()
        self.gadget=None;self.gadget_box=PageComboBox(self);self.gadget_box.addItem('No gadget',None)   # Wheel-guarded: the tab sits in the scrolling main window.
        self.gadget_box.setToolTip('The mining gadget you placed on the rock. Its modifiers are added to your laser figures.\nOne gadget per rock: more can make the deposit explode.')
        self.gadget_box.currentIndexChanged.connect(self.pick_gadget);self.gadget_box.hide();self.gadget_names=()

    def refresh(self,values,force=False):
        ship_class=values.get('ship_class');names=values.get('weapon_names') or ()
        key=(ship_class,tuple(names),repr(self.fits.get(ship_class)) if self.fits else None)   # By content: a ship without a saved fit gives a new empty dict each time.
        if key==self.key and not force:return
        self.key=key
        if not self.ship or self.ship.get('class_name','').casefold()!=str(ship_class).casefold():self.ship=ship_record(self.kb,ship_class)
        saved=self.fits.get(ship_class) if self.fits else {}
        self.fitted=resolve(self.catalog,self.ship,saved,names) if self.ship else []
        self.fill_gadgets()

    def mining(self):return any(f.mount.kind=='WeaponMining' for f in self.fitted)

    def fill_gadgets(self):
        """Offer the knowledge base's mining gadgets, keeping the current pick when it is still known."""
        gadgets=self.catalog.gadgets();names=tuple(g.name for g in gadgets)
        if names==self.gadget_names:return
        current=self.gadget.name if self.gadget else None;self.gadget_names=names;self.by_name={g.name:g for g in gadgets}
        self.gadget_box.blockSignals(True);self.gadget_box.clear();self.gadget_box.addItem('No gadget',None)
        for g in gadgets:self.gadget_box.addItem(g.name,g.name);self.gadget_box.setItemData(self.gadget_box.count()-1,gadget_text(g),Qt.ItemDataRole.ToolTipRole)
        self.gadget_box.setCurrentIndex(max(0,self.gadget_box.findData(current)) if current else 0);self.gadget_box.blockSignals(False)
        self.gadget=self.by_name.get(current)

    def pick_gadget(self,_=None):
        self.gadget=getattr(self,'by_name',{}).get(self.gadget_box.currentData());self.update()

    def set_view(self,view,t):
        if view is not None and view.fresh:self.refresh(view.values)
        super().set_view(view,t);self.place_controls()

    def place_controls(self):
        """Show the fit button and gadget box only over tool cards. Not from `draw`: showing a widget there repaints again."""
        v=self.view;cards=bool(v is not None and v.fresh and v.values.get('ship_class') and self.ship is not None and self.fitted)
        for widget,on in ((self.edit,cards),(self.gadget_box,cards and self.mining() and bool(self.gadget_names))):
            if widget.isHidden()==on:widget.setVisible(on);widget.raise_()

    def beam(self):
        """Colour of the first mining laser or salvage head, for the Ship tab's beam effect."""
        tool=next((f.tool for f in self.fitted if f.tool and f.tool.kind in ('WeaponMining','SalvageHead')),None)
        return QColor(*beam_color(tool.name)) if tool else None

    def resizeEvent(self,event):
        self.edit.move(self.width()-self.edit.sizeHint().width()-10,8)
        self.gadget_box.resize(max(150,self.gadget_box.sizeHint().width()),self.edit.sizeHint().height())
        self.gadget_box.move(self.edit.x()-self.gadget_box.width()-8,8);super().resizeEvent(event)

    def draw(self,p):
        v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        if not v.values.get('ship_class'):return self.waiting(p,'Sit in a ship to see its mining and salvage tools.')
        if self.ship is None:return self.waiting(p,f"{v.values['ship_class']} is not in the knowledge base yet.\nRefresh it in the Knowledge tab.")
        if not self.fitted:return self.waiting(p,f"{self.ship.get('name')} has no mining laser, salvage head or tractor beam mounts.")
        w,h=self.width(),self.height();busy=v.scene in ('mining','salvage');t=self.t
        text(p,QRectF(12,6,w-(340 if self.gadget_box.isVisible() else 160),28),self.ship.get('name','Ship')+' · tools',18,COLORS['text'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=True)
        rows=len(self.fitted);top=40;rh=max(110,(h-top-22)/max(1,rows))
        for i,f in enumerate(self.fitted):self.card(p,QRectF(10,top+i*rh,w-20,rh-8),f,busy,t)
        note='Stats from the knowledge base. Combined power and modifiers are estimates, not the game\'s exact stacking.'
        if self.gadget is not None and self.mining():note='Gadget '+gadget_text(self.gadget)+'. One gadget per rock.  '+note
        text(p,QRectF(0,h-18,w,16),note,11,COLORS['muted'])

    def card(self,p,rect,f,busy,t):
        card(p,rect)
        tool=f.tool;col=QColor(*beam_color(tool.name if tool else None))
        icon=QRectF(rect.x()+8,rect.y()+8,min(rect.height()-16,rect.width()*0.22),rect.height()-16)
        self.head(p,icon,f,col,busy,t)
        x=icon.right()+12;tw=rect.right()-x-10
        label,scol=SOURCE[f.source]
        text(p,QRectF(x,rect.y()+6,tw,22),f.mount.label.upper()+(f'  S{f.mount.size}' if f.mount.size is not None else ''),12,COLORS['muted'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        text(p,QRectF(x,rect.y()+6,tw,22),label,12,COLORS[scol],Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,bold=True)
        text(p,QRectF(x,rect.y()+26,tw,26),tool.name if tool else 'Unknown part',18,col.name() if tool else COLORS['muted'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=True)
        combo=f.combined(self.gadget);stats=tool.stats if tool else {};chips=[]
        if tool and tool.kind=='WeaponMining':
            if 'power_max' in stats:
                est=combo.get('power_max');chips.append(f"Power {stats.get('power_min',0):,.0f}–{stats['power_max']:,.0f}"+(f" (≈{est:,.0f} with modules)" if est and est!=round(stats['power_max']) else ''))
            if 'optimal_range' in stats:chips.append(f"Range {stats['optimal_range']:.0f}/{stats.get('max_range',0):.0f} m")
            if 'extraction' in stats:chips.append(f"Extraction {stats['extraction']:,.0f}")
            if self.gadget is not None:chips.append('+ '+self.gadget.name+' gadget')
            chips+= [modifier_text(k,v) for k,v in sorted(combo['modifiers'].items())]
        elif tool and tool.kind=='SalvageHead':
            if 'range' in stats:chips.append(f"Range {stats['range']:.0f} m")
        elif tool and tool.kind=='TractorBeam':
            if 'range' in stats:chips.append(f"Range {stats['range']:.0f} m (full strength {stats.get('full_strength',0):.0f} m)")
            if 'force_max' in stats:chips.append(f"Force up to {stats['force_max']:,.0f} N")
        cx=x;cy=rect.y()+56
        for chip in chips[:10]:
            cw=len(chip)*6.6+16
            if cx+cw>rect.right()-8:cx=x;cy+=24
            if cy+20>rect.bottom()-34 and f.mount.slots:break
            r=QRectF(cx,cy,cw,20);p.setPen(QPen(QColor(COLORS['border']),1));p.setBrush(QColor(COLORS['field']));p.drawRoundedRect(r,4,4)
            text(p,r,chip,11.5,COLORS['text']);cx+=cw+6
        # Module sockets.
        sx=x;sy=rect.bottom()-30
        for i,(slot,m) in enumerate(zip(f.mount.slots,f.modules)):
            r=QRectF(sx,sy,max(150,min(300,tw/max(1,len(f.mount.slots))-8)),24)
            if m is None:
                pen=QPen(QColor(COLORS['border']),1,Qt.PenStyle.DashLine);p.setPen(pen);p.setBrush(Qt.BrushStyle.NoBrush);p.drawRoundedRect(r,12,12)
                text(p,r,'Empty slot',11.5,COLORS['muted'])
            else:
                c=QColor(col);glow=0.5+0.5*math.sin(t*5+i) if (m.active and busy) else 0.6
                c.setAlpha(int(60+120*glow));p.setBrush(c);p.setPen(QPen(col,1.4 if m.active else 1));p.drawRoundedRect(r,12,12)
                if m.kind=='SalvageModifier':detail=' · '.join(f'{lab} ×{m.stats[key]:g}' for key,lab in (('speed','speed'),('radius','radius'),('efficiency','eff.')) if key in m.stats) or 'scraper'
                else:
                    detail='active' if m.active else 'passive'
                    if m.active and 'charges' in m.stats:detail+=f" · {m.stats['charges']:.0f}×{m.stats.get('duration',0):.0f}s"
                text(p,r.adjusted(10,0,-10,0),m.name.replace(' Module',''),11.5,COLORS['text'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=True)
                text(p,r.adjusted(10,0,-10,0),detail,10.5,COLORS['text'],Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
            sx=r.right()+8

    def head(self,p,r,f,col,busy,t):
        """The animated tool head: emitter at the bottom, effect reaching up."""
        p.save();p.setClipRect(r)
        p.setPen(Qt.PenStyle.NoPen);bg=QColor(COLORS['field']);p.setBrush(bg);p.drawRoundedRect(r,6,6)
        cx=r.center().x();base=r.bottom()-10;tip=r.y()+12;tool=f.tool;stats=tool.stats if tool else {}
        live=1.0 if busy else 0.45
        if f.mount.kind=='WeaponMining':
            power=stats.get('power_max',1000);width=max(2,min(10,math.log10(max(10,power))*2))
            combo=f.combined(self.gadget);jitter=abs(combo['modifiers'].get('laser_instability',0))/100
            path=QPainterPath();path.moveTo(cx,base)
            for k in range(1,13):
                y=base-(base-tip)*k/12;path.lineTo(cx+math.sin(t*25+k*1.7)*jitter*8*live,y)
            c=QColor(col);c.setAlpha(int(255*live));p.setPen(QPen(c,width*(0.8+0.2*math.sin(t*18))));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)
            win=abs(combo['modifiers'].get('optimal_charge_window_size',0))/100   # Green band grows with the charge window.
            g=QColor(SEV_COLOR['ok']);g.setAlpha(90);p.setPen(Qt.PenStyle.NoPen);p.setBrush(g)
            p.drawRoundedRect(QRectF(r.x()+6,tip+4,6,(base-tip)*min(0.9,0.2+win)),3,3)
            rock=QColor('#6b5a4a');p.setBrush(rock);p.setPen(QPen(c,1.2));p.drawEllipse(QPointF(cx,tip),r.width()*0.18,r.width()*0.12)
            if self.gadget is not None:   # The placed gadget: a small blinking beacon on the rock's rim.
                g=QColor(COLORS['accent']);g.setAlpha(int(140+115*(0.5+0.5*math.sin(t*4))));gx=cx+r.width()*0.13;gy=tip-r.width()*0.07
                p.setPen(QPen(QColor(COLORS['text']),1));p.setBrush(g);p.drawRect(QRectF(gx-4,gy-4,8,8))
        elif f.mount.kind=='SalvageHead':
            radius=max([m.stats.get('radius',1.0) for m in f.modules if m]+[1.0]);spread=r.width()*0.12*min(3,radius)
            sweep=math.sin(t*2.2)*r.width()*0.2*live;c=QColor(col);c.setAlpha(int(220*live));p.setPen(QPen(c,3))
            for dx in (-spread,spread):p.drawLine(QPointF(cx+dx*0.3,base),QPointF(cx+dx+sweep,tip+6))
            panel=QColor('#555566');p.setPen(Qt.PenStyle.NoPen);p.setBrush(panel);p.drawRect(QRectF(r.x()+8,tip-2,r.width()-16,6))
        else:
            rng=stats.get('range',50);c=QColor(col);p.setBrush(Qt.BrushStyle.NoBrush)
            for k in range(3):
                d=(t*0.8+k/3)%1;c.setAlpha(int(200*(1-d)*live+20));p.setPen(QPen(c,2));rad=(base-tip)*d*min(1,rng/75)
                p.drawArc(QRectF(cx-rad,base-rad,rad*2,rad*2),30*16,120*16)
        emitter=QPolygonF([QPointF(cx-r.width()*0.16,r.bottom()-2),QPointF(cx+r.width()*0.16,r.bottom()-2),QPointF(cx+r.width()*0.08,base-4),QPointF(cx-r.width()*0.08,base-4)])
        p.setBrush(QColor('#8a8aa0'));p.setPen(QPen(col,1.2));p.drawPolygon(emitter);p.restore()

    def open_editor(self):
        if not self.ship or self.fits is None:return None
        dialog=FitDialog(self.catalog,self.ship,self.fits,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.refresh(self.view.values if self.view else {},force=True);self.update()
        return dialog


class FitDialog(QDialog):
    """Choose the laser/head and modules you fitted on each mount. Leave a mount on Stock to use the default loadout."""
    def __init__(self,catalog,ship,fits,parent=None):
        super().__init__(parent);self.catalog=catalog;self.ship=ship;self.fits=fits;self.ship_class=ship.get('class_name')
        self.setWindowTitle('My tool fit · '+str(ship.get('name')));layout=QVBoxLayout(self)
        layout.addWidget(QLabel('Pick what you have actually fitted. "Stock" uses the knowledge-base default loadout.'))
        scroll=QScrollArea();scroll.setWidgetResizable(True);inner=QWidget();form=QFormLayout(inner);scroll.setWidget(inner);layout.addWidget(scroll)
        saved=fits.get(self.ship_class);self.rows=[]
        for mount in mounts(ship):
            mine=saved.get(mount.path,{})
            tool=QComboBox();tool.addItem('Stock'+(f" ({mount.stock.get('name')})" if mount.stock else ''),None)
            for name in catalog.choices(mount.kind,mount.size):tool.addItem(name,name)
            if mine.get('item'):tool.setCurrentIndex(max(0,tool.findData(mine['item'])))
            form.addRow(mount.label+(f' S{mount.size}' if mount.size is not None else ''),tool)
            mods=[]
            for i,slot in enumerate(mount.slots):
                box=QComboBox();box.addItem('Stock'+(f" ({slot.stock.get('name')})" if slot.stock else ' (empty)'),None);box.addItem(EMPTY,EMPTY)
                for name in catalog.choices(slot.kind):box.addItem(name,name)
                picks=mine.get('modules')
                if isinstance(picks,list) and i<len(picks):box.setCurrentIndex(max(0,box.findData(picks[i] or EMPTY)))
                form.addRow(f'    Module {i+1}',box);mods.append(box)
            self.rows.append((mount,tool,mods))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.resize(520,480)

    def fit(self):
        out={}
        for mount,tool,mods in self.rows:
            entry={}
            if tool.currentData():entry['item']=tool.currentData()
            values=[b.currentData() for b in mods]
            if any(v is not None for v in values):
                entry['modules']=[None if v in (None,EMPTY) else v for v in values]
                for i,v in enumerate(values):   # Untouched slots keep the stock module.
                    if v is None and mount.slots[i].stock:entry['modules'][i]=mount.slots[i].stock.get('name')
            if entry:out[mount.path]=entry
        return out

    def save(self):
        try:self.fits.set(self.ship_class,self.fit())
        except (OSError,ValueError) as exc:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self,'Could not save',str(exc));return
        self.accept()
