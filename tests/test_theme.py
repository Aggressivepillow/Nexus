import unittest
import re
from sc_copilot import theme
from sc_copilot.theme import COLORS,glance_stylesheet,stylesheet

def luminance(value):
    channels=[int(value[i:i+2],16)/255 for i in (1,3,5)]
    linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in channels]
    return sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))

def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

class ThemeTests(unittest.TestCase):
    def tearDown(self):theme.apply()

    def test_every_theme_is_readable_in_both_looks(self):
        pairs=[('text',s) for s in ('background','surface','field','button','hover','selected','inset','chat','side','you','control_bg')]
        pairs+=[('muted',s) for s in ('background','surface','side','inset')]+[('accent',s) for s in ('background','surface','side')]
        pairs+=[('on_accent','accent'),('title','background'),('title','selected'),('heading','surface'),('section','section_bg'),('disabled','surface'),('caution','caution_bg'),('critical','critical_bg'),('caution','background')]
        pairs+=[(level,'surface') for level in ('ok','caution','critical','stale','off')]
        for name in theme.THEMES:
            for light in (False,True):
                c=theme.palette(name,light);self.assertEqual(set(c),set(theme.DARK))
                for ink,ground in pairs:
                    with self.subTest(theme=name,light=light,ink=ink,ground=ground):self.assertGreaterEqual(contrast(c[ink],c[ground]),4.5 if ink!='disabled' else 4.0)

    def test_the_first_theme_is_the_dark_grey_and_lilac(self):
        self.assertEqual(next(iter(theme.THEMES)),'lilac');self.assertEqual(theme.palette(),theme.DARK);self.assertEqual(theme.palette('nonsense'),theme.DARK);self.assertEqual(set(theme.LIGHT),set(theme.DARK))

    def test_alerts_keep_their_colours_and_the_displays_stay_dark(self):
        theme.apply('gold',True);self.assertEqual(COLORS['critical'],theme.LIGHT['critical']);self.assertLess(theme.luminance(theme.SCREEN['background']),0.05)
        self.assertIn('down-light.png',stylesheet());theme.apply();self.assertNotIn('-light.png',stylesheet());self.assertEqual(COLORS,theme.DARK)

    def test_the_stylesheets_name_no_colour_themselves(self):
        try:from sc_copilot.settings_qt import style
        except ImportError:self.skipTest('PySide6 unavailable')
        theme.apply('blue',True);used=set(re.findall('#[0-9a-f]{6}',stylesheet()+style()));self.assertLessEqual(used,set(COLORS.values()))

    def test_the_window_changes_at_once_and_remembers(self):
        import importlib.util,os,tempfile
        from pathlib import Path
        from unittest.mock import patch
        if not importlib.util.find_spec('PySide6'):self.skipTest('PySide6 unavailable')
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop,settings
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)):
            w=desktop.Window()
            try:
                w.look_box.setCurrentIndex(w.look_box.findData('light'));w.theme_box.setCurrentIndex(w.theme_box.findData('teal'));want=theme.palette('teal',True)
                self.assertEqual(COLORS,want);self.assertIn(want['background'],w.styleSheet());w.show();app.processEvents();w.grab()
                self.assertEqual(w.grab().toImage().pixelColor(w.width()-3,3).name(),want['background'])
                w.save_settings();saved=settings.load(w.settings_path);self.assertEqual((saved['theme'],saved['look']),('teal','light'))
            finally:w.close()
        self.assertEqual(settings.validate({'theme':'x','look':3})['theme'],'lilac')

    def test_readable_text_contrast(self):
        for surface in ('background','surface','field','button','hover','selected'):
            with self.subTest(surface=surface):
                self.assertGreaterEqual(contrast(COLORS['text'],COLORS[surface]),4.5)
        self.assertGreaterEqual(contrast(COLORS['accent'],COLORS['background']),4.5)
    def test_glance_alert_colours_are_readable(self):
        for level,bg in (('ok','surface'),('stale','surface'),('off','surface'),('caution','caution_bg'),('critical','critical_bg'),('caution','surface'),('critical','surface')):
            with self.subTest(level=level,bg=bg):self.assertGreaterEqual(contrast(COLORS[level],COLORS[bg]),4.5)
        self.assertIn(COLORS['critical'],glance_stylesheet('critical'))
        with self.assertRaises(ValueError):glance_stylesheet('red')
    def test_bounded_size_and_focus(self):
        self.assertIn('font-size: 19px;',stylesheet(19))
        self.assertIn('QPushButton:focus',stylesheet())
        self.assertIn('QSplitter::handle',stylesheet())
        for value in (12,23,True):
            with self.assertRaises(ValueError):stylesheet(value)
