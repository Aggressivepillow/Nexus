"""Retry only transient failures of existing public GET requests."""
import errno
import threading
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError,URLError

class RateLimited(OSError):
    """Provider requires a later attempt; do not continue this batch."""

TRANSIENT={errno.ECONNRESET,errno.ECONNABORTED,errno.ETIMEDOUT,errno.ECONNREFUSED}

# Requests to the Star Citizen Wiki API start at least PACE seconds apart across every thread of this process, so
# parallel knowledge downloads stay at or under 10 requests a second however fast pages (or cached 304s) come back.
PACE=0.1
PACED_HOSTS=('https://api.star-citizen.wiki/',)
_pace_lock=threading.Lock()
_next_start=[0.0]

def pace(request,*,sleep=time.sleep,clock=time.monotonic):
    if not getattr(request,'full_url','').startswith(PACED_HOSTS):return 0.0
    with _pace_lock:
        now=clock();start=max(now,_next_start[0]);_next_start[0]=start+PACE
    wait=start-now
    if wait>0:sleep(wait)
    return wait

def delay(header,default,now):
    if header is None:return default
    if not isinstance(header,str) or len(header)>128:return None
    value=header.strip()
    if value.isascii() and value.isdigit():
        if len(value)>8:return None
        return max(default,int(value))
    try:
        stamp=parsedate_to_datetime(value)
        if stamp.tzinfo is None:stamp=stamp.replace(tzinfo=timezone.utc)
        return max(default,stamp.timestamp()-now)
    except (TypeError,ValueError,OverflowError,OSError):return None

class RetryBudget:
    def __init__(self,*,sleep=None,clock=None):
        self.remaining=3
        self.sleep=sleep or time.sleep
        self.clock=clock or time.time
    def read(self,opener,request,*,timeout,limit):
        from .refresh_coordination import check,defer
        from .wiki_cache import prepare,store,reuse
        request,entry=prepare(request,limit)
        retries=0
        while True:
            check(request,self.clock())
            pace(request)
            try:
                with opener.open(request,timeout=timeout) as response:
                    if getattr(response,'status',None)==304:
                        if entry is None or entry[2] is None:raise ValueError('Unexpected unchanged response.')
                        return reuse(entry)
                    headers=getattr(response,'headers',None)
                    raw=response.read(limit+1)
                if len(raw)>limit:raise ValueError('Provider response exceeds size limit.')
                store(entry,headers,raw)
                return raw
            except HTTPError as exc:
                code=exc.code
                if code==304 and entry is not None and entry[2] is not None:
                    exc.close()
                    return reuse(entry)
                if code not in (429,502,503,504):raise
                header=exc.headers.get('Retry-After') if exc.headers else None
                exc.close()
                wait=delay(header,2**retries,self.clock())
                if wait is None or wait>15 or retries>=2 or not self.remaining:
                    if code==429 or header is not None:
                        defer(request,wait if header is not None else None,self.clock())
                        raise RateLimited('Provider rate limit or retry window; defer acquisition.') from exc
                    raise
            except (URLError,TimeoutError,ConnectionError) as exc:
                reason=exc.reason if isinstance(exc,URLError) else exc
                if not isinstance(reason,TimeoutError) and not (isinstance(reason,OSError) and reason.errno in TRANSIENT):
                    raise
                if retries>=2 or not self.remaining:raise
                wait=2**retries
            self.remaining-=1
            retries+=1
            self.sleep(wait)
