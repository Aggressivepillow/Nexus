"""Section labels and a pinned navigator for the Operations page."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QLabel,QLineEdit,QScrollArea,QHBoxLayout,QVBoxLayout,QAbstractButton
from .wheel_guard import PageComboBox


def heading(title):
    label=QLabel(title)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName('sectionHeading')
    label.setWordWrap(True)
    return label


class Operations(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.bar=QWidget(self)
        row=QHBoxLayout(self.bar)
        row.setContentsMargins(10,6,10,6)
        self.category=PageComboBox()
        self.category.setSizeAdjustPolicy(PageComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.category.setMinimumContentsLength(24)
        self.category.setAccessibleName('Operations section')
        self.category.addItem('All sections')
        self.search=QLineEdit()
        self.search.setAccessibleName('Search operations')
        self.search.setPlaceholderText('Search operations, e.g. seat, fuel, sticks')
        self.search.setClearButtonEnabled(True)
        row.addWidget(self.category)
        row.addWidget(self.search,1)
        page=QWidget()
        self.content=QVBoxLayout(page)
        self.content.setSpacing(10)
        self.setWidget(page)
        self.groups=[]

    def section(self,title,panel):
        self.category.addItem(title)
        self.content.addWidget(heading(title))
        self.content.addWidget(panel)
        self.groups.append((title,panel))

    def addWidget(self,widget):
        self.groups[-1][1].addWidget(widget)

    def finish(self):
        self.empty=QLabel('No matching section. Try a shorter search.')
        self.content.addWidget(self.empty)
        self.content.addStretch()
        self.search.textChanged.connect(self.filter_sections)
        self.category.currentIndexChanged.connect(self.filter_sections)
        self.filter_sections()

    def filter_sections(self,*_):
        if self.sender() is self.search and self.search.text().strip():
            self.category.setCurrentIndex(0)
        elif self.sender() is self.category and self.category.currentIndex():
            self.search.clear()
        words=self.search.text().casefold().split()
        selected=self.category.currentIndex()
        found=False
        for i,(title,panel) in enumerate(self.groups):
            labels=[w.text() for w in panel.widgets if isinstance(w,QAbstractButton)]
            text=' '.join([title,*labels]).casefold()
            visible=selected in (0,i+1) and all(word in text for word in words)
            self.content.itemAt(2*i).widget().setVisible(visible)
            panel.setVisible(visible)
            found|=visible
        self.empty.setVisible(not found)
        self.verticalScrollBar().setValue(0)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        height=self.bar.sizeHint().height()
        if self.viewportMargins().top()!=height:self.setViewportMargins(0,height,0,0)
        self.bar.setGeometry(1,1,self.width()-2,height)
