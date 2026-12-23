"""Nexus's colours: a dark and a light set, and accent themes made from them. Alerts keep their colours in every theme.

`COLORS` (the window) and `SCREEN` (the live displays, which stay dark like a cockpit screen) are changed in place by
`apply`, so read them when you draw or style something and never copy a value at import.
"""
import colorsys
from functools import lru_cache

DARK={
    'background':'#1b1b21','surface':'#25252c','field':'#2d2d36',
    'text':'#e1dfe6','muted':'#b6b1c1','accent':'#c6b1e4',
    'border':'#575361','button':'#35323f','hover':'#443b50',
    'selected':'#53435f','disabled':'#96919f','focus':'#ad94cf',
    'scroll':'#716779',
    # Glance alert states (second monitor). Each also has a word label, so colour is never the only signal.
    'ok':'#9fd5ad','caution':'#ffce85','critical':'#ff8f8f','stale':'#b6b1c1','off':'#96919f',
    'caution_bg':'#3d3426','critical_bg':'#4a2a31',
    # Titles, text on the accent, the side menus, cards, fields on cards and the chat.
    'title':'#ffffff','on_accent':'#201a2b','knob':'#ffffff','side':'#17171c','side_edge':'#302e39','edge':'#3a3743','heading':'#efe6fb',
    'section':'#dfcef7','section_bg':'#352e45','inset':'#1c1c22','chat':'#16161b','plate':'#2d2935','you':'#352d45','you_edge':'#5d4d78',
    'control':'#7fe3e0','control_bg':'#20302f','control_edge':'#3b5a57','thinking':'#b59bff',
}
LIGHT={
    'background':'#f1eff5','surface':'#ffffff','field':'#f7f5fa',
    'text':'#25222d','muted':'#5b5668','accent':'#6a4aa3',
    'border':'#b9b3c6','button':'#e8e3f1','hover':'#ddd3ee',
    'selected':'#d5c8ec','disabled':'#6f6a7c','focus':'#7c5cb6',
    'scroll':'#8d86a0',
    'ok':'#1d6b34','caution':'#7d4e00','critical':'#a81f2b','stale':'#5b5668','off':'#6b6678',
    'caution_bg':'#fdf0d3','critical_bg':'#fbe0e2',
    'title':'#17141e','on_accent':'#ffffff','knob':'#ffffff','side':'#e8e5ef','side_edge':'#d2cddc','edge':'#d9d4e3','heading':'#2b2144',
    'section':'#3f2c6b','section_bg':'#e2d9f3','inset':'#f6f4fa','chat':'#faf9fc','plate':'#e4dcf2','you':'#e6dcf7','you_edge':'#b9a3e0',
    'control':'#0f6b67','control_bg':'#dcf1ef','control_edge':'#9cccc7','thinking':'#5b3fc4',
}
# Theme: name on screen, hue in degrees (None keeps the lilac) and how colourful it is next to the lilac.
THEMES={'lilac':('Grey and lilac',None,1.0),'blue':('Ice blue',210,1.15),'teal':('Teal',178,1.0),'rose':('Rose',338,1.1),'gold':('Gold',42,1.1),'silver':('Silver',220,0.12)}
LOOKS={'dark':'Dark','light':'Light','windows':'Same as Windows'}
FIXED={'ok','caution','critical','caution_bg','critical_bg','control','control_bg','control_edge','title','knob'}


def luminance(value):
    linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in (int(value[i:i+2],16)/255 for i in (1,3,5))]
    return sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))


@lru_cache(maxsize=512)
def tinted(value,hue,strength):
    """The same colour in another hue, exactly as light to the eye, so text stays as readable as in the lilac set."""
    wanted=luminance(value);_,_,saturation=colorsys.rgb_to_hls(*(int(value[i:i+2],16)/255 for i in (1,3,5)));low,high=0.0,1.0
    for _ in range(18):
        light=(low+high)/2;found='#'+''.join(f'{round(c*255):02x}' for c in colorsys.hls_to_rgb(hue/360,light,min(1,saturation*strength)))
        if luminance(found)<wanted:low=light
        else:high=light
    return found


def palette(theme='lilac',light=False):
    """Every colour of one theme. An unknown theme is the lilac one."""
    base=LIGHT if light else DARK;_,hue,strength=THEMES.get(theme,THEMES['lilac'])
    return dict(base) if hue is None else {key:value if key in FIXED else tinted(value,hue,strength) for key,value in base.items()}


COLORS=dict(DARK);SCREEN=dict(DARK)


def apply(theme='lilac',light=False):
    COLORS.update(palette(theme,light));SCREEN.update(palette(theme))


def stylesheet(size=15):
    if type(size) is not int or not 13<=size<=22:raise ValueError('Unsupported interface text size.')
    c=COLORS;day='-light' if luminance(c['background'])>0.5 else ''      # arrows and the tick exist in both inks
    return f"""
QWidget {{ background: {c['background']}; color: {c['text']}; font-size: {size}px; }}
QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
QLabel#sectionHeading {{ color: {c['section']}; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {c['section_bg']},stop:1 {c['background']}); border-left: 3px solid {c['focus']}; border-top-left-radius: 3px; border-bottom-left-radius: 3px; padding: 8px 12px; margin-top: 10px; font-weight: bold; }}
QLabel#brand {{ color: {c['accent']}; font-weight: bold; }}
QLabel[ink="accent"] {{ color: {c['accent']}; }}
QLabel[ink="caution"] {{ color: {c['caution']}; }}
QLabel#quiet {{ color: {c['muted']}; }}
QLabel#notice {{ color: {c['caution']}; font-weight: bold; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QTableWidget, QListView {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 6px;
    selection-background-color: {c['selected']}; selection-color: {c['text']};
}}
QLineEdit {{ placeholder-text-color: {c['disabled']}; }}
QPlainTextEdit {{ placeholder-text-color: {c['disabled']}; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border: 1px solid {c['scroll']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QTableWidget:focus, QPushButton:focus {{
    border: 1px solid {c['focus']};
}}
QComboBox {{ padding: 6px 2px 6px 6px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 20px; border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url(:/nexus/down{day}.png); width: 16px; height: 16px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['focus']}; border-radius: 0px; padding: 4px; outline: none; }}
QComboBox QAbstractItemView::item {{ min-height: {size+13}px; padding: 0 6px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; background: transparent; width: 20px; }}
QSpinBox::up-arrow {{ image: url(:/nexus/up{day}.png); width: 13px; height: 13px; }}
QSpinBox::down-arrow {{ image: url(:/nexus/down{day}.png); width: 13px; height: 13px; }}
QCheckBox {{ spacing: 9px; padding: 3px 0; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {c['scroll']}; border-radius: 5px; background: {c['field']}; }}
QCheckBox::indicator:hover {{ border: 1px solid {c['accent']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border: 1px solid {c['accent']}; image: url(:/nexus/check{day}.png); }}
QCheckBox::indicator:disabled {{ border: 1px solid {c['border']}; background: {c['surface']}; }}
QCheckBox:focus {{ color: {c['title']}; }}
QPushButton {{ background: {c['button']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 7px 9px; }}
QPushButton:pressed {{ background: {c['selected']}; }}
QPushButton:checked {{ background: {c['selected']}; border: 1px solid {c['focus']}; }}
QPushButton:disabled {{ color: {c['disabled']}; background: {c['surface']}; border: 1px solid {c['edge']}; }}
QPushButton[primary="true"] {{ background: {c['accent']}; color: {c['on_accent']}; border: 1px solid {c['accent']}; font-weight: bold; }}
QPushButton[primary="true"]:pressed {{ background: {c['focus']}; }}
QPushButton[primary="true"]:focus {{ border: 1px solid {c['title']}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {c['border']}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ padding: 9px 10px; background: transparent; color: {c['muted']}; border: none; border-top-left-radius: 6px; border-top-right-radius: 6px; }}
QTabBar::tab:hover {{ background: {c['surface']}; color: {c['text']}; }}
QTabBar::tab:selected {{ color: {c['title']}; }}
QTabBar QToolButton {{ background: {c['button']}; border: 1px solid {c['border']}; border-radius: 4px; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 5px; }}
QTableWidget::item {{ padding: 3px 7px; }}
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
