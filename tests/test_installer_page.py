"""Handing an installer to the public page and publishing it there, against a stand-in for GitHub's command line tool. Nothing goes online."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sc_copilot import self_update

ROOT=Path(__file__).resolve().parents[1]
VERSION='99.1.0';NAME=f'Nexus-Setup-{VERSION}.exe';BODY=b'x'*(1024*1024+5);SHA=hashlib.sha256(BODY).hexdigest()
FAKE='''#!%s
import hashlib,json,os,subprocess,sys
from pathlib import Path
home=Path(os.environ['FAKE_HOME']);book=home/'state.json';state=json.loads(book.read_text());me=os.environ['FAKE_USER'];args=sys.argv[1:]
def end(value=None,jq=None):
    book.write_text(json.dumps(state))
    if value is None:sys.exit(0)
    sys.exit(subprocess.run(['jq','-r',jq or '.'],input=json.dumps(value).encode()).returncode)
def missing():print('HTTP 404',file=sys.stderr);sys.exit(1)
if args[:2]==['release','upload']:
    rel=next(r for r in state['releases'] if r['tag_name']==args[2])
    for name in args[3:args.index('--repo')]:
        body=Path(name).read_bytes();state['next']+=1;(home/str(state['next'])).write_bytes(body)
        rel['assets'].append({'id':state['next'],'name':Path(name).name,'state':'uploaded','size':len(body),'digest':'sha256:'+hashlib.sha256(body).hexdigest(),'uploader':{'login':me}})
    end()
method=jq=path=None;fields={};it=iter(args[1:])
for a in it:
    if a=='-X':method=next(it)
    elif a=='--jq':jq=next(it)
    elif a=='-H':next(it)
    elif a in('-f','-F'):
        key,value=next(it).split('=',1)
        if a=='-F':value=Path(value[1:]).read_text() if value[0]=='@' else {'true':True,'false':False}.get(value,value)
        fields[key]=value
    elif a!='--paginate':path=a
method=method or ('POST' if fields else 'GET');rest=path.split('/',3)[3].split('?')[0] if path.count('/')>2 else '';releases=state['releases']
state['calls'].append([method,rest,fields])
if rest=='':end({'default_branch':'main'},jq)
if rest.startswith('git/matching-refs'):end([],jq)
if rest.endswith('/dispatches'):end()
if rest=='releases' and method=='GET':end(releases,jq)
if rest=='releases':
    state['next']+=1;releases.append({'id':state['next'],'author':{'login':me},'assets':[],'html_url':'page',**fields});end(releases[-1],jq)
if rest.startswith('releases/assets/'):sys.stdout.buffer.write((home/rest.split('/')[-1]).read_bytes());sys.exit(0)
if rest.startswith('releases/tags/'):
    if state.get('published'):end(state['published'],jq)
    missing()
rel=next((r for r in releases if str(r['id'])==rest.split('/')[1]),None)
if rel is None:missing()
if method=='DELETE':releases.remove(rel);end()
rel.update(fields);end(rel,jq)
''' % sys.executable


@unittest.skipIf(os.name=='nt','n/a on this platform: these scripts run on Linux only')
class PageTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which('jq'):self.skipTest('jq is not installed')
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.home=Path(temp.name);fake=self.home/'bin'/'gh';fake.parent.mkdir();fake.write_text(FAKE);fake.chmod(0o755)
        self.build=self.home/'build';self.build.mkdir();(self.build/NAME).write_bytes(BODY);(self.build/'RELEASE-NOTES.md').write_text('New things\n')
        (self.build/'build-info.json').write_text(json.dumps({'version':VERSION,'commit':'c'}));(self.build/'SHA256SUMS.txt').write_text(f'{SHA}  {NAME}\r\n');self.save(releases=[],next=100,calls=[])

    def save(self,**state):(self.home/'state.json').write_text(json.dumps(state))
    def state(self):return json.loads((self.home/'state.json').read_text())
    def run_script(self,script,*args,user='owner',**env):
        return subprocess.run(['bash',str(ROOT/script),*map(str,args)],capture_output=True,text=True,timeout=60,env={**os.environ,'PATH':f"{self.home/'bin'}:{os.environ['PATH']}",
            'FAKE_HOME':str(self.home),'FAKE_USER':user,'GITHUB_REPOSITORY':'owner/page','GITHUB_REPOSITORY_OWNER':'owner','GITHUB_SHA':'c','HANDOVER_PAUSE':'0',**env})

    def hand_over(self,published=True):
        state=self.state();state['published']={'assets':[{'name':NAME,'digest':'sha256:'+SHA}]} if published else None;self.save(**state)
        return self.run_script('scripts/publish-release.sh',self.build,RELEASE_REPOSITORY='owner/page')
    def inputs(self):
        sent=[c for c in self.state()['calls'] if c[1].endswith('publish.yml/dispatches')];self.assertEqual(len(sent),1);fields=sent[0][2];self.assertEqual(fields['ref'],'main')
        return {'RELEASE_ID':fields['inputs[release_id]'],'VERSION':fields['inputs[version]'],'SHA256':fields['inputs[sha256]']}
    def publish(self,**changes):return self.run_script('public-page/publish.sh',user='github-actions[bot]',**{**self.inputs(),**changes})

    def test_from_the_build_to_an_installer_that_nexus_accepts(self):
        done=self.hand_over();self.assertEqual(done.returncode,0,done.stdout+done.stderr);draft=self.state()['releases'][0];self.assertTrue(draft['draft'])
        done=self.publish();self.assertEqual(done.returncode,0,done.stdout+done.stderr);found=self.state()['releases'];self.assertEqual([r['tag_name'] for r in found],['v'+VERSION])
        self.assertEqual(found[0]['make_latest'],'true');self.assertIn('New things',found[0]['body']);self.assertEqual(self_update.offer(found[0],'0.9.78'),self_update.Offer(VERSION,len(BODY),SHA))
        with self.assertRaisesRegex(ValueError,'own build'):self_update.offer({**draft,'draft':False,'tag_name':'v'+VERSION},'0.9.78')      # why the page uploads it again

    def test_an_older_version_never_becomes_the_newest(self):
        self.save(releases=[{'id':1,'tag_name':'v99.10.0','draft':False,'assets':[]}],next=100,calls=[]);self.hand_over();done=self.publish()
        self.assertEqual(done.returncode,0,done.stdout+done.stderr);self.assertEqual(self.state()['releases'][-1]['make_latest'],'false')

    def test_a_version_that_is_there_is_left_alone(self):
        old={'id':1,'tag_name':'v'+VERSION,'draft':False,'assets':[]};self.save(releases=[old],next=100,calls=[]);done=self.hand_over();self.assertEqual(done.returncode,0);self.assertIn('already exists',done.stdout)
        self.assertEqual(self.state()['releases'],[old]);self.assertEqual([c for c in self.state()['calls'] if c[0]!='GET'],[])

    def test_the_page_refuses_anything_but_the_announced_file(self):
        self.hand_over();good=self.state()
        for change in ({'SHA256':'0'*64},{'VERSION':'99.2.0'},{'VERSION':'1;id'},{'RELEASE_ID':'1/../2'},{'RELEASE_ID':'7'}):
            with self.subTest(change):self.assertNotEqual(self.publish(**change).returncode,0);self.assertEqual(self.state()['releases'],good['releases'])
        for part,value in (('uploader',{'login':'stranger'}),('state','starter'),('size',5)):
            with self.subTest(part):
                bad=json.loads(json.dumps(good));bad['releases'][0]['assets'][0][part]=value;self.save(**bad)
                self.assertNotEqual(self.publish().returncode,0);self.assertEqual(self.state()['releases'],bad['releases'])

    def test_a_file_swapped_on_the_way_is_not_published(self):
        self.hand_over();state=self.state();(self.home/str(state['releases'][0]['assets'][0]['id'])).write_bytes(BODY[:-1]+b'!')
        self.assertNotEqual(self.publish().returncode,0);self.assertEqual(self.state()['releases'],state['releases'])

    def test_a_page_that_never_publishes_fails_the_build(self):
        done=self.hand_over(published=False);self.assertEqual(done.returncode,1);self.assertIn('did not appear',done.stdout)

    def test_a_failed_check_after_the_upload_removes_the_new_draft(self):
        self.hand_over();before=self.state()['releases'];done=self.run_script('public-page/publish.sh',user='owner',**self.inputs())
        self.assertNotEqual(done.returncode,0);self.assertIn('robot',done.stdout);self.assertEqual(self.state()['releases'],before)

    def test_only_a_person_or_the_build_can_start_it(self):
        text=(ROOT/'public-page/.github/workflows/publish.yml').read_text(encoding='utf-8');self.assertIn('workflow_dispatch:',text)
        for trigger in ('pull_request:','pull_request_target:','push:','issues:'):self.assertNotIn(trigger,text)
        self.assertNotIn('inputs.',text.split('run: bash')[1]);self.assertEqual(text.count('contents: write'),1)


if __name__=='__main__':unittest.main()
