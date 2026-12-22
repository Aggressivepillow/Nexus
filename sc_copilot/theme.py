"""Shared low-glare dark theme; colors and focus states remain distinguishable."""
COLORS={
    'background':'#202026','surface':'#292931','field':'#303039',
    'text':'#e1dfe6','muted':'#b6b1c1','accent':'#c6b1e4',
    'border':'#575361','button':'#35323f','hover':'#443b50',
    'selected':'#53435f','disabled':'#96919f','focus':'#ad94cf',
    'scroll':'#716779',
    # Glance alert states (second monitor). Each also has a word label, so colour is never the only signal.
    'ok':'#9fd5ad','caution':'#ffce85','critical':'#ff8f8f','stale':'#b6b1c1','off':'#96919f',
    'caution_bg':'#3d3426','critical_bg':'#4a2a31'
}

def stylesheet(size=15):
    if type(size) is not int or not 13<=size<=22:raise ValueError('Unsupported interface text size.')
    c=COLORS
    return f"""
QWidget {{ background: {c['background']}; color: {c['text']}; font-size: {size}px; }}
QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
QLabel#sectionHeading {{ color: #dfcef7; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #352e45,stop:1 {c['background']}); border-left: 3px solid {c['focus']}; border-top-left-radius: 3px; border-bottom-left-radius: 3px; padding: 8px 12px; margin-top: 10px; font-weight: bold; }}
QLabel#brand {{ color: {c['accent']}; font-weight: bold; }}
QLabel#quiet {{ color: {c['muted']}; }}
QLabel#notice {{ color: {c['caution']}; font-weight: bold; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QTableWidget, QListView {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 6px;
    selection-background-color: {c['selected']}; selection-color: {c['text']};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border: 1px solid {c['scroll']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QTableWidget:focus, QPushButton:focus {{
    border: 1px solid {c['focus']};
}}
QComboBox {{ padding: 6px 2px 6px 6px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 20px; border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url(:/nexus/down.png); width: 16px; height: 16px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['focus']}; border-radius: 0px; padding: 4px; outline: none; }}
QComboBox QAbstractItemView::item {{ min-height: {size+13}px; padding: 0 6px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; background: transparent; width: 20px; }}
QSpinBox::up-arrow {{ image: url(:/nexus/up.png); width: 13px; height: 13px; }}
QSpinBox::down-arrow {{ image: url(:/nexus/down.png); width: 13px; height: 13px; }}
QCheckBox {{ spacing: 9px; padding: 3px 0; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {c['scroll']}; border-radius: 5px; background: {c['field']}; }}
QCheckBox::indicator:hover {{ border: 1px solid {c['accent']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border: 1px solid {c['accent']}; image: url(:/nexus/check.png); }}
QCheckBox::indicator:disabled {{ border: 1px solid {c['border']}; background: {c['surface']}; }}
QCheckBox:focus {{ color: #ffffff; }}
QPushButton {{ background: {c['button']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 7px 9px; }}
QPushButton:pressed {{ background: {c['selected']}; }}
QPushButton:checked {{ background: {c['selected']}; border: 1px solid {c['focus']}; }}
QPushButton:disabled {{ color: {c['disabled']}; background: {c['surface']}; border: 1px solid #3a3842; }}
QPushButton[primary="true"] {{ background: {c['accent']}; color: #201a2b; border: 1px solid {c['accent']}; font-weight: bold; }}
QPushButton[primary="true"]:pressed {{ background: {c['focus']}; }}
QPushButton[primary="true"]:focus {{ border: 1px solid #ffffff; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {c['border']}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ padding: 9px 10px; background: transparent; color: {c['muted']}; border: none; border-top-left-radius: 6px; border-top-right-radius: 6px; }}
QTabBar::tab:hover {{ background: {c['surface']}; color: {c['text']}; }}
QTabBar::tab:selected {{ color: #ffffff; }}
QTabBar QToolButton {{ background: {c['button']}; border: 1px solid {c['border']}; border-radius: 4px; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 5px; }}
QTableWidget {{ gridline-color: {c['border']}; }}
QGroupBox {{ border: 1px solid {c['border']}; border-radius: 8px; margin-top: 14px; padding: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; color: {c['text']}; }}
QProgressBar {{ background: {c['field']}; border: 1px solid {c['border']}; border-radius: 6px; text-align: center; color: {c['text']}; min-height: 20px; }}
QProgressBar::chunk {{ background: {c['selected']}; border-radius: 5px; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle {{ background: {c['border']}; border-radius: 4px; min-height: 32px; min-width: 32px; margin: 2px; }}
QScrollBar::handle:hover {{ background: {c['focus']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle:vertical {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 transparent,stop:0.38 transparent,stop:0.4 {c['border']},stop:0.6 {c['border']},stop:0.62 transparent,stop:1 transparent); }}
QSplitter::handle:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 transparent,stop:0.38 transparent,stop:0.4 {c['border']},stop:0.6 {c['border']},stop:0.62 transparent,stop:1 transparent); }}
QSplitter::handle:vertical:hover, QSplitter::handle:horizontal:hover {{ background: {c['focus']}; }}
QToolTip {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['focus']}; padding: 4px; }}
QMenu {{ background: {c['surface']}; border: 1px solid {c['border']}; padding: 4px; }}
QMenu::item {{ background: transparent; padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c['selected']}; }}
"""


def glance_stylesheet(level):
    """Tile/banner colours for one alert level of `glance.LEVELS`."""
    c=COLORS
    if level=='info':return f"background: {c['surface']}; color: {c['text']}; border: 1px solid {c['accent']}; border-radius: 8px;"
    if level not in ('off','stale','ok','caution','critical'):raise ValueError('Unknown alert level.')
    bg={'caution':c['caution_bg'],'critical':c['critical_bg']}.get(level,c['surface'])
    return f"background: {bg}; color: {c[level]}; border: 1px solid {c[level]}; border-radius: 8px;"
