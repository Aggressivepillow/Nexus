import unittest
from sc_copilot.theme import COLORS,glance_stylesheet,stylesheet

def luminance(value):
    channels=[int(value[i:i+2],16)/255 for i in (1,3,5)]
    linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in channels]
    return sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))

def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

class ThemeTests(unittest.TestCase):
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
