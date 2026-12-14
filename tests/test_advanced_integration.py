import io,json,socket,tempfile,threading,unittest
from pathlib import Path
from sc_copilot.core import Knowledge,answer
from sc_copilot.gameplay import command
from sc_copilot.intelligence import preferences
from sc_copilot.sprint import relevant_history
from sc_copilot.desktop_tools import backup,restore
from sc_copilot.release import sha256_file
from sc_copilot.crew_peer import identity,boards
from sc_copilot.crew_secure import generate_key
from sc_copilot.crew_sync import listen,transmit
from sc_copilot.awareness import Event,NoticeGate
from sc_copilot.wiki_refresh import fetch_category,export_categories_delta
from sc_copilot.delta import apply_delta
from sc_copilot.configurations import command as configuration


class AdvancedIntegration(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.kb=Knowledge(self.root/'db.sqlite')
    def ingest(self,rows):
        p=self.root/'data.json';p.write_text(json.dumps(rows));self.kb.ingest(p)
    def test_rank_and_exact_filters(self):
        self.ingest({'ships':[{'name':'Gladius','version':'v1'},{'name':'Gladius Valiant','version':'v2'},{'name':'Gladius','version':'v2'}], 'items_Shield':[{'name':'Gladius shield','version':'v2'}]})
        self.assertEqual([x[1] for x in self.kb.search('tell me about Gladius',category='ships',version='v2')],['Gladius','Gladius Valiant'])
        self.assertEqual(self.kb.search('Gladius',category='ships',version='v3'),[])
        self.assertIn('no fallback',command(self.kb,'/knowledge-search ships | v3 | Gladius'))
        self.assertIn('Advisor input',command(self.kb,'/knowledge-search ships | Unknown | Gladius'))
    def test_lexical_shortlist_deduplicates_visible_evidence(self):
        repeated={'name':'Fixture','version':'v1','description':'shield alpha'}
        self.ingest({'ships':[repeated]*6+[
            {'name':'Fixture','version':'v1','description':'shield beta'},
            {'name':'Fixture','version':'v2','description':'shield alpha'},
            {'name':'Fixture Variant','version':'v1','description':'shield gamma'}]})
        rows=self.kb.search('Fixture',limit=4,category='ships')
        self.assertEqual(len(rows),4)
        self.assertEqual(len(set(rows)),4)
        self.assertEqual({r[4] for r in rows},{'v1','v2'})
        self.assertTrue(any('beta' in r[2] for r in rows))
        scoped=self.kb.search('Fixture',limit=4,category='ships',version='v1')
        self.assertEqual(len(scoped),3)
        self.assertTrue(all(r[4]=='v1' for r in scoped))
        with self.kb.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM records').fetchone()[0],9)

    def test_observed_build_evidence_filter(self):
        self.ingest({'ships':[{'name':'Gladius','version':'v.12345','marker':'good'},{'name':'Gladius','version':'v.54321','marker':'old'}]})
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture answer'
        p=Fake();r=answer('Tell me about Gladius',self.kb,p,'Log: readable; build ID: 12345;')
        self.assertIn('v.12345',r);self.assertNotIn('v.54321',r);self.assertIn('exact observed-build filter: v.12345',p.messages[-1]['content'])

    def test_followup_anchor_and_patch_scope(self):
        self.ingest({'ships':[
            {'name':'Gladius','version':'v.12345','range':'current fixture'},
            {'name':'Gladius','version':'v.54321','range':'old fixture'},
            {'name':'Arrow','version':'v.12345','range':'unrelated fixture'}],
            'items_Shield':[{'name':'Gladius Shield','version':'v.12345','range':'related fixture'}]})
        self.kb.remember('Tell me about Gladius','Earlier answer')
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture answer'
        p=Fake()
        r=answer('What is its range?',self.kb,p,'Log: readable; build ID: 12345;')
        self.assertIn('Possible follow-up referent',p.messages[-1]['content'])
        self.assertIn('Gladius',r)
        self.assertNotIn('Arrow',r)
        self.assertNotIn('v.54321',r)
        self.assertTrue(all('Gladius' in x[1] for x in self.kb.search('range',anchor='Gladius')))
        self.assertEqual(self.kb.search('range',anchor='Gladius',version='v3'),[])

    def test_followup_ambiguity_and_session_boundary(self):
        self.ingest({'ships':[{'name':'Gladius','version':'v1'},{'name':'Arrow','version':'v1'}]})
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture answer'
        self.kb.remember('Compare Gladius and Arrow','Earlier answer')
        p=Fake();answer('What is its range?',self.kb,p)
        self.assertNotIn('Possible follow-up referent',p.messages[-1]['content'])
        self.kb.remember('Tell me about Gladius','Earlier answer')
        self.kb.new_session()
        p=Fake();answer('What is its range?',self.kb,p)
        self.assertNotIn('Possible follow-up referent',p.messages[-1]['content'])
        self.kb.remember('Tell me about Gladius','Earlier answer')
        p=Fake();answer('Explain its range on Arrow',self.kb,p)
        self.assertNotIn('Possible follow-up referent',p.messages[-1]['content'])

    def test_domain_vocabulary_expansion(self):
        self.ingest({'ships':[{'name':'Fixture','version':'v1','description':'electromagnetic signature'}]})
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture answer'
        p=Fake();r=answer('Explain EM',self.kb,p)
        self.assertIn('Fixture',r)
        self.assertIn('electromagnetic signature',p.messages[-1]['content'])


    def test_hybrid_rank_and_exact_identity(self):
        from sc_copilot.core import hybrid_rank
        rows=[('ships','A','first','source','v1'),('ships','B','second','source','v1'),
              ('ships','C','third','source','v1')]
        embed=lambda texts:[[1,0],[-1,0],[1,0],[0,1]]
        ranked,used=hybrid_rank('test query',rows,embed)
        self.assertTrue(used);self.assertEqual(ranked[0][1],'B')
        ranked,used=hybrid_rank('A',rows,embed)
        self.assertTrue(used);self.assertEqual(ranked[0][1],'A')

    def test_hybrid_invalid_vectors_fall_back(self):
        from sc_copilot.core import hybrid_rank
        rows=[('ships',str(i),'body','source','v1') for i in range(3)]
        for malformed in (None,[],[[1],[1]],[[1],[1],[1],[0]],
                          [[1],[1],[1],[float('nan')]],[[1],[1,2],[1],[1]],
                          [[1],[1],[1],[True]]):
            with self.subTest(malformed=malformed):
                self.assertEqual(hybrid_rank('query',rows,lambda texts:malformed),(rows,False))
        def fail(texts):raise OSError('offline')
        self.assertEqual(hybrid_rank('query',rows,fail),(rows,False))

    def test_embedding_transport_bounds(self):
        from unittest.mock import patch
        from sc_copilot.core import local_embeddings
        class Opener:
            def __init__(inner,payload):inner.payload=payload
            def open(inner,req,timeout):
                self.assertEqual(req.full_url,'http://127.0.0.1:11434/api/embed')
                self.assertEqual(timeout,15)
                body=json.loads(req.data)
                self.assertEqual(body['model'],'nomic-embed-text')
                self.assertFalse(body['truncate'])
                self.assertEqual(body['keep_alive'],'0')
                return io.BytesIO(inner.payload)
        good=json.dumps({'model':'nomic-embed-text','embeddings':[[1,0],[0,1]]}).encode()
        with patch('sc_copilot.core.urllib.request.build_opener',return_value=Opener(good)):
            self.assertEqual(local_embeddings(['q','record']),[[1,0],[0,1]])
        for bad in (b'x'*(2*1024*1024+1),b'{"model":"other","embeddings":[]}',
                    b'{"model":"nomic-embed-text","embeddings":NaN}'):
            with patch('sc_copilot.core.urllib.request.build_opener',return_value=Opener(bad)):
                with self.assertRaises(ValueError):local_embeddings(['q','record'])
        with self.assertRaises(ValueError):local_embeddings(['q','x'*2001])

    def test_hybrid_opt_in_and_mode_gates(self):
        from unittest.mock import patch
        from sc_copilot.core import Ollama
        self.ingest({'ships':[{'name':'Fixture A','version':'v.12345','description':'shield'},
                             {'name':'Fixture B','version':'v.12345','description':'shield'},
                             {'name':'Fixture C','version':'v.54321','description':'shield'}]})
        provider=Ollama(performance='balanced')
        with patch.object(provider,'chat',return_value='fixture answer'), patch(
                'sc_copilot.core.local_embeddings',return_value=[[1,0],[1,0],[0,1]]) as embed:
            answer('Explain shield behavior',self.kb,provider,'build ID: 12345;')
            embed.assert_not_called()
            preferences(self.kb,'semantic','on')
            r=answer('Explain shield behavior',self.kb,provider,'build ID: 12345;')
            embed.assert_called_once()
            self.assertEqual(len(embed.call_args.args[0]),3)
            self.assertNotIn('Fixture C',r)
        light=Ollama(performance='light')
        with patch.object(light,'chat',return_value='fixture answer'), patch(
                'sc_copilot.core.local_embeddings',side_effect=AssertionError('must not embed')):
            answer('Explain shield behavior',self.kb,light)
            preferences(self.kb,'performance','offline')
            self.assertIn('Knowledge-only mode',answer('Explain shield behavior',self.kb,provider))


    def test_ram_guard_thresholds_and_unknown(self):
        from sc_copilot.core import adaptive_mode
        g=1024**3
        for selected,available,expected in [('quality',g,'offline'),('quality',2*g,'light'),
                ('quality',4*g,'balanced'),('quality',8*g,'quality'),
                ('light',20*g,'light'),('balanced',None,'balanced'),
                ('offline',20*g,'offline'),('quality',-1,'quality')]:
            self.assertEqual(adaptive_mode(selected,available),expected)

    def test_budget_preserves_request_and_utf8(self):
        from sc_copilot.core import bounded_prompt,pack_sections
        system={'role':'system','content':'rules'}
        user={'role':'user','content':'question'}
        old={'role':'user','content':'界'*200}
        recent={'role':'user','content':'recent'}
        self.assertEqual(bounded_prompt([system,old,recent,user],512,50),[system,recent,user])
        self.assertEqual(bounded_prompt([user],512,50),[user])
        packed,used=pack_sections('rules','question',[(1,'a'*30),(2,'界'*200),(3,'small')],512,50)
        self.assertEqual(used,[1,3]);self.assertTrue(packed.startswith('question'))
        self.assertNotIn('界',packed)
        with self.assertRaises(ValueError):pack_sections('rules','界'*200,[],512,50)

    def test_adaptive_request_downgrade_and_recovery(self):
        from unittest.mock import patch
        from sc_copilot.core import Ollama
        preferences(self.kb,'adaptive','on');preferences(self.kb,'tools','on')
        preferences(self.kb,'semantic','on')
        provider=Ollama(performance='quality')
        with patch('sc_copilot.core.available_memory_bytes',return_value=1024**3), patch.object(
                Ollama,'chat',side_effect=AssertionError('must not infer')):
            r=answer('Explain shields',self.kb,provider)
            self.assertIn('Knowledge-only mode',r);self.assertIn('quality → offline',r)
        with patch('sc_copilot.core.available_memory_bytes',return_value=5*1024**3), patch('sc_copilot.resources.system_cpu',return_value=0), patch.object(
                Ollama,'chat',return_value='fixture answer') as chat, patch(
                'sc_copilot.core.local_embeddings',side_effect=AssertionError('must not embed')):
            r=answer('Explain shields',self.kb,provider)
            chat.assert_called_once();self.assertIn('quality → balanced',r)
        self.assertEqual(provider.performance[0],12288)

    def test_light_budget_keeps_evidence_and_rejects_oversize_question(self):
        from unittest.mock import patch
        from sc_copilot.core import Ollama,bounded_prompt
        self.ingest({'ships':[{'name':'Fixture '+str(i),'version':'v1',
                              'description':'shield '+('abc '*500)} for i in range(4)]})
        self.kb.remember('q'*500,'a'*600)
        self.kb.remember('q'*500,'a'*600)
        provider=Ollama(performance='light')
        with patch.object(provider,'chat',return_value='fixture answer') as chat:
            result=answer('Explain shield behavior',self.kb,provider)
            messages=chat.call_args.args[0]
            self.assertEqual(bounded_prompt(messages,4096,350),messages)
            self.assertIn('Question: Explain shield behavior',messages[-1]['content'])
            self.assertIn('Fixture',messages[-1]['content'])
            self.assertIn('Retrieved sources',result)
            chat.reset_mock()
            r=answer('x'*7000,self.kb,provider)
            self.assertIn('context budget',r);chat.assert_not_called()


    def test_unresolved_build_withholds_historical_evidence(self):
        self.ingest({'ships':[{'name':'Old Ship','version':'v.12345','marker':'historical shield'}]})
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture'
        provider=Fake()
        r=answer('Explain shield mechanics',self.kb,provider,'Log: readable; build ID: 99999;')
        self.assertIn('historical retrieval withheld',r)
        self.assertNotIn('Retrieved sources',r)
        self.assertIn('No matching records',provider.messages[-1]['content'])
        self.assertNotIn('Old Ship',provider.messages[-1]['content'])

    def test_ambiguous_build_withholds_vector_and_unscoped_tools(self):
        from sc_copilot.core import Ollama
        from unittest.mock import patch
        self.ingest({'ships':[{'name':'Fixture A','version':'live.12345','marker':'shield'},
                             {'name':'Fixture B','version':'ptu.12345','marker':'shield'}]})
        for key in ('tools','semantic','vector'):preferences(self.kb,key,'on')
        provider=Ollama(performance='quality')
        with patch.object(provider,'chat',return_value='fixture') as chat, \
             patch('sc_copilot.sprint.model_evidence',side_effect=AssertionError('unscoped tool')), \
             patch('sc_copilot.core.local_embeddings',side_effect=AssertionError('unscoped embed')), \
             patch('sc_copilot.vector_index.search',side_effect=AssertionError('unscoped index')):
            r=answer('Explain shield mechanics',self.kb,provider,'build ID: 12345;')
            self.assertIn('historical retrieval withheld',r)
            chat.assert_called_once()
            self.assertNotIn('Fixture A',chat.call_args.args[0][-1]['content'])

    def test_unique_build_blocks_unscoped_model_tools(self):
        from sc_copilot.core import Ollama
        from unittest.mock import patch
        self.ingest({'ships':[{'name':'Current','version':'v.12345','marker':'shield'},
                             {'name':'Old','version':'v.54321','marker':'shield'}]})
        preferences(self.kb,'tools','on')
        provider=Ollama(performance='quality')
        with patch.object(provider,'chat',return_value='fixture') as chat, \
             patch('sc_copilot.sprint.model_evidence',side_effect=AssertionError('unscoped tool')):
            r=answer('Explain shield mechanics',self.kb,provider,'build ID: 12345;')
            self.assertIn('Current',r);self.assertNotIn('Old',r)
            chat.assert_called_once()

    def test_private_mode_suppresses_history_retrieval_and_storage(self):
        self.kb.remember('old private context','old response')
        preferences(self.kb,'memory','on')
        preferences(self.kb,'private','on')
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture'
        p=Fake()
        answer('Explain the universe',self.kb,p)
        self.assertNotIn('old private context',str(p.messages))
        self.assertEqual(self.kb.history(),[('old private context','old response')])
        self.kb.remember('direct exchange','answer')
        self.assertEqual(len(self.kb.history()),1)
        preferences(self.kb,'private','off')
        self.kb.remember('new exchange','answer')
        self.assertEqual(len(self.kb.history()),2)

    def test_private_opt_out_survives_profile_reset(self):
        from sc_copilot.intelligence import clear_preferences
        preferences(self.kb,'private','on')
        preferences(self.kb,'goal','exploration')
        clear_preferences(self.kb)
        self.assertEqual(preferences(self.kb),{'private':'on'})
        self.kb.clear_history()
        self.kb.remember('not retained','answer')
        self.assertEqual(self.kb.history(),[])

    def test_session_scope_and_clear(self):
        preferences(self.kb,'memory','on');preferences(self.kb,'ship','Gladius')
        for i in range(5):self.kb.remember('Gladius old secret '+str(i),'old answer')
        self.assertTrue(relevant_history(self.kb,'Gladius'))
        self.assertIn('Prior exchanges retained',command(self.kb,'/session-new'))
        reopened=Knowledge(self.kb.path);self.assertEqual(reopened.recent_context(),[]);self.assertEqual(relevant_history(reopened,'Gladius'),[])
        self.assertEqual(preferences(reopened)['ship'],'Gladius');self.assertTrue(reopened.history())
        class Fake:
            def chat(inner,messages):inner.messages=messages;return 'fixture answer'
        p=Fake();answer('Tell me about Gladius',reopened,p);self.assertNotIn('old secret',str(p.messages));self.assertIn('1 stored exchanges',command(reopened,'/session-summary'))
        reopened.clear_history();reopened.remember('new','answer');self.assertEqual(reopened.recent_context(),[('new','answer')])
    def test_backup_migration_and_integrity(self):
        self.ingest({'ships':[{'name':'Test','version':'v1'}]});self.kb.remember('old','a')
        with self.kb.connect() as db:db.execute('DROP TABLE conversation_scope')
        p=self.root/'legacy.sqlite';backup(self.kb,p)
        self.kb.new_session();self.kb.remember('new','a');restore(self.kb,p,sha256_file(p))
        self.assertEqual(self.kb.recent_context(),[('old','a')]);self.assertIn('integrity-check passed',command(self.kb,'/database-check'))
        self.kb.new_session();self.assertEqual(self.kb.recent_context(),[]);self.assertEqual(self.kb.search('Test')[0][1],'Test')
        with self.kb.connect() as db:db.execute('DROP TABLE records')
        self.assertIn('FAILED',command(self.kb,'/database-check'))
    def test_recurring_signed_acceptance(self):
        source=Knowledge(self.root/'source.sqlite');sp,sk=identity();rp,rk=identity();group=generate_key();ready=threading.Event();stop=threading.Event();out=[];errors=[]
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        def recv():
            try:out.append(listen(self.kb,'127.0.0.1',group,sk,stop,seconds=30,port=port,ready=ready,receiver_private=rp))
            except Exception as exc:errors.append(exc)
        th=threading.Thread(target=recv);th.start()
        try:
            self.assertTrue(ready.wait(5));r=transmit(source,'127.0.0.1',sp,group,'Pilot',threading.Event(),seconds=20,interval=1,port=port,receiver_public=rk,max_attempts=2)
            self.assertIn('2 signed acceptances verified, 0 unconfirmed',r)
        finally:stop.set();th.join(5)
        self.assertFalse(th.is_alive());self.assertFalse(errors);self.assertIn('2 receipts transmitted',out[0]);self.assertIn('Pilot',boards(self.kb))
    def test_notification_priority_and_throttle(self):
        gate=NoticeGate();events=[Event('build','12345','t'),Event('disconnect','30000','t'),Event('disconnect','30001','t'),Event('login','success','t')]
        result=gate.select(events,10);self.assertEqual(len(result),2);self.assertIn('30001',result[0]);self.assertIn('12345',result[1]);self.assertEqual(gate.select(events,39),[]);self.assertEqual(len(gate.select(events,40)),2)
    def test_provider_rejects_conflicting_version_fields(self):
        class Opener:
            def __init__(inner,row):
                inner.raw=json.dumps({'data':[row],'meta':{'last_page':1,'total':1,'current_page':1}}).encode()
            def open(inner,*args,**kwargs):return io.BytesIO(inner.raw)
        for category in ('ships','missions','locations','items_Shield'):
            row={'uuid':'A','name':'Fixture','version':'v2','game_version':'v1','ports':[],'type':'Shield'}
            with self.subTest(category=category):
                with self.assertRaises(ValueError):
                    fetch_category(category,'v2',opener=Opener(row),pause=0)
                row['game_version']='v2'
                self.assertEqual(fetch_category(category,'v2',opener=Opener(row),pause=0),[row])
        row={'uuid':'A','name':'Fixture','game_version':'v2'}
        self.assertEqual(fetch_category('missions','v2',opener=Opener(row),pause=0),[row])
        row['version']=''
        with self.assertRaises(ValueError):
            fetch_category('missions','v2',opener=Opener(row),pause=0)

    def test_reviewed_provider_acquisition(self):
        self.ingest({'missions':[{'name':'Old','uuid':'A','version':'v1'}]})
        class Opener:
            def __init__(inner,raw):inner.raw=raw
            def open(inner,*a,**k):return io.BytesIO(inner.raw)
        bad=b'{"data":[],"data":[],"meta":{}}'
        with self.assertRaisesRegex(ValueError,'Duplicate'):fetch_category('missions','v2',opener=Opener(bad))
        raw=json.dumps({'data':[{'uuid':'A','name':'New','version':'v2'}],'meta':{'last_page':1,'total':1,'current_page':1}}).encode()
        p=self.root/'proposal.json';self.assertIn('No knowledge changed',export_categories_delta(self.kb,['missions'],'v2',p,opener=Opener(raw)))
        self.assertTrue(self.kb.search('Old'));self.assertFalse(self.kb.search('New'));apply_delta(self.kb,p,sha256_file(p));self.assertTrue(self.kb.search('New'))
    def test_contextual_readiness(self):
        self.ingest({'ships':[{'name':'Test','version':'v1','ports':[]}]});preferences(self.kb,'ship','Test');preferences(self.kb,'goal','salvage')
        self.assertIn('salvage readiness',command(self.kb,'/recommend'))
        preferences(self.kb,'goal','mining and salvage');self.assertIn('Multiple goal roles',command(self.kb,'/recommend'))
    def test_stock_relative_leaf_rates(self):
        def item(uid,rate):return {'name':uid,'uuid':uid,'version':'v1','type':'Shield','size':1,'required_tags':[],'resource_network':{'is_networked':True,'states':[{'name':'Online','deltas':[{'type':'Consumption','resource':'Power','rate':rate}]}]}}
        port={'name':'L','type':'Shield','editable':True,'sizes':{'min':1,'max':1},'compatible_types':[{'type':'Shield'}],'port_tags':[],'equipped_item_uuid':'A'}
        self.ingest({'ships':[{'name':'Test','version':'v1','ports':[port]}],'items_Shield':[item('A',4),item('B',2)]})
        tree=json.dumps([{'port':'L','kind':'Shield','item':'uuid:B','children':[]}]);self.assertIn('Saved',configuration(self.kb,'/configuration-save',['Trial','Test',tree]))
        report=command(self.kb,'/configuration-report Trial | combat');self.assertIn('1/1 selected components modeled',report);self.assertIn('power draw -2',report);self.assertIn('power +2; coolant +0',report)
