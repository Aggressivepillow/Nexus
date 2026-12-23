"""ChatGPT plan: sign-in, what is sent, limits and the fallback, against a stand-in for OpenAI. The real service is not contacted."""
import base64,hashlib,importlib.util,io,json,os,random,tempfile,threading,time,unittest,urllib.error,urllib.parse,urllib.request
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from sc_copilot import chatgpt,chatgpt_signin as signin,understand
from sc_copilot.chatgpt import Plan
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.intelligence import preferences
from sc_copilot.reply_polish import for_ears


def prime(rng,bits=1024):
    while True:
        n=rng.getrandbits(bits)|3<<bits-2|1
        if any(n%p==0 for p in (3,5,7,11,13,17,19,23,29,31,37,41,43,47,53)) or n%65537==1:continue
        if all(pow(a,n-1,n)==1 for a in (2,3,5)):return n


def make_key(seed):
    rng=random.Random(seed);p,q=prime(rng),prime(rng);return p*q,pow(65537,-1,(p-1)*(q-1))


KEY=make_key(1)       # a throwaway key for the tests only
b64=lambda raw:base64.urlsafe_b64encode(raw).rstrip(b'=').decode()


def signed(claims,key=KEY,header=None):
    text=b64(json.dumps(header or {'alg':'RS256','kid':'k1'}).encode())+'.'+b64(json.dumps(claims).encode());n,d=key
    tail=signin.SHA256_INFO+hashlib.sha256(text.encode()).digest()
    return text+'.'+b64(pow(int.from_bytes(b'\x00\x01'+b'\xff'*(253-len(tail))+b'\x00'+tail,'big'),d,n).to_bytes(256,'big'))


def http_error(url,code,body):return urllib.error.HTTPError(url,code,'',{},io.BytesIO(json.dumps(body).encode()))


def sse(*events):return b''.join(b'event: '+e['type'].encode()+b'\ndata: '+json.dumps(e).encode()+b'\n\n' for e in events)


GOOD=sse({'type':'response.created','response':{}},{'type':'response.output_text.delta','delta':'The Gladius has '},{'type':'response.output_text.delta','delta':'no cargo grid [1].'},{'type':'response.completed','response':{}})


class FakeOpenAI:
    """Answers like OpenAI's documented endpoints and keeps every request."""
    def __init__(self):
        self.calls=[];self.client='client-1';self.sub='person-1';self.scope=signin.SCOPES;self.claims={};self.nonce='';self.count=0
        self.stream=GOOD;self.fail={};self.key=KEY;self.good={'access-1'}
    def __call__(self,request,timeout=0):
        url=request.full_url;body=request.data;self.calls.append((url,body,dict(request.header_items())))
        failure=self.fail.get(url)
        if failure:
            failure=failure.pop(0) if isinstance(failure,list) else failure
            if failure is not None:raise http_error(url,*failure) if isinstance(failure,tuple) else failure
        if url==signin.JWKS:return self.reply({'keys':[{'kty':'RSA','kid':'k1','use':'sig','n':b64(self.key[0].to_bytes(256,'big')),'e':b64(b'\x01\x00\x01')}]})
        if url==signin.TOKEN:
            self.count+=1;now=time.time();self.good={f'access-{self.count}'}
            out={'access_token':f'access-{self.count}','refresh_token':f'refresh-{self.count}','token_type':'Bearer','expires_in':3600,'scope':self.scope}
            if b'authorization_code' in body:
                out['id_token']=signed({'iss':signin.ISSUER,'aud':self.client,'exp':now+600,'nonce':self.nonce,'sub':self.sub,'email':'pilot@example.com',**self.claims})
            return self.reply(out)
        if url==signin.REVOKE:return closing(io.BytesIO(b''))
        if request.get_header('Authorization')[7:] not in self.good:raise http_error(url,401,{'detail':'no'})
        if url==signin.API+'/models':
            return self.reply({'models':[{'slug':'hidden','display_name':'Hidden','visibility':'hide'},{'slug':'gpt-a','display_name':'GPT A','visibility':'list'},{'slug':'gpt-b','display_name':'GPT B','visibility':'list'}]})
        if url==signin.API+'/responses':return closing(io.BytesIO(self.stream))
        raise AssertionError(url)
    @staticmethod
    def reply(data):return closing(io.BytesIO(json.dumps(data).encode()))
    def sent(self):return [json.loads(b) for u,b,_ in self.calls if u.endswith('/responses')]


class Base(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name);self.api=FakeOpenAI();self.now=1000.0;self.opened=[]
        self.plan=self.make()
    def session(self):return signin.Session(self.dir,open_url=self.api,protect=lambda b:b[::-1],unprotect=lambda b:b[::-1])
    def make(self):return Plan(self.dir,session=self.session(),open_url=self.api,clock=lambda:self.now)
    def browser(self,change=None,first=None):
        """The player's browser: reads the address Nexus opened and calls back like OpenAI's page."""
        def go(url):
            self.opened.append(url);asked={k:v[0] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()};self.api.nonce=asked['nonce']
            back={'code':'c0de','state':asked['state'],'client_id':self.api.client};back.update(change or {});back={k:v for k,v in back.items() if v is not None}
            def visit():
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                for query,path in ([first] if first else [])+[(back,asked['redirect_uri'])]:
                    try:opener.open((path if path.startswith('http') else asked['redirect_uri'].replace('/auth/callback',path))+'?'+urllib.parse.urlencode(query),timeout=5).close()
                    except urllib.error.HTTPError as exc:exc.close()
            threading.Thread(target=visit,daemon=True).start()
        return go
    def connect(self):self.plan.sign_in(self.browser())


class SignInTests(Base):
    def test_first_sign_in_registers_checks_and_saves_encrypted(self):
        self.assertEqual(self.plan.sign_in(self.browser()),'pilot@example.com')
        asked={k:v[0] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.opened[0]).query).items()}
        self.assertTrue(self.opened[0].startswith('https://auth.openai.com/api/accounts/authorize?'))
        self.assertEqual((asked['client_id'],asked['agent_name_hint'],asked['code_challenge_method'],asked['resource']),('dynamic_agent_client','Nexus','S256','https://api.openai.com/v1'))
        self.assertRegex(asked['redirect_uri'],r'^http://127\.0\.0\.1:\d+/auth/callback$');self.assertRegex(asked['ext_agent_host_id'],r'^urn:uuid:[0-9a-f-]{36}$')
        form=urllib.parse.parse_qs(self.api.calls[0][1].decode())
        self.assertEqual(form['client_id'],['client-1']);self.assertEqual(b64(hashlib.sha256(form['code_verifier'][0].encode()).digest()),asked['code_challenge'])
        self.assertTrue(self.plan.ready);self.assertEqual(self.plan.model_name,'GPT A')
        for path in self.dir.iterdir():
            for secret in (b'access-1',b'refresh-1',b'pilot@example.com'):self.assertNotIn(secret,path.read_bytes())
        again=self.make();self.assertTrue(again.ready);self.assertEqual(again.session.email,'pilot@example.com')

    def test_second_sign_in_keeps_client_and_host(self):
        self.connect();host=self.plan.session.record['host'];self.assertTrue(self.plan.sign_out());self.assertFalse(self.plan.on)
        self.assertIn(b'token=refresh-1',next(b for u,b,_ in self.api.calls if u==signin.REVOKE))
        self.plan.sign_in(self.browser({'client_id':None}))
        asked=urllib.parse.parse_qs(urllib.parse.urlsplit(self.opened[1]).query)
        self.assertEqual(asked['client_id'],['client-1']);self.assertNotIn('agent_name_hint',asked);self.assertEqual(asked['ext_agent_host_id'],[host])

    def test_wrong_answers_connect_nothing(self):
        cases=[({'error':'access_denied','code':None},{},'did not allow'),({'client_id':None},{},'did not finish'),({'client_id':'dynamic_agent_client'},{},'did not finish'),
               ({},{'nonce':'other'},'safety checks'),({},{'iss':'https://evil.example'},'safety checks'),({},{'aud':'someone-else'},'safety checks'),({},{'aud':['client-1','x']},'safety checks'),({},{'exp':5},'safety checks')]
        for change,claims,words in cases:
            with self.subTest(change=change,claims=claims):
                self.api.claims=claims
                with self.assertRaisesRegex(signin.SignInError,words):self.plan.sign_in(self.browser(change))
                self.assertFalse(self.plan.session.signed_in);self.assertFalse(self.plan.on)

    def test_plan_permission_is_needed(self):
        self.api.scope='openid profile email offline_access'
        with self.assertRaisesRegex(signin.SignInError,'using your plan was not allowed'):self.connect()
        self.assertFalse(self.plan.session.signed_in)

    def test_a_reply_that_leaves_the_scope_out_granted_all_of_it(self):
        self.api.scope=None;self.connect();self.assertTrue(self.plan.session.signed_in)

    def test_requests_name_nexus_instead_of_python(self):
        from sc_copilot.release import VERSION
        with patch.object(urllib.request,'build_opener') as made:signin._open(urllib.request.Request(signin.TOKEN))
        self.assertEqual(made.return_value.open.call_args.args[0].get_header('User-agent'),'Nexus/'+VERSION)

    def test_forged_signature(self):
        self.api.key=make_key(2)
        with self.assertRaisesRegex(signin.SignInError,'safety checks'):self.connect()
        token=signed({'a':1});keys={'keys':[{'kty':'RSA','kid':'k1','n':b64(KEY[0].to_bytes(256,'big')),'e':b64(b'\x01\x00\x01')}]}
        for bad in (signed({'a':1},header={'alg':'none','kid':'k1'}),signed({'a':1},header={'alg':'HS256','kid':'k1'}),token[:-8]+'AAAAAAAA',token.rsplit('.',1)[0]+'.'):
            with self.assertRaises(ValueError):signin.verify_id_token(bad,keys,client_id='c',nonce='n',now=0)

    def test_other_account_does_not_replace_this_one(self):
        self.connect();self.api.sub='person-2'
        with self.assertRaisesRegex(signin.SignInError,'different ChatGPT account'):self.connect()
        self.assertEqual(self.plan.session.token(),'access-1')
        self.api.client='client-2';self.plan.sign_in(self.browser(),new_account=True)
        self.assertEqual(self.plan.session.record['active'],'client-2');self.assertEqual(set(self.plan.session.record['accounts']),{'client-1','client-2'})

    def test_stray_local_requests_are_ignored(self):
        self.plan.sign_in(self.browser(first=({'code':'evil','state':'guess'},'/auth/callback')));self.assertIn(b'code=c0de',self.api.calls[0][1])
        self.plan.sign_out();self.plan.sign_in(self.browser(first=({'state':'x'},'/other')));self.assertTrue(self.plan.on)

    def test_cancel_and_no_browser(self):
        cancel=threading.Event()
        with self.assertRaisesRegex(signin.SignInError,'cancelled'):self.plan.sign_in(lambda url:cancel.set(),cancel)
        with self.assertRaisesRegex(signin.SignInError,'browser did not open'):self.plan.sign_in(lambda url:False)
        self.assertEqual(self.api.calls,[])

    @unittest.skipIf(os.name=='nt','n/a on this platform: Windows can encrypt')
    def test_without_windows_encryption_nothing_starts(self):
        session=signin.Session(self.dir,open_url=self.api)
        with self.assertRaisesRegex(signin.SignInError,'store the sign-in safely'):session.sign_in(self.opened.append)
        self.assertEqual((self.opened,list(self.dir.iterdir())),([],[]))

    def test_renewal_replaces_both_tokens_and_a_dead_one_signs_out(self):
        self.connect();session=self.plan.session;session.record['tokens']['expires']=0
        self.assertEqual(session.token(),'access-2');self.assertIn(b'refresh_token=refresh-1',self.api.calls[-1][1]);self.assertNotIn(b'scope',self.api.calls[-1][1])
        self.assertEqual(self.session().record['tokens']['refresh'],'refresh-2')
        session.record['tokens']['expires']=0;self.api.fail[signin.TOKEN]=(503,{})
        with self.assertRaises(signin.Offline):session.token()
        self.assertTrue(session.signed_in)
        self.api.fail[signin.TOKEN]=(400,{'error':'invalid_grant'})
        with self.assertRaises(signin.SignedOut):session.token()
        self.assertFalse(session.signed_in);self.assertEqual(list(session.record['accounts']),['client-1']);self.assertFalse(self.session().signed_in)

    def test_damaged_file_is_signed_out(self):
        self.connect();(self.dir/'chatgpt-signin.json').write_text('{"blob":"AAAA"}');self.assertFalse(self.session().signed_in)

    def test_unconfirmed_sign_out_still_forgets(self):
        self.connect();self.api.fail[signin.REVOKE]=OSError();self.assertFalse(self.plan.sign_out());self.assertFalse(self.session().signed_in)


class AnswerTests(Base):
    def setUp(self):
        super().setUp();self.connect();self.kb=Knowledge(self.dir/'kb.sqlite3')
        with self.kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('lore','Test Beacon','The Test Beacon hums at Crusader.','wiki','4.0'))
        self.local=[]
        def chat(provider,messages,*args):
            self.local.append(messages);on_text=args[2] if len(args)>2 else None
            if on_text:on_text('Local words.')
            return 'Local words.'
        patcher=patch.object(Ollama,'_chat',chat);patcher.start();self.addCleanup(patcher.stop)
    def ask(self,question='what does the Test Beacon do',plan=None,**kw):return answer(question,self.kb,Ollama(),cloud=plan or self.plan,**kw)

    def test_answer_names_chatgpt_and_what_was_sent(self):
        text=self.ask();self.assertEqual(self.local,[]);self.assertIn('The Gladius has no cargo grid',text)
        self.assertIn('Answered by ChatGPT (GPT A) on your plan. Sent: your question, 1 public record.',text);self.assertNotIn('ChatGPT',for_ears(text))
        body=self.api.sent()[0];self.assertEqual(set(body),{'model','instructions','input','store','stream'});self.assertEqual((body['model'],body['store'],body['stream']),('gpt-a',False,True))
        self.assertTrue(all(i['role'] in ('user','assistant') for i in body['input']));self.assertEqual(json.loads(self.plan.last_sent),body)

    def test_nothing_personal_leaves_unless_allowed(self):
        for key,value in (('callsign','Zephyrine'),('home','Orison'),('ship','Cutlass Black'),('goal','buy a Polaris')):preferences(self.kb,key,value)
        personal=dict(context='actor_uec_balance: 777123 [telemetry]\nlast_session_marker: login',situation='Live: Gladius shields 40%; at Daymar; 777,123 aUEC; owns Pisces',session_notes='Secret note about Bob')
        self.ask(**personal);sent=json.dumps(self.api.sent()[0])
        for word in ('Zephyrine','Orison','Cutlass','Polaris','777','Daymar','Pisces','Bob','login','pilot@example.com'):self.assertNotIn(word,sent)
        self.plan.choose(ship=True);text=self.ask(**personal);sent=json.dumps(self.api.sent()[1])
        for word in ('Daymar','Pisces'):self.assertIn(word,sent)
        for word in ('777','Zephyrine','Bob','login'):self.assertNotIn(word,sent)
        self.assertIn('your ship and location',text)
        self.plan.choose(ship=False,about=True);self.ask(**personal);sent=json.dumps(self.api.sent()[2])
        for word in ('Zephyrine','Orison','Bob','Polaris'):self.assertIn(word,sent)
        self.assertNotIn('777',sent);self.assertNotIn('Daymar',sent)

    def test_private_mode_offline_mode_and_commands_send_nothing(self):
        self.assertIsNone(self.plan.for_question(private=True));self.assertIsNone(self.plan.for_question(private=False,control=True))
        self.plan.choose(spoken=False);self.assertIsNone(self.plan.for_question(private=False,spoken=True));self.assertIs(self.plan.for_question(private=False),self.plan)
        self.ask('/profile');preferences(self.kb,'performance','offline');self.ask();preferences(self.kb,'performance','light');preferences(self.kb,'private','on');self.ask()
        self.assertEqual(self.api.sent(),[]);self.assertEqual(len(self.local),1)

    def test_only_earlier_chatgpt_answers_are_repeated(self):
        answer('tell me about my secret stash of beacons',self.kb,Ollama(),cloud=None);self.ask();self.ask('and what else does it do')
        items=self.api.sent()[1]['input'];self.assertEqual([i['role'] for i in items],['user','assistant','user']);self.assertNotIn('secret stash',json.dumps(items))
        self.now+=chatgpt.EARLIER_AGE;self.ask();self.assertEqual(len(self.api.sent()[2]['input']),1)
        self.plan.forget();self.assertEqual(self.plan.last_sent,'')

    def test_limit_pauses_and_local_answers(self):
        self.api.stream=sse({'type':'response.failed','response':{'error':{'code':'subscription_sharing_usage_limit_exceeded'}}})
        text=self.ask();self.assertIn('Local words.',text);self.assertIn("ChatGPT did not answer: your plan's or this app's limit is reached.",text);self.assertIn('paused',self.plan.line())
        self.assertNotIn('ChatGPT',self.ask());self.assertEqual(len(self.api.sent()),1)
        self.now+=chatgpt.LIMIT_PAUSE;self.api.stream=GOOD;self.assertIn('Answered by ChatGPT',self.ask());self.assertEqual(self.plan.line(),'Using ChatGPT plan (GPT A)')

    def test_broken_stream_hands_over_to_the_local_model(self):
        self.api.stream=sse({'type':'response.output_text.delta','delta':'Half an ans'});heard=[]
        text=self.ask(cancel=threading.Event(),on_text=heard.append)
        self.assertNotIn('Half',text);self.assertIn('Local words.',text);self.assertEqual(''.join(heard),'Half an ans'+chatgpt.DROPPED+'Local words.')

    def test_refused_token_is_renewed_once(self):
        self.api.good=set();self.assertIn('Answered by ChatGPT',self.ask())
        self.api.fail[signin.API+'/responses']=(401,{});calls=len(self.api.calls);self.assertIn('Local words.',self.ask());self.assertEqual(len(self.api.calls)-calls,3);self.assertTrue(self.plan.stopped)

    def test_every_failure_keeps_an_answer(self):
        url=signin.API+'/responses'
        for failure in ((403,{'error':{'code':'subscription_sharing_user_not_eligible'}}),(400,{'error':{'code':'subscription_sharing_unsupported_capability','param':'model'}}),(302,{}),(503,{'detail':'x'}),
                        urllib.error.URLError('down'),TimeoutError(),ConnectionResetError()):
            with self.subTest(failure=failure):
                self.plan.resume();self.api.fail[url]=failure;self.assertIn('Local words.',self.ask());self.assertTrue(self.plan.paused)
        self.api.fail.clear()
        for stream in (b'',b'data: {bad\n\n',sse({'type':'response.completed'}),sse({'type':'response.incomplete'}),sse({'type':'error','code':'x'}),b'data: '+b'['*999+b'\n\n',b'\xff\n'):
            with self.subTest(stream=stream[:30]):self.plan.resume();self.api.stream=stream;self.assertIn('Local words.',self.ask())

    def test_cancel(self):
        cancel=threading.Event();self.assertEqual(self.ask(cancel=cancel,on_text=lambda _:cancel.set()),'Generation cancelled.');self.assertEqual(self.local,[]);self.assertFalse(self.plan.paused)

    def test_links_and_false_citations_are_still_checked(self):
        self.api.stream=sse({'type':'response.output_text.delta','delta':'See https://evil.example now [9].'},{'type':'response.completed'});text=self.ask()
        self.assertNotIn('evil.example',text);self.assertIn('[unverified reference]',text)


def says(text):return sse({'type':'response.output_text.delta','delta':text if isinstance(text,str) else json.dumps(text)},{'type':'response.completed','response':{}})


class Local:
    """The model on this PC, for understand.resolve."""
    performance=(4096,300,'30m');temperature=.7
    def __init__(self,reply=None):self.reply=reply or {'use':'answer'};self.asked=[]
    def chat(self,messages,*args):self.asked.append(messages);return json.dumps(self.reply)


class ReadingTests(Base):
    """ChatGPT works out what the player means: its own switch, few words sent, no more power than the local model."""
    def setUp(self):
        super().setUp();self.connect();self.kb=Knowledge(self.dir/'kb.sqlite3');source=self.dir/'records.json'
        from test_answer_check import DATA
        source.write_text(json.dumps(DATA));self.kb.ingest(source);self.plan.choose(understand=True)
    def found(self,text,previous='',reply='',local=None,profile=None,only=None,reader=None,**how):
        self.local=local or Local();self.reader=reader or self.plan.reader(private=False,**how)
        return understand.resolve(self.local,self.kb,text,profile or {'performance':'light'},previous,reply,available=16*1024**3,only=only,cloud=self.reader)

    def test_off_by_default_and_separate_from_answers(self):
        self.assertFalse(chatgpt.CHOICES['understand'])
        self.plan.choose(understand=False);self.assertIsNone(self.plan.reader(private=False));self.assertIsNotNone(self.plan.for_question(private=False))
        self.plan.choose(understand=True,enabled=False);self.assertIsNotNone(self.plan.reader(private=False));self.assertIsNone(self.plan.for_question(private=False));self.assertIn('works out what you mean',self.plan.line())
        self.assertIsNone(self.plan.reader(private=True));self.assertIsNone(self.plan.reader(private=False,control=True));self.plan.choose(spoken=False);self.assertIsNone(self.plan.reader(private=False,spoken=True))
        self.plan.sign_out();self.assertFalse(self.make().choices['understand'])

    def test_picks_a_lookup_and_says_what_was_sent(self):
        self.api.stream=says({'use':'refuel'});self.assertEqual(self.found('my tank is nearly dry','what is my balance','777,123 aUEC'),('where can I refuel',True));self.assertEqual(self.local.asked,[])
        body=self.api.sent()[0];self.assertEqual(set(body),{'model','instructions','input','store','stream'});self.assertEqual((body['store'],body['stream']),(False,True))
        self.assertNotIn('balance?',json.dumps(body['input']));self.assertNotIn('777',json.dumps(body));self.assertNotIn('what is my balance',json.dumps(body))      # nothing leans on it
        self.assertEqual(self.reader.note,'ChatGPT (GPT A) read your question on your plan. Sent: your question.');self.assertEqual(json.loads(self.plan.last_sent),body)

    def test_a_leaning_question_takes_the_one_before_but_not_an_answer_made_here(self):
        self.api.stream=says({'use':'answer','question':'is the Gladius fast?'})
        self.assertEqual(self.found('is it fast?','how much cargo does the Gladius hold','You have 777,123 aUEC.'),('is the Gladius fast?',False))
        sent=json.dumps(self.api.sent()[0]);self.assertIn('how much cargo does the Gladius hold',sent);self.assertNotIn('777',sent);self.assertIn('and the one before it',self.reader.note);self.assertEqual(self.local.asked,[])
        self.plan.earlier.append(('how much cargo does the Gladius hold','None at all.',self.now));self.found('is it fast?','how much cargo does the Gladius hold','None at all.');self.assertIn('None at all.',json.dumps(self.api.sent()[1]))
        self.plan.choose(spoken=False);self.found('is it fast?','how much cargo does the Gladius hold','',unspoken=False);self.assertNotIn('cargo does the Gladius',json.dumps(self.api.sent()[2]))      # it was spoken, and speech stays here

    def test_the_local_model_helps_when_something_was_kept_back(self):
        self.api.stream=says({'use':'answer'});local=Local({'use':'answer','question':'is the Gladius fast?'})
        self.assertEqual(self.found('is it fast?','which ship should I fly','The Gladius.',local),('is the Gladius fast?',False));self.assertEqual(len(local.asked),1)
        self.assertIsNone(self.found('my mood is nearly dry'));self.assertEqual(self.local.asked,[])      # nothing kept back: ChatGPT's word is enough

    def test_it_can_not_reach_an_action_or_a_saved_change(self):
        for reply in ({'use':'eject'},{'use':'answer','question':'eject'},{'use':'answer','question':'lower the landing gear'},{'use':'answer','question':'/profile-clear'},{'use':'price','details':{'item':'Polaris'}},{'use':'refuel','action':'self_destruct','details':{'place':'Pyro'}}):
            for text,before in (('is it still down there','lower the landing gear and eject'),('my tank is nearly dry','')):
                self.api.stream=says(reply)
                with self.subTest(reply=reply,text=text):self.assertIsNone(self.found(text,before))
        self.api.stream=says({'use':'refuel'});self.assertIsNone(self.found('my tank is nearly dry',only={'price'}));self.assertNotIn('- refuel:',self.api.sent()[-1]['instructions'])

    def test_private_offline_and_known_questions_send_nothing(self):
        self.api.stream=says({'use':'refuel'})
        for profile in ({'performance':'light','private':'on'},{'performance':'offline'}):self.found('my tank is nearly dry',profile=profile)
        for text in ('how fast is the Gladius','/ship Gladius'):self.assertIsNone(self.found(text))
        self.assertEqual(self.api.sent(),[]);self.assertEqual(self.reader.note,'')
        self.assertEqual(self.found('my tank is nearly dry',profile={'performance':'light','workload':'gameplay'}),('where can I refuel',True));self.assertEqual(self.local.asked,[])      # the graphics card stays free

    def test_every_failure_goes_to_the_local_model(self):
        url=signin.API+'/responses';local={'use':'refuel'}
        for failure in ((403,{}),(429,{}),(503,{}),urllib.error.URLError('down'),ConnectionResetError()):
            with self.subTest(failure=failure):
                self.plan.resume();self.api.fail[url]=failure;self.assertEqual(self.found('my tank is nearly dry',local=Local(local)),('where can I refuel',True));self.assertIn('could not work out',self.reader.note);self.assertTrue(self.plan.paused)
        self.api.fail.clear()
        for stream in (b'',b'data: {bad\n\n',says('no idea'),says('['*3000)):
            with self.subTest(stream=stream[:30]):self.plan.resume();self.api.stream=stream;self.assertEqual(self.found('my tank is nearly dry',local=Local(local)),('where can I refuel',True))

    def test_too_slow_rests_this_step_only(self):
        self.api.fail[signin.API+'/responses']=TimeoutError();self.found('my tank is nearly dry');self.assertEqual(len(self.local.asked),1);self.assertFalse(self.plan.paused);calls=len(self.api.calls)
        self.found('my tank is nearly dry');self.assertEqual(len(self.api.calls),calls);self.assertEqual(self.reader.note,'')
        self.now+=chatgpt.PICK_PAUSE;self.api.fail.clear();self.api.stream=says({'use':'refuel'});self.found('my tank is nearly dry');self.assertEqual(self.local.asked,[])

    def test_cancelled_asks_nobody(self):
        cancel=threading.Event();cancel.set();self.assertIsNone(self.found('my tank is nearly dry',cancel=cancel));self.assertEqual((self.api.sent(),self.local.asked),([],[]))

    def test_what_was_sent_shows_both_requests_of_one_question(self):
        self.api.stream=says({'use':'answer'});self.found('my mood is nearly dry');self.api.stream=GOOD
        self.plan.write('Rules.','my mood is nearly dry',[]);self.assertEqual(self.plan.last_sent.count('"instructions"'),2)
        self.plan.reader(private=False);self.plan.write('Rules.','and now',[]);self.assertEqual(self.plan.last_sent.count('"instructions"'),1)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WindowTests(Base):
    def wait(self,app,done):
        end=time.monotonic()+20
        while not done() and time.monotonic()<end:app.processEvents();time.sleep(0.01)
        self.assertTrue(done())

    def test_card_sign_in_ask_private_and_sign_out(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from sc_copilot.official_telemetry import Action
        app=QApplication.instance() or QApplication([])
        with patch.object(desktop,'DATA',self.dir),patch.object(Ollama,'_chat',side_effect=OSError):
            w=desktop.Window()
            try:
                card=w.chatgpt;self.assertFalse(card.switches['enabled'].isEnabled());self.assertTrue(card.line.isHidden());self.assertIn('Not signed in',card.status.text())
                card.plan=self.plan;card.opened.disconnect();card.opened.connect(self.browser())
                with patch.object(card,'welcome') as welcome:card.sign_in.click();self.wait(app,lambda:card.job is None);welcome.assert_called_once()
                self.assertTrue(card.switches['enabled'].isChecked());self.assertEqual(card.model.count(),2);self.assertIn('Using ChatGPT plan (GPT A)',card.line.text());self.assertFalse(card.line.isHidden())
                email=self.plan.session.email;self.assertTrue(email);self.assertIn(email,card.status.text())
                w.everyday.hide.setChecked(True);self.assertNotIn(email,card.status.text());w.everyday.hide.setChecked(False);self.assertIn(email,card.status.text())
                from sc_copilot.theme import COLORS,DARK,LIGHT
                w.change_colours('lilac','light');self.assertIn(LIGHT['accent'],card.line.text());w.change_colours('lilac','dark');self.assertEqual(COLORS['accent'],DARK['accent'])
                card.model.setCurrentIndex(1);card.pick_model(1);self.assertEqual(self.make().choices['model'],'gpt-b')
                w.question.setText('what does the Test Beacon do');w.ask_now();self.wait(app,lambda:w.worker is None)
                self.assertIn('Answered by ChatGPT (GPT B)',w.output.toPlainText());self.assertEqual(self.api.sent()[0]['model'],'gpt-b');self.assertTrue(card.show_sent.isEnabled())
                self.assertFalse(card.switches['understand'].isChecked());card.switches['understand'].click();self.assertTrue(self.make().choices['understand'])
                self.api.stream=says({'use':'refuel'});w.question.setText('my tank is nearly dry');w.ask_now();self.wait(app,lambda:w.worker is None)
                self.assertIn('read your question on your plan. Sent: your question.\nUnderstood as: where can I refuel',w.output.toPlainText());self.assertEqual(len(self.api.sent()),2)
                w.work_out_voice("I'm almost out of gas, anywhere to top up?");self.wait(app,lambda:w.worker is None);self.assertEqual(len(self.api.sent()),2)      # overheard talk stays here
                with patch('sc_copilot.official_telemetry.trigger') as trigger:
                    w.action_catalog=(Action('v_self_destruct','vehicle',False),);self.api.stream=says({'use':'v_self_destruct'});w.question.setText('my tank is nearly dry');w.ask_now();self.wait(app,lambda:w.worker is None)
                    trigger.assert_not_called();self.assertIsNone(w.action_gate.pending);self.assertGreater(len(self.api.sent()),2);self.assertNotIn('self_destruct',json.dumps(self.api.sent()));w.action_catalog=()
                self.api.calls.clear();self.api.stream=GOOD;w.question.setText('what does the Test Beacon do');w.ask_now();self.wait(app,lambda:w.worker is None)
                w.private_conversation.setChecked(True);self.assertIn('Private mode',card.line.text());self.assertEqual(self.plan.last_sent,'')
                w.question.setText('what does the Test Beacon do');w.ask_now();self.wait(app,lambda:w.worker is None);self.assertEqual(len(self.api.sent()),1)
                w.private_conversation.setChecked(False);card.sign_out.click();self.wait(app,lambda:card.job is None);self.assertFalse(card.switches['enabled'].isChecked());self.assertTrue(card.line.isHidden())
            finally:w.close();app.processEvents()


if __name__=='__main__':unittest.main()
