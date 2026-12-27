"""A soft two-note sound while Nexus works out an answer (Settings > Voice, on by default)."""
RATE=24000


def tone():
    import numpy as np
    notes=[]
    for hz in (520,660):
        t=np.arange(int(RATE*0.11))/RATE
        notes.append(np.sin(2*np.pi*hz*t)*np.hanning(len(t))*0.12)
    return np.concatenate(notes).astype(np.float32)


def play(device,volume,player=None):
    """Play it without waiting. A missing sound device or library is silently skipped: this sound carries no information."""
    try:
        if player is None:
            import sounddevice
            from .kokoro_voice import output_device
            player=sounddevice.play
            device=output_device(device) if device else None
        player(tone()*max(0,min(volume,100))/100,RATE,device=device)
    except Exception:pass
