"""Let Kokoro's own pitch and energy prediction be steered, so one voice can sound calm or urgent.

Kokoro decides a pitch curve and an energy curve for each sentence and then renders the voice from them. Its published
ONNX file offers no control over either. ``steerable`` adds one in memory: it takes the model bytes (already checked
against their pinned SHA-256), gives the two curves' producers new names and appends a few standard ONNX operators that
adjust each curve before the voice is rendered. The file on disk is never changed and nothing is downloaded. Because the
voice is rendered from the adjusted curve, it does not get the "chipmunk" sound of shifting finished audio.

A protobuf message followed by more fields of the same message reads as one merged message, so the extra operators are
simply appended and no ONNX editing library is needed. When the expected names are not found exactly once, ``steerable``
returns None and the caller uses the plain model.

Extra inputs, each one float (neutral value in brackets):
  mood_pitch (1)  pitch factor          mood_range (1)  how far the melody moves away from its average, on a log scale
  mood_floor (0)  lowest pitch, as a share of the average   mood_energy (0)  added to the log-energy: vocal effort
"""
import struct

HOLD='mood_hold'        # separate input, see pausable
LENGTHS='/encoder/Clip_output_0'
INPUTS=('mood_pitch','mood_range','mood_floor','mood_energy')
NEUTRAL=(1.0,1.0,0.0,0.0)
CURVES=('/encoder/F0_proj/Conv_output_0','/encoder/N_proj/Conv_output_0')
SCALE,ZERO='_scale','_zero_point'
ENERGY_ZERO='/encoder/bert_encoder/MatMul_output_0_zero_point'   # the export shares equal zero points between tensors
VOICED,LOWEST,HIGHEST=60.0,60.0,440.0      # Hz: below VOICED a frame has no pitch; the result stays between the others
_FLOAT=1


def _varint(n):
    out=bytearray()
    while n>127:out.append(n&127|128);n>>=7
    out.append(n);return bytes(out)

def _field(number,data):
    data=data.encode() if isinstance(data,str) else data
    return _varint(number<<3|2)+_varint(len(data))+data

def _int(number,value):return _varint(number<<3)+_varint(value)

def _node(op,inputs,output,**ints):
    body=b''.join(_field(1,i) for i in inputs)+_field(2,output)+_field(3,'mood/'+output)+_field(4,op)
    body+=b''.join(_field(5,_field(1,k)+_int(3,v)+_int(20,2)) for k,v in ints.items())      # AttributeProto type INT
    return _field(1,body)

def _constant(name,value):
    return _field(5,_int(2,_FLOAT)+_field(8,name)+_field(9,struct.pack('<f',value)))        # scalar TensorProto

def _input(name,*sizes):
    """A float input; a size is a number or a name for one that varies."""
    shape=_field(2,b''.join(_field(1,_int(1,s) if isinstance(s,int) else _field(2,s)) for s in sizes or (1,)))
    return _field(11,_field(1,name)+_field(2,_field(1,_int(1,_FLOAT)+shape)))

def _operators():
    f0,energy=CURVES;n=_node;raw=lambda c:c+'_quantizeX'
    return b''.join((
        n('DequantizeLinear',(raw(f0),f0+SCALE,f0+ZERO),'mood_f0'),
        n('Greater',('mood_f0','mood_voiced_hz'),'mood_voiced'),n('Cast',('mood_voiced',),'mood_mask',to=_FLOAT),
        n('Mul',('mood_f0','mood_mask'),'mood_kept'),n('ReduceSum',('mood_kept',),'mood_sum',keepdims=0),
        n('ReduceSum',('mood_mask',),'mood_count',keepdims=0),n('Max',('mood_count','mood_one'),'mood_frames'),
        n('Div',('mood_sum','mood_frames'),'mood_mean_raw'),n('Max',('mood_mean_raw','mood_one'),'mood_mean'),
        n('Max',('mood_f0','mood_one'),'mood_safe'),n('Div',('mood_safe','mood_mean'),'mood_ratio'),
        n('Pow',('mood_ratio','mood_range'),'mood_spread'),n('Max',('mood_spread','mood_floor'),'mood_lifted'),
        n('Mul',('mood_lifted','mood_mean'),'mood_hz'),n('Mul',('mood_hz','mood_pitch'),'mood_shifted'),
        n('Max',('mood_shifted','mood_lowest'),'mood_above'),n('Min',('mood_above','mood_highest'),'mood_bounded'),
        n('Where',('mood_voiced','mood_bounded','mood_f0'),'mood_f0_out'),
        n('QuantizeLinear',('mood_f0_out',f0+SCALE,f0+ZERO),f0+'_quantized'),
        n('DequantizeLinear',(raw(energy),energy+SCALE,ENERGY_ZERO),'mood_n'),n('Add',('mood_n','mood_energy'),'mood_n_out'),
        n('QuantizeLinear',('mood_n_out',energy+SCALE,ENERGY_ZERO),energy+'_quantized'),
        _constant('mood_voiced_hz',VOICED),_constant('mood_one',1.0),_constant('mood_lowest',LOWEST),_constant('mood_highest',HIGHEST),
        *map(_input,INPUTS)))

def steerable(model):
    """Model bytes with the mood inputs added, or None when this is not the export this was written for."""
    data=bytearray(model)
    for curve in CURVES:
        old=_field(2,curve+'_quantized')           # as a node's output; its readers use field 1 and keep the name
        at=data.find(old)
        if at<0 or data.find(old,at+1)>=0:return None
        data[at+len(old)-1:at+len(old)]=b'X'       # "..._quantized" -> "..._quantizeX": same length, so nothing else moves
    return bytes(data)+_field(7,_operators())

def pausable(model):
    """Model bytes with an input that sets the least time each symbol takes (1 x symbols, in frames of 1/40 s), or None as above.
    Kokoro often gives a comma no time at all; this is how kokoro_voice makes it a pause."""
    data=bytearray(model);old=_field(2,LENGTHS);at=data.find(old)
    if at<0 or data.find(old,at+1)>=0:return None
    data[at+len(old)-1:at+len(old)]=b'X'
    return bytes(data)+_field(7,_node('Max',(LENGTHS[:-1]+'X',HOLD),LENGTHS)+_input(HOLD,1,'held_symbols'))
