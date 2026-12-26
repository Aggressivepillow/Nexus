import unittest
from sc_copilot import blueprints_owned, text_fill as tf

OURS=('\ufeffitem_NameCOOL_AEGS_S01_Bracer=Bracer\r\nitem_NameCOOL_AEGS_S04_Serac=Serac\r\nitem_NameQDRV_RSI_S03_Tyche=Mil/3/A Tyche\r\n'
      'item_Name_SHLD_X_S02_Wall,P=Wall \r\nitem_NameGMISL_S03_Arrester=Arrester III\r\nitem_NameBOMB_S03_Ball=Thunderball\r\nitem_DescBracer=Bracer\r\n').encode()
REMIX={'item_namecool_aegs_s04_serac':'C4A Serac','item_nameqdrv_rsi_s03_tyche':'C3B Tyche','item_namegmisl_s03_arrester':'G-CS Arrester III',
       'item_namebomb_s03_ball':'B3 Thunderball','item_namecool_aegs_s01_bracer':'Old Bracer Name'}
EXO={'item_namecool_aegs_s01_bracer':'Bracer Military C','item_name_shld_x_s02_wall':'Wall Stealth B'}


class FillTests(unittest.TestCase):
    def test_only_bare_names_get_a_label_in_one_form(self):
        out,count=tf.fill(OURS,[REMIX,EXO]);lines=out.decode('utf-8-sig').split('\r\n')
        self.assertEqual(count,5)
        self.assertEqual([l.split('=')[1] for l in lines[:7]],
                         ['Mil/1/C Bracer','Civ/4/A Serac','Mil/3/A Tyche','Sth/2/B Wall ','[CS] Arrester III','B3 Thunderball','Bracer'])
        self.assertTrue(out.startswith(b'\xef\xbb\xbf'))

    def test_another_name_or_their_own_words_are_never_taken(self):
        out,count=tf.fill(OURS,[{'item_namecool_aegs_s01_bracer':'M1C Glacier'},{'item_namecool_aegs_s04_serac':'Buy gold now'}])
        self.assertEqual((out,count),(OURS,0))

    def test_a_pack_that_cannot_be_had_is_said(self):
        class Down:
            def open(self,request,timeout):raise OSError('offline')
        out,note=tf.add(OURS,Down())
        self.assertEqual(out,OURS);self.assertIn('2 of 2 of those packs could not be downloaded',note)

    def test_blueprint_names_lose_a_tracking_tag_too(self):
        self.assertEqual(blueprints_owned.tidy('[EM] Dominator II Missile'),'Dominator II Missile')


if __name__=='__main__':unittest.main()
