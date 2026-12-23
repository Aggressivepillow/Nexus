"""The text areas: a bounded read-only log, and the chat, which draws each message as a card."""
import re
from PySide6.QtCore import QRectF,Qt,QUrl
from PySide6.QtGui import QColor,QDesktopServices,QPainter,QPen,QTextCharFormat,QTextCursor
from PySide6.QtWidgets import QApplication,QHBoxLayout,QPlainTextEdit,QPushButton,QWidget
from .theme import COLORS
PAGE=re.compile(r'\[w(\d)\] .* — (https?://\S+)')      # a web page under an answer (web_ask.Found.note)

class BoundedOutput(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        from .resource_limits import MAX_DISPLAY_BLOCKS
        self.setMaximumBlockCount(MAX_DISPLAY_BLOCKS)
    cover=staticmethod(lambda text:text)      # everyday_qt puts a filter here while private details are hidden
    def appendPlainText(self,text):
        from .resource_limits import display_excerpt,MAX_DISPLAY_CHARS
        super().appendPlainText(display_excerpt(self.cover(text)))
        excess=self.document().characterCount()-1-MAX_DISPLAY_CHARS
        if excess>0:
            cursor=QTextCursor(self.document())
            cursor.setPosition(0)
            cursor.setPosition(excess,QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
    def appendReply(self,text):
        import re
        from .resource_limits import display_excerpt,MAX_DISPLAY_CHARS
        from PySide6.QtGui import QTextCharFormat,QFont
        cursor=QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for line in display_excerpt(self.cover(text)).split('\n'):
            cursor.insertBlock()
            heading=re.match(r'^#{1,6}\s+(.+)$',line)
            if heading:line=heading[1]
            line=re.sub(r'^\s*[-*]\s+', '• ',line)
            for i,part in enumerate(re.split(r'\*\*([^*\n]+)\*\*',line)):
                fmt=QTextCharFormat()
                if heading or i%2:fmt.setFontWeight(QFont.Weight.Bold.value)
                cursor.insertText(part,fmt)
        excess=self.document().characterCount()-1-MAX_DISPLAY_CHARS
        if excess>0:
            trim=QTextCursor(self.document())
            trim.setPosition(0)
            trim.setPosition(excess,QTextCursor.MoveMode.KeepAnchor)
            trim.removeSelectedText()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
    def setPlainText(self,text):
        from .resource_limits import display_excerpt
        super().setPlainText(display_excerpt(self.cover(text)))
    # Live draft of a reply that is still being written: shown as it streams, then replaced by the checked reply.
    live_end=None;live_size=0;draft=True      # draft False: only the finished, covered reply is shown
    def beginLive(self):
        self.endLive()
        cursor=QTextCursor(self.document());cursor.movePosition(QTextCursor.MoveOperation.End);cursor.insertBlock()
        # Lines others append while the draft streams go after it: they must not push the draft's end marker along.
        cursor.setKeepPositionOnInsert(True)
        self.live_end=cursor;self.live_size=0
    def appendLive(self,delta):
        from .resource_limits import MAX_DISPLAY_CHARS
        cursor=self.live_end
        if cursor is None or not self.draft or not isinstance(delta,str) or not delta:return
        room=min(MAX_DISPLAY_CHARS//2,8000)-self.live_size
        if room<=0:return
        bar=self.verticalScrollBar();follow=bar.value()>=bar.maximum()-4
        before=cursor.position();writer=QTextCursor(self.document());writer.setPosition(before);writer.insertText(delta[:room])
        cursor.setPosition(writer.position());self.live_size+=writer.position()-before
        if follow:bar.setValue(bar.maximum())
    def endLive(self):
        """Remove the live draft (and its line break); text appended after it by others stays."""
        cursor,self.live_end=self.live_end,None
        if cursor is None:return
        end=cursor.position();start=max(0,end-self.live_size-1)
        cut=QTextCursor(self.document());cut.setPosition(start);cut.setPosition(end,QTextCursor.MoveMode.KeepAnchor);cut.removeSelectedText()
        self.live_size=0


NOTE,YOU,NEXUS,CONTROL=1,2,3,4   # Kept as a block's user state. A block without one belongs to the message above it.
ASKED=('You: ','Voice command: ','Background question: ')
CARDS={YOU:('you','you_edge'),NEXUS:('surface','edge'),CONTROL:('control_bg','control_edge')}      # names in theme.COLORS
BARS={NEXUS:'accent',CONTROL:'control'}


def kinds(text):
    """(line number, kind) where a message starts in the text."""
    lines=text.split('\n');first=next((i for i,line in enumerate(lines) if line.strip()),None)
    if first is None:return []
    who=YOU if lines[first].startswith(ASKED) else CONTROL if lines[first].startswith('Control: ') else NOTE;found=[(first,who)]
    if lines[first].startswith('Voice command: ') and first+1<len(lines):found.append((first+1,CONTROL if lines[first+1].startswith('Control: ') else NEXUS))
    return found


class ChatLog(BoundedOutput):
    """The conversation. The text stays plain, so copying and searching work as before; the cards are painted behind it."""
    FACE=24
    face=staticmethod(lambda line,size,ratio:None)      # Window puts the crew's faces here: a picture for a message's first line, or None
    def __init__(self):
        super().__init__();self.setObjectName('chat');self.viewport().setMouseTracking(True);self.document().setDocumentMargin(20)
        self.tools=QWidget(self);self.tools.setObjectName('chatTools');row=QHBoxLayout(self.tools);row.setContentsMargins(4,4,4,4);row.setSpacing(4)
        self.copy_button=QPushButton('Copy');self.copy_button.setToolTip('Copy the whole chat');self.copy_button.clicked.connect(self.copy_all)
        self.clear_button=QPushButton('Clear');self.clear_button.setToolTip('Empty the chat on screen. What Nexus remembers stays.');self.clear_button.clicked.connect(self.wipe)
        for button in (self.copy_button,self.clear_button):button.setFocusPolicy(Qt.FocusPolicy.NoFocus);row.addWidget(button)
        self.tools.hide()
    def copy_all(self):QApplication.clipboard().setText(self.toPlainText())
    def wipe(self):
        live=self.live_end is not None;self.clear();self.live_end=None;self.live_size=0
        if live:self.beginLive()      # an answer that is still being written goes on
        self.tools.hide()
    def enterEvent(self,event):
        if self.toPlainText().strip():self.tools.adjustSize();self.tools.show();self.tools.raise_();self.dock()
        super().enterEvent(event)
    def leaveEvent(self,event):self.tools.hide();super().leaveEvent(event)
    def dock(self):self.tools.move(self.viewport().geometry().right()-self.tools.width()-10,self.viewport().geometry().top()+8)
    def resizeEvent(self,event):super().resizeEvent(event);self.dock()
    def contextMenuEvent(self,event):
        menu=self.createStandardContextMenu();menu.addSeparator()      # the same two for the keyboard's menu key
        for text,run in (('Copy whole chat',self.copy_all),('Clear chat',self.wipe)):menu.addAction(text).triggered.connect(lambda _=False,run=run:run())
        menu.exec(event.globalPos());menu.deleteLater()
    def mark(self,text,reply=False):
        """Remember who said the lines that were just added at the end."""
        lines=text.count('\n')+1;start=self.document().blockCount()-lines
        for line,kind in kinds(text):
            block=self.document().findBlockByNumber(start+line)
            if block.isValid():block.setUserState(NEXUS if reply and kind!=CONTROL else kind)
        self.links(start);self.viewport().update()
    def links(self,start):
        """Web pages an answer cites open with a click, on their line and on their [w1] in the text. Only a click opens anything."""
        from .web_ask import address
        blocks=[];block=self.document().findBlockByNumber(max(0,start))
        while block.isValid():blocks.append(block);block=block.next()
        pages={m[1]:m[2] for b in blocks if (m:=PAGE.fullmatch(b.text())) and address(m[2])}
        if not pages:return
        for block in blocks:
            for m in re.finditer(r'\[w(\d)\]|https?://\S+',block.text()):
                url=pages.get(m[1]) if m[1] else m[0] if m[0] in pages.values() else None
                if not url:continue
                fmt=QTextCharFormat();fmt.setAnchor(True);fmt.setAnchorHref(url);fmt.setFontUnderline(True);fmt.setForeground(QColor(COLORS['accent']))
                cursor=QTextCursor(self.document());cursor.setPosition(block.position()+m.start());cursor.setPosition(block.position()+m.end(),QTextCursor.MoveMode.KeepAnchor);cursor.mergeCharFormat(fmt)
    def mouseMoveEvent(self,event):
        super().mouseMoveEvent(event);self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if self.anchorAt(event.position().toPoint()) else Qt.CursorShape.IBeamCursor)
    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event);url=self.anchorAt(event.position().toPoint())
        if url and event.button()==Qt.MouseButton.LeftButton and not self.textCursor().hasSelection():QDesktopServices.openUrl(QUrl(url))
    def gap(self):
        """An empty line between a message and the next one."""
        last=self.document().lastBlock()
        if last.text().strip():cursor=QTextCursor(self.document());cursor.movePosition(QTextCursor.MoveOperation.End);cursor.insertBlock()
    def kind_of(self,block):
        while block.isValid():
            if block.userState()>0:return block.userState()
            block=block.previous()
        return NOTE
    def appendPlainText(self,text):
        from .resource_limits import display_excerpt
        text=display_excerpt(self.cover(text));new=kinds(text)
        if new and new[0][0]==0 and self.document().characterCount()>1 and (new[0][1]!=NOTE or self.kind_of(self.document().lastBlock())!=NOTE):text='\n'+text
        super().appendPlainText(text);self.mark(text)
    def appendReply(self,text):
        from .resource_limits import display_excerpt
        self.gap();super().appendReply(text);self.mark(display_excerpt(self.cover(text)),True)
    def beginLive(self):
        self.endLive();self.gap();super().beginLive();self.live_end.block().setUserState(NEXUS)
    def paintEvent(self,event):
        p=QPainter(self.viewport());p.setRenderHint(QPainter.RenderHint.Antialiasing);block=self.firstVisibleBlock();kind=self.kind_of(block);y=self.contentOffset().y();top=None;bottom=0.0;head=block.text() if block.userState()>0 else '';floor=self.viewport().height()
        first=block.userState()>0   # False when the message began above the visible part.
        y+=self.blockBoundingGeometry(block).top()
        while block.isValid():
            state=block.userState()
            if state>0:
                self.card(p,kind,top,bottom,head);kind=state;top=None;head=block.text()
            height=self.blockBoundingRect(block).height()
            if block.blockNumber()==self.blockCount()-1:height-=self.document().documentMargin()   # Qt adds the page margin to the last line.
            if block.isVisible() and block.text().strip():top=(y if first else y-40) if top is None else top;bottom=y+height
            first=True;y+=height;block=block.next()
            if y>floor+40:bottom=max(bottom,y) if block.isValid() and block.userState()<=0 else bottom;break
        self.card(p,kind,top,bottom,head);p.end();super().paintEvent(event)
    def card(self,p,kind,top,bottom,head=''):
        if top is None or kind not in CARDS:return
        fill,edge=CARDS[kind];box=QRectF(6.5,top-5,self.viewport().width()-13,bottom-top+10);p.setBrush(QColor(COLORS[fill]));p.setPen(QPen(QColor(COLORS[edge]),1));p.drawRoundedRect(box,9,9)
        if kind in BARS:p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(COLORS[BARS[kind]]));p.drawRoundedRect(QRectF(box.left(),box.top()+7,3,max(4,box.height()-14)),1.5,1.5)
        face=self.face(head,self.FACE,self.devicePixelRatioF()) if kind in BARS and head else None
        if face is not None:p.drawPixmap(int(box.right())-self.FACE-10,int(box.top())-self.FACE//2,face)      # on the card's edge, so it stays clear of the words
