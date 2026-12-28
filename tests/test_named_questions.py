"""Regression cases for ship, shop and location questions."""
import json
from test_answer_check import Base,ship
from sc_copilot import item_value,local_time,misheard,place_ask,ship_about,voice_sweep_names


class NamedQuestions(Base):
    def add(self,kind,row):
        with self.kb.connect() as db:
            db.execute("INSERT INTO records VALUES (?,?,?,?,?)",(kind,row['name'],json.dumps(row),'test','1'))

    def test_tractor_rename_preserves_variants(self):
        for name,code in (('MPUV','ARGO_MPUV_1T'),('MPUV Personnel','ARGO_MPUV_Transport'),('MPUV Cargo','ARGO_MPUV')):
            self.add('ships',ship(name,'Transport',0,1,40,class_name=code))
        known=misheard.names(self.kb)
        for template in voice_sweep_names.SHIP:
            for before,after in (('MPUV Tractor','MPUV'),('MPUV Cargo','MPUV Cargo'),('MPUV Personnel','MPUV Personnel')):
                with self.subTest(template=template,name=before):
                    self.assertEqual(misheard.repaired(template.format(before),known),misheard.reworded(template.format(after)))
        self.add('ships',ship('MPUV Tractor','Transport',0,1,40,class_name='ARGO_MPUV_1T'))
        q='how fast is the MPUV Tractor'
        self.assertEqual(misheard.repaired(q,misheard.names(self.kb)),q)

    def test_superseded_tractor_at_startup(self):
        from sc_copilot.superseded import refresh
        for name,version in [('MPUV Tractor','4.10.3'),('MPUV','5.0.0')]:
            self.add('ships',ship(name,'Transport',0,1,40,class_name='ARGO_MPUV_1T',uuid='tractor',version=version))
        with self.kb.connect() as db:refresh(db,['ships'])
        self.assertEqual(misheard.repaired('who makes the MPUV Tractor',misheard.names(self.kb)),'who makes the MPUV')

    def test_ship_family_cost(self):
        self.add('ships',ship('Aurora Mk II','Starter',1,1,40))
        answer=item_value.reply(self.kb,'what is the cost of the Aurora')
        self.assertIn('Aurora Mk I MR',answer)
        self.assertIn('Aurora Mk II',answer)

    def test_name_slots(self):
        self.add('locations',{'name':'Humboldt Mines','type':{'name':'Outpost'}})
        known=misheard.names(self.kb)
        for raw,want in (('what is the cargo space on the aero','what is the cargo space on the Arrow'),
                         ('what is the year 8 of the Arrow','what is the yaw rate of the Arrow'),
                         ('what is the role rate of the Arrow','what is the roll rate of the Arrow'),
                         ('where is the nearest hospital to humbled minds','where is the nearest hospital to Humboldt Mines'),
                         ('where can I repair near humbled minds','where can I repair near Humboldt Mines')):
            self.assertEqual(misheard.repaired(raw,known),want)
        for q in ('/ship aero','deploy aero','what is the role of the Arrow','where can I repair near my ship'):
            self.assertEqual(misheard.repaired(q,known),q)

    def test_unspecified_rate_needs_an_axis(self):
        self.assertIn('Pitch, yaw or roll',ship_about.reply(self.kb,'what is the rate of the Arrow'))

    def test_location_limits(self):
        for place in ('Green','Ghost Arena','Contested Zone'):
            ask=local_time.parse('what time is it at '+place)
            self.assertIn(place,local_time.reply(self.kb,ask))
        self.assertIn('Lorville',place_ask.reply(self.kb,'where is Tammany and Sons'))
        self.add('locations',{'name':'microTech','type':{'name':'Planet'},'designation':'Stanton IV','version':'9.0.0'})
        for template in voice_sweep_names.MOON:
            self.assertIn('microTech',place_ask.reply(self.kb,template.format('Green')))
