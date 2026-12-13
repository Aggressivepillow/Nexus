"""Explicit cancellable private-LAN session. Pinned sender, no discovery or cloud.
Outbound and inbound sessions can run on separate peers. No delivery acknowledgement.
"""
import socket
import struct
import time
from .crew_peer import address, dec, packet, accept, read_exact, PORT
from .crew_secure import cipher, MAX_PACKET
from .operations import label
from cryptography.exceptions import InvalidSignature


def duration(seconds, interval=5):
    if type(seconds) is not int or not 1<=seconds<=600 or type(interval) is not int or not 1<=interval<=60:
        raise ValueError('Session 1–600 seconds; interval 1–60 seconds.')


def transmit(kb, host, private, group, sender, stop, *, seconds=600, interval=5, port=PORT):
    duration(seconds,interval); host=address(host); dec(private); cipher(group); label(sender)
    end=time.monotonic()+seconds; sent=failed=0
    while not stop.is_set() and time.monotonic()<end:
        token=packet(kb,private,group,sender)
        try:
            with socket.create_connection((host,port),timeout=min(2,max(.01,end-time.monotonic()))) as conn:
                conn.sendall(struct.pack('!I',len(token))+token)
            sent+=1
        except OSError:failed+=1
        stop.wait(max(0,min(interval,end-time.monotonic())))
    return f'Crew outbound session finished: {sent} sent, {failed} connection failures. Receiver acceptance not confirmed.'


def listen(kb, host, group, public, stop, *, seconds=600, port=PORT, ready=None):
    duration(seconds); host=address(host); dec(public); cipher(group)
    end=time.monotonic()+seconds; accepted=rejected=0
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind((host,port)); listener.listen(2)
        if ready:ready.set()
        while not stop.is_set() and time.monotonic()<end:
            listener.settimeout(min(.25,max(.01,end-time.monotonic())))
            try:conn,_=listener.accept()
            except socket.timeout:continue
            with conn:
                try:
                    deadline=min(end,time.monotonic()+2)
                    n=struct.unpack('!I',read_exact(conn,4,deadline))[0]
                    if not 0<n<=MAX_PACKET:raise ValueError('Invalid packet size.')
                    token=read_exact(conn,n,deadline)
                    if stop.is_set():break
                    accept(kb,token,group,public);accepted+=1
                except (ValueError,OSError,InvalidSignature,RecursionError):rejected+=1
    return f'Crew inbound session finished: {accepted} authenticated updates, {rejected} rejected. Remote boards remain separate.'
