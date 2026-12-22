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
QLabel#sectionHeading {{ color: #dfcef7; background: #322c40; border-left: 4px solid {c['focus']}; padding: 8px 12px; margin-top: 8px; font-weight: bold; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QTableWidget, QListView {{
    background: {c['field']}; border: 1px solid {c['border']}; padding: 6px;
    selection-background-color: {c['selected']}; selection-color: {c['text']};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QTableWidget:focus, QPushButton:focus {{
    border: 1px solid {c['focus']};
}}
QPushButton {{ background: {c['button']}; border: 1px solid {c['border']}; padding: 7px; }}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:pressed {{ background: {c['selected']}; }}
QPushButton:checked {{ background: {c['selected']}; border: 1px solid {c['focus']}; }}
QPushButton:disabled {{ color: {c['disabled']}; background: {c['surface']}; }}
QTabWidget::pane {{ border: 1px solid {c['border']}; }}
QTabBar::tab {{ padding: 10px; background: {c['surface']}; }}
QTabBar::tab:hover {{ background: {c['hover']}; }}
QTabBar::tab:selected {{ background: {c['selected']}; color: {c['text']}; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 5px; }}
QTableWidget {{ gridline-color: {c['border']}; }}
QGroupBox {{ border: 1px solid {c['border']}; margin-top: 14px; padding: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; color: {c['text']}; }}
QProgressBar {{ background: {c['field']}; border: 1px solid {c['border']}; border-radius: 3px; text-align: center; color: {c['text']}; min-height: 20px; }}
QProgressBar::chunk {{ background: {c['selected']}; border-radius: 2px; }}
QScrollArea {{ border: 1px solid {c['border']}; }}
QScrollBar:vertical {{ background: {c['surface']}; width: 13px; }}
QScrollBar:horizontal {{ background: {c['surface']}; height: 13px; }}
QScrollBar::handle {{ background: {c['scroll']}; border-radius: 4px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {c['focus']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QSplitter::handle {{ background: {c['border']}; }}
QSplitter::handle:hover {{ background: {c['focus']}; }}
QToolTip {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; }}
QMenu::item:selected {{ background: {c['selected']}; }}
"""


def glance_stylesheet(level):
    """Tile/banner colours for one alert level of `glance.LEVELS`."""
    c=COLORS
    if level=='info':return f"background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-left: 6px solid {c['accent']};"
    if level not in ('off','stale','ok','caution','critical'):raise ValueError('Unknown alert level.')
    bg={'caution':c['caution_bg'],'critical':c['critical_bg']}.get(level,c['surface'])
    return f"background: {bg}; color: {c[level]}; border: 1px solid {c['border']}; border-left: 6px solid {c[level]};"
