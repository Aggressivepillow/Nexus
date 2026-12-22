"""Download the Pocket TTS files for voices made from a recording, on an explicit button press only.

Source: the ONNX export of Kyutai's Pocket TTS at https://huggingface.co/KevinAHM/pocket-tts-onnx, pinned to one
revision. It is a third-party export; Kyutai's own repository asks users to accept the same prohibited-use terms
(``TERMS``) before downloading, so Nexus shows them first. Model weights CC BY 4.0. Every file must match the size and
SHA-256 pinned here (taken from that revision on 2026-12-22). HTTPS only, no proxy, Hugging Face hosts only, and a
``.partial`` folder that is renamed into place only after every check passes.
"""
import shutil
from pathlib import Path
from . import whisper_setup

REVISION='58a6d00cf13d239b6748cb0769f35c580a8f606c'
BASE_URL='https://huggingface.co/KevinAHM/pocket-tts-onnx/resolve/'+REVISION+'/onnx/english_2026-04/{name}'
SUBDIR='pocket_tts'
FILES={
    'bundle.json':(24381,'bab643150f437f37df080a710520ff39ed9ebd9a339f8ebdc739f7eddfc28b3f'),
    'bos_before_voice.npy':(4224,'f46edf4f7007b7ba4ea58831f49d003e59e167b4641c44bb3addfe9231a780b1'),
    'tokenizer.model':(59339,'d461765ae179566678c93091c5fa6f2984c31bbe990bf1aa62d92c64d91bc3f6'),
    'text_conditioner.onnx':(16388344,'4ecee995fb69f85c7a7493d11f7b5ee15d9950facc7ab3f5c9c49ef1e03847bb'),
    'flow_lm_main_int8.onnx':(76341079,'f9bd8106b79a0192c1c43399ab938fb24900a95c1c599870d75a884e99000116'),
    'flow_lm_flow_int8.onnx':(9962530,'3dd781ee5abee9e195320bf0106bebd6372a852b3b36352524ee78b40554635d'),
    'mimi_decoder_int8.onnx':(22684077,'3630450a3297a101792a6ac66619ebc70ab916b265e6220c2afaef8b1673f925'),
    'mimi_encoder.onnx':(39768446,'853e2ca623b8782d94c3745ec6133bfdff7ce33d9b11128bd29ea03f28d76e3d'),
}
SIZE_MB=round(sum(size for size,_ in FILES.values())/(1024*1024))
# Kyutai's conditions for this model, word for word.
TERMS=('Prohibited use: Use of our model must comply with all applicable laws and regulations and must not result in, involve, '
       'or facilitate any illegal, harmful, deceptive, fraudulent, or unauthorized activity. Prohibited uses include, without '
       'limitation, voice impersonation or cloning without explicit and lawful consent; misinformation, disinformation, or '
       'deception (including fake news, fraudulent calls, or presenting generated content as genuine recordings of real people '
       'or events); and the generation of unlawful, harmful, libelous, abusive, harassing, discriminatory, hateful, or '
       'privacy-invasive content. We disclaim all liability for any non-compliant use.')


def target(data_dir):
    return Path(data_dir)/SUBDIR


def installed(folder):
    """True when folder holds every file at its expected size (hashes were checked at download)."""
    try:return all((Path(folder)/name).is_file() and (Path(folder)/name).stat().st_size==size for name,(size,_) in FILES.items())
    except (OSError,TypeError):return False


def download(data_dir,op=None,report=None,cancel=None):
    final=target(data_dir)
    if installed(final):return final
    partial=final.with_name(SUBDIR+'.partial');op=op or whisper_setup.opener()
    shutil.rmtree(partial,ignore_errors=True);partial.mkdir(parents=True)
    try:
        for name,(size,sha) in FILES.items():
            if report:report(f'Downloading voice copying files: {name}')
            got,digest=whisper_setup._fetch(op,BASE_URL.format(name=name),partial/name,size,report,name,cancel,what='voice copying')
            if got!=size or digest!=sha:raise ValueError(f'{name} failed its SHA-256 check.')
        if final.exists():shutil.rmtree(final)
        partial.rename(final)
    except BaseException:
        shutil.rmtree(partial,ignore_errors=True);raise
    return final


def run(data_dir,op=None,report=None,cancel=None):
    """Worker entry: returns a one-line result for the UI, never raises for expected failures."""
    try:path=download(data_dir,op,report,cancel)
    except (OSError,ValueError) as exc:
        reason=exc if isinstance(exc,ValueError) else type(exc).__name__
        return f'Voice copying download failed: {reason}. Nothing was changed.'
    return f'POCKET_OK {path}'
