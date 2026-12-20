"""Ship comms effect for the Kokoro voice: band-limited, lightly driven audio with a squelch click at each end.

Pure numpy, applied per sentence on the synthesis thread so it adds no wait before the first words. Filtering is done
in the frequency domain with a smooth (Butterworth-shaped) response, so there is no filter state to carry between
sentences. Noise is seeded per call, so the same sentence always sounds the same and tests are deterministic.
"""
EFFECTS={'off':'Off (clean voice)','helmet':'Helmet mic (light)','ship':'Ship comms','radio':'Long-range radio (heavy)','datalink':'Datalink (digital, crunchy)'}
DEFAULT_EFFECT='ship'      # owner liked the ship comms idea, 2026-12-20
# low/high: band edges in Hz; order: steepness; presence: dB boost near 2 kHz; drive: tanh saturation;
# hiss: noise level under speech; echo: (delay ms, gain) of one early reflection; squelch: click+noise burst at the ends.
PRESETS={'helmet':dict(low=110,high=7600,order=2,presence=1.5,drive=1.3,hiss=0.0012,echo=(6,0.12),squelch=0.0),
         'ship':dict(low=260,high=4600,order=2,presence=3.5,drive=2.2,hiss=0.0035,echo=(0,0.0),squelch=0.6),
         'radio':dict(low=380,high=3000,order=3,presence=5.0,drive=4.0,hiss=0.008,echo=(0,0.0),squelch=1.0),
         'datalink':dict(low=180,high=6500,order=2,presence=2.5,drive=1.8,hiss=0.0015,echo=(11,0.18),squelch=0.5,crush=(3,48))}
# crush: (hold every Nth sample, quantise to this many levels per half-wave) for a digital, low-bit texture.
PEAK=0.89


def _shape(n,rate,p):
    """Magnitude response for an rfft of length n: band-pass plus a broad presence bump."""
    import numpy as np
    f=np.fft.rfftfreq(n,1/rate);f[0]=1e-3
    order=2*p['order']
    gain=1/np.sqrt(1+(p['low']/f)**order)/np.sqrt(1+(f/p['high'])**order)
    if p['presence']:gain*=1+(10**(p['presence']/20)-1)*np.exp(-0.5*(np.log2(f/2000)/0.8)**2)
    return gain


def _filter(x,rate,p):
    import numpy as np
    pad=int(rate*0.02);n=len(x)+2*pad
    spectrum=np.fft.rfft(np.pad(x,pad),n)*_shape(n,rate,p)
    return np.fft.irfft(spectrum,n)[pad:pad+len(x)]


def apply(samples,effect='ship',rate=24000,seed=0):
    """float32 mono in, float32 mono out, same length. 'off' or an unknown effect returns the input unchanged."""
    import numpy as np
    p=PRESETS.get(effect)
    x=np.asarray(samples,dtype=np.float32)
    if p is None or len(x)==0:return x
    peak=float(np.max(np.abs(x))) or 1.0
    y=x.astype(np.float64)
    delay,gain=p['echo']
    if gain and delay:
        d=int(rate*delay/1000);y=y+gain*np.concatenate((np.zeros(d),y[:-d] if d<len(y) else np.zeros(0)))[:len(y)]
    y=_filter(y,rate,p)
    y=np.tanh(p['drive']*y/max(float(np.max(np.abs(y))),1e-9))/np.tanh(p['drive'])
    if p.get('crush'):
        hold,levels=p['crush'];y=np.repeat(y[::hold],hold)[:len(y)];y=np.round(y*levels)/levels
        y=_filter(y,rate,dict(p,presence=0))      # soften the aliasing so it stays crunchy, not harsh
    if p['hiss']:
        rng=np.random.default_rng(seed);noise=_filter(rng.standard_normal(len(y)),rate,dict(p,presence=0))
        y=y+p['hiss']*noise/max(float(np.std(noise)),1e-9)
    y*=min(PEAK,peak)/max(float(np.max(np.abs(y))),1e-9)
    return y.astype(np.float32)


def squelch(effect='ship',closing=False,rate=24000,seed=1):
    """Short radio key click (opening) or release burst (closing); empty when the effect has none."""
    import numpy as np
    p=PRESETS.get(effect)
    if not p or not p['squelch']:return np.zeros(0,dtype=np.float32)
    length=int(rate*(0.09 if closing else 0.05));t=np.arange(length)/rate
    rng=np.random.default_rng(seed+closing)
    burst=_filter(rng.standard_normal(length),rate,dict(p,presence=0))
    burst/=max(float(np.max(np.abs(burst))),1e-9)
    envelope=np.exp(-t/(0.03 if closing else 0.012))
    click=np.zeros(length);click[:int(rate*0.002)]=np.hanning(int(rate*0.002)*2)[:int(rate*0.002)]
    out=(0.22*burst*envelope+0.35*click)*p['squelch']
    gap=np.zeros(int(rate*(0.0 if closing else 0.03)))
    return np.concatenate((out,gap) if not closing else (gap,out)).astype(np.float32)
