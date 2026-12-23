"""Sign in with ChatGPT, so Nexus may use the player's own Plus or Pro plan (owner request 2026-12-22).

OpenAI's documented flow for open-source apps that run on the user's PC, and nothing else:
https://developers.openai.com/siwc/token-sharing-open-source
The system browser opens OpenAI's own page; Nexus never sees a password. OpenAI issues a client ID on the first sign-in, so there
is no app secret or API key. The answer comes back to a listener on 127.0.0.1 that exists only while a sign-in is open, takes one
path and is checked with state, PKCE and a signed ID token.

Kept in one file, encrypted for this Windows user (passphrase_store.protect): the host ID, issued client IDs and the tokens.
Nothing here is logged, and errors carry fixed words only, never a response body, URL or token.
"""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from .core import NoRedirect,strict_small_json
from .release import VERSION

ISSUER='https://auth.openai.com'
AUTHORIZE=ISSUER+'/api/accounts/authorize'
TOKEN=ISSUER+'/api/accounts/oauth/token'
REVOKE=ISSUER+'/api/accounts/oauth/revoke'
JWKS=ISSUER+'/.well-known/jwks.json'
API='https://api.openai.com/v1'
REGISTER='dynamic_agent_client'       # OpenAI's entry point for a first sign-in; never saved or used for a token
PLAN_SCOPE='chatgpt.tokens.use.direct'   # without it the player is only identified, and the plan may not be used
SCOPES='openid profile email offline_access resource.invoke '+PLAN_SCOPE
APP_NAME='Nexus'
LOOPBACK='127.0.0.1'
CALLBACK='/auth/callback'
WAIT=300                              # seconds the sign-in page may stay open
EARLY=120                             # renew this long before the hourly token ends
MAX_REPLY=256*1024
MAX_FILE=256*1024
MAX_ACCOUNTS=8
FORMAT='nexus-chatgpt-signin-1'
DEAD=frozenset(('invalid_grant','invalid_refresh_token','token_expired','refresh_token_expired','refresh_token_invalidated','refresh_token_reused'))


class SignInError(Exception):
    """A sign-in or renewal that did not work. The text is for the player."""


class SignedOut(SignInError):
    """There is no usable sign-in; only the player can make a new one."""


class Offline(SignInError):
    """OpenAI could not be reached or is busy. The sign-in is kept."""


AGENT='Nexus/'+VERSION         # the default "Python-urllib" is turned away by many bot filters


def _open(request,timeout=30):
    # The PC's proxy settings and certificate checks apply; a redirect is an error, so a token never follows one to another host.
    if not request.has_header('User-agent'):request.add_header('User-Agent',AGENT)
    return urllib.request.build_opener(NoRedirect()).open(request,timeout=timeout)


def error_code(exc):
    """The short code in an HTTPError's JSON body, or ''."""
    try:body=strict_small_json(exc.read(65536).decode('utf-8'))
    except (OSError,ValueError,RecursionError,AttributeError):return ''
    found=body.get('error') if isinstance(body,dict) else None
    code=found.get('code') if isinstance(found,dict) else found
    return code[:80] if isinstance(code,str) else ''


def _json(response):
    raw=response.read(MAX_REPLY+1)
    if len(raw)>MAX_REPLY:raise ValueError('Reply too large')
    data=strict_small_json(raw.decode('utf-8'))
    if not isinstance(data,dict):raise ValueError('Unexpected reply')
    return data


def _b64(raw):return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def _unb64(text):
    if not isinstance(text,str) or not text.isascii() or len(text)>MAX_REPLY:raise ValueError('Invalid encoding')
    return base64.b64decode(text+'='*(-len(text)%4),altchars=b'-_',validate=True)


SHA256_INFO=bytes.fromhex('3031300d060960864801650304020105000420')


def rs256(signed,signature,key):
    """RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017, 8.2.2): build the only valid padded block and compare all of it."""
    n=int.from_bytes(_unb64(key.get('n')),'big');e=int.from_bytes(_unb64(key.get('e')),'big');size=(n.bit_length()+7)//8
    if not 2048<=n.bit_length()<=8192 or not 3<=e<2**32 or not e&1 or len(signature)!=size:return False
    number=int.from_bytes(signature,'big')
    if number>=n:return False
    tail=SHA256_INFO+hashlib.sha256(signed).digest()
    expected=b'\x00\x01'+b'\xff'*(size-len(tail)-3)+b'\x00'+tail
    return hmac.compare_digest(pow(number,e,n).to_bytes(size,'big'),expected)


def verify_id_token(token,keys,*,client_id,nonce,now):
    """The claims of a genuine ID token for this client and this attempt. Raises ValueError otherwise."""
    if not isinstance(token,str) or len(token)>32768 or token.count('.')!=2:raise ValueError('Malformed ID token')
    head,body,signature=token.split('.')
    header=strict_small_json(_unb64(head).decode('utf-8'));claims=strict_small_json(_unb64(body).decode('utf-8'))
    if not isinstance(header,dict) or not isinstance(claims,dict) or header.get('alg')!='RS256' or 'crit' in header:raise ValueError('Unexpected ID token')
    listed=keys.get('keys') if isinstance(keys,dict) else None
    matching=[k for k in (listed if isinstance(listed,list) else [])[:32] if isinstance(k,dict) and k.get('kty')=='RSA' and k.get('kid')==header.get('kid') and k.get('use','sig')=='sig']
    if len(matching)!=1 or not rs256((head+'.'+body).encode('ascii'),_unb64(signature),matching[0]):raise ValueError('ID token signature')
    audience=claims.get('aud');audience=[audience] if isinstance(audience,str) else audience
    if claims.get('iss')!=ISSUER or audience!=[client_id]:raise ValueError('ID token issuer or audience')
    ends=claims.get('exp')
    if type(ends) not in (int,float) or ends<=now-60:raise ValueError('ID token expired')
    if not isinstance(claims.get('nonce'),str) or not hmac.compare_digest(claims['nonce'].encode(),nonce.encode()):raise ValueError('ID token nonce')
    if not isinstance(claims.get('sub'),str) or not 0<len(claims['sub'])<=512:raise ValueError('ID token subject')
    return claims


PAGE=('<!doctype html><html lang="en"><meta charset="utf-8"><title>Nexus</title><body style="background:#202024;color:#e6e4ec;font:18px sans-serif;'
      'padding:12vh 8vw"><h1 style="font-weight:600">{}</h1><p>{}</p></body></html>')


class _Listener(ThreadingHTTPServer):
    daemon_threads=True;block_on_close=False
    allow_reuse_address=False      # on Windows, reuse would let another program share the port
    timeout=0.25
    def server_bind(self):         # HTTPServer looks up the machine's name here, which can take seconds
        TCPServer.server_bind(self);self.server_name,self.server_port=LOOPBACK,self.server_address[1]
    def handle_error(self,request,client_address):pass      # never print a request


class _Callback(BaseHTTPRequestHandler):
    timeout=5                      # a browser may open a spare connection and say nothing
    def log_message(self,*args):pass
    def page(self,code,title,text):
        raw=PAGE.format(title,text).encode('utf-8')
        self.send_response(code);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(raw)))
        for name,value in (('Cache-Control','no-store'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'"),('Connection','close')):self.send_header(name,value)
        self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        where=urllib.parse.urlsplit(self.path)
        if where.path!=CALLBACK or self.headers.get('Host')!=f'{LOOPBACK}:{self.server.server_port}':return self.page(404,'Not found','')
        try:fields=urllib.parse.parse_qs(where.query,max_num_fields=20)
        except ValueError:return self.page(400,'Not accepted','')
        state=fields.get('state',[''])
        # Anything without this attempt's state did not come from the page Nexus opened: ignore it and keep waiting.
        if len(state)!=1 or not hmac.compare_digest(state[0].encode('utf-8','replace'),self.server.state.encode()):return self.page(400,'Not accepted','This link does not belong to an open sign-in.')
        if any(len(v)!=1 for v in fields.values()):return self.page(400,'Not accepted','')
        with self.server.guard:
            if self.server.result is None:self.server.result={k:v[0] for k,v in fields.items()}
        if 'code' in fields:self.page(200,'Back to Nexus','Nexus is finishing the sign-in. You can close this tab.')
        else:self.page(200,'Sign-in stopped','Nothing was connected. You can close this tab.')


def wait_for_browser(state,build_url,open_browser,cancel,wait=WAIT,clock=time.monotonic):
    """Open the sign-in page and return (callback fields, redirect address). The listener is gone when this returns."""
    try:server=_Listener((LOOPBACK,0),_Callback)
    except OSError as exc:raise SignInError('Windows did not let Nexus wait for the sign-in page. Try again.') from exc
    server.state=state;server.result=None;server.guard=threading.Lock()
    try:
        redirect=f'http://{LOOPBACK}:{server.server_port}{CALLBACK}'
        if open_browser(build_url(redirect)) is False:raise SignInError('Your web browser did not open. Set a default browser in Windows, then try again.')
        end=clock()+wait
        while server.result is None:
            if cancel.is_set():raise SignInError('Sign-in cancelled.')
            if clock()>=end:raise SignInError('The sign-in page was open for five minutes without an answer. Try again.')
            server.handle_request()
        return server.result,redirect
    finally:server.server_close()


class Session:
    """The saved sign-in. One lock around everything that changes it, because each renewal replaces the refresh token."""
    def __init__(self,folder,*,open_url=_open,clock=time.time,protect=None,unprotect=None):
        from . import passphrase_store
        self.path=Path(folder)/'chatgpt-signin.json';self.open=open_url;self.clock=clock
        self.protect=protect or passphrase_store.protect;self.unprotect=unprotect or passphrase_store.unprotect
        self.lock=threading.RLock();self.record=self._load();self.unsaved=False

    # The encrypted file
    def _load(self):
        empty={'host':'','accounts':{},'active':'','tokens':{}}
        try:
            from .safe_store import read
            blob=read(self.path,limit=MAX_FILE).get('blob')
            data=strict_small_json(self.unprotect(base64.b64decode(blob,validate=True)).decode('utf-8')) if isinstance(blob,str) else None
        except (OSError,ValueError,RecursionError):return empty     # another Windows user's or damaged file: signed out
        if not isinstance(data,dict) or not isinstance(data.get('accounts'),dict) or not isinstance(data.get('tokens'),dict):return empty
        accounts={k:{'sub':str(v.get('sub',''))[:512],'email':str(v.get('email',''))[:320]} for k,v in list(data['accounts'].items())[:MAX_ACCOUNTS] if isinstance(v,dict)}
        tokens=data['tokens'];active=data.get('active') if data.get('active') in accounts else ''
        good=active and all(isinstance(tokens.get(k),str) and tokens[k] for k in ('access','refresh')) and type(tokens.get('expires')) in (int,float)
        return {'host':data['host'] if isinstance(data.get('host'),str) else '','accounts':accounts,'active':active,'tokens':dict(tokens) if good else {}}

    def _save(self):
        from .safe_store import write
        blob=base64.b64encode(self.protect(json.dumps(self.record).encode('utf-8'))).decode('ascii')
        write(self.path,json.dumps({'format':FORMAT,'blob':blob}),format=FORMAT,limit=MAX_FILE)

    @property
    def signed_in(self):return bool(self.record['tokens'])
    @property
    def email(self):return self.record['accounts'].get(self.record['active'],{}).get('email','') if self.signed_in else ''

    # Requests to OpenAI's sign-in service
    def _post(self,url,fields):
        request=urllib.request.Request(url,data=urllib.parse.urlencode(fields).encode('ascii'),headers={'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'})
        with self.open(request,timeout=30) as response:
            return _json(response) if url==TOKEN else {}

    def _tokens(self,data,old_refresh=''):
        access=data.get('access_token');refresh=data.get('refresh_token') or old_refresh;lasts=data.get('expires_in')
        if not isinstance(access,str) or not access.isascii() or not access.isprintable() or not 0<len(access)<=32768:raise ValueError('No access token')
        if not isinstance(refresh,str) or not refresh.isascii() or not refresh.isprintable() or not 0<len(refresh)<=32768:raise ValueError('No refresh token')
        if str(data.get('token_type','Bearer')).casefold()!='bearer':raise ValueError('Unexpected token type')
        lasts=lasts if type(lasts) in (int,float) and 0<lasts<=86400 else 3600
        return {'access':access,'refresh':refresh,'expires':self.clock()+lasts}

    def sign_in(self,open_browser,cancel=None,*,new_account=False):
        """Runs on a worker thread. The old sign-in stays until the new one has passed every check. Returns the e-mail address."""
        cancel=cancel or threading.Event()
        if not self.record['host']:
            with self.lock:
                self.record['host']='urn:uuid:'+str(uuid.uuid4())      # random, kept: it names this PC without describing it
                try:self._save()
                except OSError as exc:
                    self.record['host']='';raise SignInError('Windows could not store the sign-in safely, so nothing was started. This needs Nexus on Windows.') from exc
        known=self.record['accounts'];client='' if new_account else self.record['active'] or next(iter(known),'')
        state,nonce,verifier=(secrets.token_urlsafe(n) for n in (32,32,64))
        def address(redirect):
            fields={'client_id':client or REGISTER,'ext_agent_host_id':self.record['host'],'response_type':'code','redirect_uri':redirect,'scope':SCOPES,'resource':API,
                    'state':state,'nonce':nonce,'code_challenge_method':'S256','code_challenge':_b64(hashlib.sha256(verifier.encode('ascii')).digest())}
            if not client:fields['agent_name_hint']=APP_NAME
            return AUTHORIZE+'?'+urllib.parse.urlencode(fields)
        back,redirect=wait_for_browser(state,address,open_browser,cancel)
        if back.get('error'):raise SignInError('You did not allow it, so nothing was connected.' if back['error']=='access_denied' else 'OpenAI stopped the sign-in. Try again later.')
        issued=back.get('client_id') or client
        if client and issued!=client:raise SignInError('That answer was for a different sign-in. Nothing was changed.')
        if not back.get('code') or not issued or issued==REGISTER or len(issued)>200 or not issued.isascii() or not issued.isprintable():raise SignInError('OpenAI did not finish the sign-in. Try again.')
        try:
            data=self._post(TOKEN,{'grant_type':'authorization_code','client_id':issued,'code':back['code'],'code_verifier':verifier,'redirect_uri':redirect,'resource':API})
            with self.open(urllib.request.Request(JWKS,headers={'Accept':'application/json'}),timeout=30) as response:keys=_json(response)
            claims=verify_id_token(data.get('id_token'),keys,client_id=issued,nonce=nonce,now=self.clock());tokens=self._tokens(data)
        except urllib.error.HTTPError as exc:exc.close();raise SignInError('OpenAI did not accept the sign-in. Try again.') from None
        except OSError:raise Offline('OpenAI could not be reached. Check the internet connection and try again.') from None
        except (ValueError,TypeError,RecursionError):raise SignInError('The answer from OpenAI did not pass the safety checks, so nothing was connected.') from None
        if client and known[client]['sub']!=claims['sub']:raise SignInError('That is a different ChatGPT account. Use "Use a different account" for it.')
        # OAuth lets the reply leave the scope out when everything asked for was granted (RFC 6749, 5.1).
        if data.get('scope') is not None and PLAN_SCOPE not in str(data['scope']).split():raise SignInError('You signed in, but using your plan was not allowed. Sign in again and allow it.')
        email=claims.get('email') if isinstance(claims.get('email'),str) else ''
        with self.lock:
            if cancel.is_set():raise SignInError('Sign-in cancelled.')
            before=self.record;accounts={k:v for k,v in before['accounts'].items() if k!=issued}
            while len(accounts)>=MAX_ACCOUNTS:accounts.pop(next(iter(accounts)))
            accounts[issued]={'sub':claims['sub'],'email':email[:320]}
            self.record={'host':before['host'],'accounts':accounts,'active':issued,'tokens':tokens}
            try:self._save()
            except OSError as exc:self.record=before;raise SignInError('The sign-in could not be saved on this PC. Try again.') from exc
            self.unsaved=False
        return email

    def token(self,renew=False,used=''):
        """An access token that is still good. renew: OpenAI refused `used`, so get another one unless that already happened."""
        with self.lock:
            tokens=self.record['tokens']
            if not tokens:raise SignedOut('You are signed out of ChatGPT.')
            if tokens['expires']-EARLY>self.clock() and not (renew and tokens['access']==used):return tokens['access']
            try:
                data=self._post(TOKEN,{'grant_type':'refresh_token','client_id':self.record['active'],'refresh_token':tokens['refresh'],'resource':API})
                fresh=self._tokens(data,tokens['refresh'])
            except urllib.error.HTTPError as exc:
                code=error_code(exc);exc.close()
                if code not in DEAD:raise Offline('OpenAI could not renew your sign-in just now.') from None
                self.record={**self.record,'tokens':{}}
                try:self._save()
                except OSError:self.unsaved=True
                raise SignedOut('Your ChatGPT sign-in has ended. Sign in again in Settings > Local AI.') from None
            except (OSError,ValueError,TypeError,RecursionError):raise Offline('OpenAI could not renew your sign-in just now.') from None
            self.record={**self.record,'tokens':fresh}
            try:self._save();self.unsaved=False
            except OSError:self.unsaved=True      # still good until Nexus closes
            return fresh['access']

    def sign_out(self):
        """Forget the tokens here, after asking OpenAI to cancel them. False when OpenAI could not confirm that."""
        with self.lock:
            tokens=self.record['tokens'];confirmed=True
            if tokens:
                try:self._post(REVOKE,{'token':tokens['refresh'],'token_type_hint':'refresh_token','client_id':self.record['active']})
                except urllib.error.HTTPError as exc:exc.close();confirmed=False
                except (OSError,ValueError):confirmed=False
            # The client ID and host ID stay: OpenAI wants the same ones at the next sign-in, and they open nothing by themselves.
            self.record={**self.record,'tokens':{}}
            try:self._save()
            except OSError:
                # The tokens must not stay behind in a file that can't be rewritten.
                try:self.path.unlink(missing_ok=True)
                except OSError:raise SignInError('Signed out for now, but the saved sign-in is in use by another program. Close it and sign out again.') from None
            return confirmed
