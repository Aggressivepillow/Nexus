"""Web search through the ChatGPT plan: when it runs, what is sent, and how pages are shown. Against a stand-in; the real service is not contacted."""
import importlib.util,json,os,random,threading,time,unittest
from unittest.mock import patch
from test_chatgpt import AnswerTests as ChatGPTAnswers,Base,sse
from sc_copilot import web_ask
from sc_copilot.chatgpt import Plan
from sc_copilot.chatgpt_signin import API
from sc_copilot.copilot_voice import wake_command
from sc_copilot.core import Ollama,answer
from sc_copilot.immersion import in_universe
from sc_copilot.intelligence import preferences
from sc_copilot.reply_polish import for_ears
from sc_copilot.speech_stream import clean
from sc_copilot.web_ask import Clean,Found,address,parse,topic

NEWS='https://robertsspaceindustries.com/comm-link/in-game-news?utm_source=openai'
WIKI='https://starcitizen.tools/Pyro_(system)'
TEXT=f'The patch adds a new station ([robertsspaceindustries.com]({NEWS})). Pyro has six planets ([wiki]({WIKI}), [rsi]({NEWS})). See [this](https://evil.example/x).'


def cited(url,title):return {'type':'response.output_text.annotation.added','annotation':{'type':'url_citation','start_index':0,'end_index':1,'url':url,'title':title}}


def page_answer(text=TEXT,size=7):
    pieces=[text[i:i+size] for i in range(0,len(text),size)]
    return sse({'type':'response.output_item.done','item':{'type':'web_search_call','status':'completed','action':{'type':'search','query':'old','queries':['star citizen new patch','pyro planets']}}},
               *({'type':'response.output_text.delta','delta':p} for p in pieces),cited(NEWS,'Patch news'),cited(WIKI,'Pyro [system]'),cited('javascript:alert(1)','x'),{'type':'response.completed','response':{}})


class WordsTests(unittest.TestCase):
    def test_asking_for_a_search(self):
        for text,want in (('search the web for the best mining spots','the best mining spots'),('Nexus, can you search online for patch 5.1 news?','patch 5.1 news'),('look up the Idris price online','the Idris price'),
                          ('google polaris release date','polaris release date'),('do a web search on Pyro','Pyro'),('check the internet to see if the servers are down','if the servers are down'),
                          ('search for a salvage guide on the internet','a salvage guide'),('What does the web say about the new event?','the new event'),('find me a trading guide on the web','a trading guide'),
                          ('please search the web for that','that'),('can you search the web?',''),('web search',''),('look online for a hauling guide','a hauling guide')):
            with self.subTest(text=text):self.assertEqual(parse(text),want)
    def test_other_words_are_left_alone(self):
        for text in ('search my inventory for medpens',"don't search the web",'stop searching the web','bring the shields online','are the shields online','who is online','look up the Gladius','find a refinery',
                     'what is quantum travel','/trade Gladius | web','search the area','turn off web search','',None,'the net is down','what is on the web','x'*2000):
            with self.subTest(text=text):self.assertIsNone(parse(text))
    def test_that_means_the_last_question(self):
        self.assertEqual(topic('that','when is the next event'),'when is the next event');self.assertEqual(topic('it'),'');self.assertEqual(topic('Pyro','x'),'Pyro')
    def test_uncertain_speech_is_never_sent(self):
        self.assertEqual(wake_command('search the web for mining spots'),'web');self.assertIsNone(wake_command('search the web for mining spots',('low confidence',)))


class PagesTests(unittest.TestCase):
    def test_addresses(self):
        self.assertEqual(address(NEWS),'https://robertsspaceindustries.com/comm-link/in-game-news');self.assertEqual(address('https://a.example/?utm_source=openai&b=1'),'https://a.example/?b=1');self.assertEqual(address(WIKI),WIKI)
        for bad in ('javascript:alert(1)','file:///c:/x','https://user:pw@a.example/','https://localhost/','https://a.example/ x','https://a.example/"x','http://[bad','ftp://a.example/',None,'https://a.example/'+'x'*2000,'https://a.example:x/'):
            with self.subTest(bad=bad):self.assertEqual(address(bad),'')
    def test_links_never_reach_the_ear_however_they_are_cut(self):
        rng=random.Random(3)
        for _ in range(300):
            links=Clean();out='';i=0
            while i<len(TEXT):n=rng.randint(1,40);out+=links.feed(TEXT[i:i+n]);i+=n
            out+=links.finish();self.assertNotIn('http',out);self.assertNotIn('](',out)
            self.assertEqual(clean(out).split('. ')[0],'The patch adds a new station')
    def test_other_brackets_survive(self):
        for text in ('Facts [1] and [2] (see (a) [b]) end [','A (short) note (','List: [x] done, f(x)[0] (['):
            for size in (1,2,5,99):
                links=Clean();self.assertEqual(''.join(links.feed(text[i:i+size]) for i in range(0,len(text),size))+links.finish(),text)
    def test_odd_events_are_skipped(self):
        found=Found()
        for event in ({},{'type':'response.output_item.done','item':5},{'type':'response.output_item.done','item':{'type':'web_search_call','action':'x'}},{'type':'response.output_text.annotation.added','annotation':[]},
                      {'type':'response.output_text.annotation.added','annotation':{'type':'url_citation','url':5}},{'type':'response.output_item.done','item':{'type':'message','content':[5,{'annotations':[5]}]}},
                      {'type':'response.output_item.done','item':{'type':'web_search_call','action':{'queries':[5,'a'*999]}}}):found.feed(event)
        self.assertEqual(found.sources,{});self.assertEqual([len(q) for q in found.queries],[200])
        for i in range(30):found.feed(cited(f'https://a.example/{i}','t'))
        self.assertEqual(len(found.sources),web_ask.MAX_SOURCES)


class SearchTests(ChatGPTAnswers):
    """ChatGPTAnswers' own tests run again here with web search on: nothing about them may change."""
    def setUp(self):super().setUp();self.plan.choose(web=True)
    def look(self,question='star citizen news',**kw):return answer(question,self.kb,None,cloud=self.plan,web=True,**kw)
    def test_answer_names_chatgpt_and_what_was_sent(self):
        self.ask();self.assertEqual(self.api.sent()[0]['tools'],[{'type':'web_search'}]);self.assertEqual(set(self.api.sent()[0]),{'model','instructions','input','store','stream','tools'})
    test_limit_pauses_and_local_answers=None      # its status line reads differently with web search on; the pause itself is tested below

    def test_off_by_default_and_off_sends_no_tool(self):
        self.assertFalse(Plan(self.dir/'new',session=self.session(),open_url=self.api).choices['web'])
        self.plan.choose(web=False);self.ask();self.assertNotIn('tools',self.api.sent()[0]);self.assertNotIn('search the web',json.dumps(self.api.sent()[0]));self.assertEqual(self.plan.searching(private=False),web_ask.OFF)

    def test_pages_become_numbered_sources(self):
        self.api.stream=page_answer();heard=[];text=self.look(cancel=threading.Event(),on_text=heard.append)
        self.assertIn('adds a new station [w1]. Pyro has six planets [w2][w1]. See this.',text)
        self.assertIn('Searched the web for: "star citizen new patch"; "pyro planets".',text)
        self.assertIn('\n[w1] Patch news — https://robertsspaceindustries.com/comm-link/in-game-news\n[w2] Pyro system — '+WIKI,text)
        for word in ('evil.example','javascript','utm_source','Unverified'):self.assertNotIn(word,text)
        self.assertNotIn('http',''.join(heard));self.assertEqual(for_ears(text),'The patch adds a new station. Pyro has six planets. See this.')
        self.assertIn('/comm-link/in-game-news',in_universe(text));self.assertIn('/comm-link/in-game-news',in_universe('A game.\n'+text))

    def test_a_search_sends_only_the_words(self):
        for key,value in (('callsign','Zephyrine'),('home','Orison'),('ship','Cutlass Black')):preferences(self.kb,key,value)
        self.plan.choose(ship=True,about=True);self.look('test beacon news',situation='Live: at Daymar',session_notes='Bob');sent=json.dumps(self.api.sent()[0])
        for word in ('Zephyrine','Orison','Cutlass','Daymar','Bob','hums at Crusader'):self.assertNotIn(word,sent)
        self.assertIn('test beacon news',sent);self.assertIn('It answered without searching the web.',self.look())

    def test_a_follow_up_is_no_request_for_a_search(self):
        for _ in range(2):self.ask()
        self.assertEqual(len(self.api.sent()[1]['input']),3)      # the first question and answer go along
        for body in self.api.sent():self.assertNotIn('asked for a web search',body['instructions'])
        self.look();self.assertIn('asked for a web search',self.api.sent()[2]['instructions'])

    def test_nothing_is_sent_when_it_may_not(self):
        self.assertEqual(self.plan.searching(private=True),web_ask.PRIVATE);self.plan.choose(spoken=False);self.assertEqual(self.plan.searching(private=False,spoken=True),web_ask.SPOKEN);self.assertEqual(self.plan.searching(private=False),'')
        for key,value in (('private','on'),('performance','offline')):
            preferences(self.kb,key,value);self.assertIn('did not search',self.look());preferences(self.kb,key,'off' if key=='private' else 'light')
        self.plan.sign_out();self.assertFalse(self.plan.choices['web']);self.assertEqual(self.plan.searching(private=False),web_ask.SIGNED_OUT);self.assertEqual(self.api.sent(),[])

    def test_a_model_without_web_search_still_answers(self):
        url=API+'/responses'
        self.api.fail[url]=[(400,{'error':{'code':'subscription_sharing_unsupported_capability','param':'tools'}}),None,None];text=self.ask()
        self.assertIn('Answered by ChatGPT',text);self.assertIn('This model can not search the web.',text);self.assertEqual(['tools' in b for b in self.api.sent()],[True,False]);self.assertFalse(self.plan.paused)
        self.assertEqual(self.plan.searching(private=False),web_ask.REFUSED);self.plan.choose(model='gpt-b',model_name='GPT B');self.assertEqual(self.plan.searching(private=False),'')
        self.api.fail[url]=[(400,{})];self.assertEqual(self.look(),web_ask.REFUSED)

    def test_a_failed_search_says_so_and_no_other_answer_steps_in(self):
        self.api.stream=sse({'type':'response.failed','response':{'error':{'code':'subscription_sharing_usage_limit_exceeded'}}})
        for _ in (0,1):self.assertEqual(self.look(),"I could not search the web: your plan's or this app's limit is reached.")
        self.assertEqual(self.local,[]);self.assertEqual(len(self.api.sent()),1)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 not installed')
class WindowTests(Base):
    def test_switch_ask_type_speak_and_click(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtCore import QEvent,QPointF,Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        from sc_copilot import chat_qt,desktop
        app=QApplication.instance() or QApplication([])
        def wait():
            end=time.monotonic()+20
            while w.worker is not None and time.monotonic()<end:app.processEvents();time.sleep(0.01)
            self.assertIsNone(w.worker)
        def ask(text):w.question.setText(text);w.ask_now();wait()
        self.connect()
        with patch.object(desktop,'DATA',self.dir),patch.object(Ollama,'_chat',side_effect=OSError):
            w=desktop.Window()
            try:
                card=w.chatgpt;card.plan=self.plan;card.show();self.assertFalse(card.switches['web'].isChecked())
                ask('search the web for star citizen news');self.assertIn(web_ask.OFF,w.output.toPlainText());self.assertEqual(self.api.sent(),[])
                card.switches['web'].click();self.assertTrue(self.make().choices['web']);self.assertIn('web search on',card.line.text())
                self.api.stream=page_answer();ask('search the web for star citizen news');self.assertEqual(len(self.api.sent()),1);self.assertEqual(w.question.text(),'')
                self.assertIn('Question: star citizen news',self.api.sent()[0]['input'][0]['content']);self.assertIn('Patch news — https://',w.output.toPlainText())
                cursor=w.output.document().find('[w1]');cursor.setPosition(cursor.selectionStart()+2);w.output.setTextCursor(cursor);spot=QPointF(w.output.cursorRect().center())
                with patch.object(chat_qt.QDesktopServices,'openUrl') as opened:
                    for kind in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease):
                        event=QMouseEvent(kind,spot,w.output.viewport().mapToGlobal(spot),Qt.MouseButton.LeftButton,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
                        (w.output.mousePressEvent if kind==QEvent.Type.MouseButtonPress else w.output.mouseReleaseEvent)(event)
                    self.assertEqual(opened.call_args.args[0].toString(),'https://robertsspaceindustries.com/comm-link/in-game-news')
                said=[]
                with patch.object(w,'background_authorized',return_value=True),patch.object(w.crew,'say',side_effect=lambda who,text,**kw:said.append(text)):
                    self.assertTrue(w.web.take('search the web for that','wake'));wait()
                self.assertIn('Question: star citizen news',json.dumps(self.api.sent()[1]));self.assertEqual(said[0],'Searching the web.');self.assertTrue(said[1].startswith('The patch adds a new station. Pyro'));self.assertNotIn('http',said[1])
                with patch.object(w,'background_authorized',return_value=True),patch.object(w.crew,'say',side_effect=lambda who,text,**kw:said.append(text)),patch.object(w,'run_job',return_value=False):
                    self.assertTrue(w.web.take('search the web for news','wake'))
                self.assertIn('Another operation is running',said[-1])
                w.private_conversation.setChecked(True);ask('search the web for star citizen news');self.assertIn(web_ask.PRIVATE,w.output.toPlainText());self.assertEqual(len(self.api.sent()),2)
            finally:w.close();app.processEvents()


del ChatGPTAnswers,Base      # imported to build on, not to run twice


if __name__=='__main__':unittest.main()
