"""Explicit cancellable private-LAN session. Pinned sender, no discovery or cloud.
Outbound and inbound sessions can run on separate peers. Optional signed acceptance receipts; no persistent keys.
"""
import socket
import struct
import time
from .crew_peer import address, dec, packet, accept, read_exact, PORT, receipt, verify_receipt, validate_port
from .crew_secure import cipher, MAX_PACKET
from .operations import label
from cryptography.exceptions import InvalidSignature


def duration(seconds, interval=5):
    if type(seconds) is not int or not 1<=seconds<=600 or type(interval) is not int or not 1<=interval<=60:
        raise ValueError('Session 1–600 seconds; interval 1–60 seconds.')


def transmit(kb, host, private, group, sender, stop, *, seconds=600, interval=5, port=PORT, receiver_public=None, share_objectives=False, max_attempts=None):
    duration(seconds,interval); validate_port(port); host=address(host); dec(private); cipher(group); label(sender)
    if receiver_public is not None:dec(receiver_public)
    if max_attempts is not None and (type(max_attempts) is not int or not 1<=max_attempts<=600):
        raise ValueError('Attempt limit must be 1–600.')
    attempts=0
    end=time.monotonic()+seconds; sent=failed=confirmed=unconfirmed=0
    consecutive=recovered=peak_failures=0
    connect_failures=send_failures=0
    while not stop.is_set() and time.monotonic()<end:
        if max_attempts is not None and attempts>=max_attempts:break
        token=packet(kb,private,group,sender,share_objectives=share_objectives)
        # Snapshot generation is local work and can outlast the session.
        if stop.is_set() or time.monotonic()>=end:break
        attempts+=1
        success=False;connected=False
        try:
            with socket.create_connection((host,port),timeout=min(2,max(.01,end-time.monotonic()))) as conn:
                connected=True
                if stop.is_set() or time.monotonic()>=end:break
                conn.settimeout(min(2,max(.01,end-time.monotonic())))
                conn.sendall(struct.pack('!I',len(token))+token)
                sent+=1
                if receiver_public is not None:
                    try:
                        verify_receipt(token,read_exact(conn,64,min(end,time.monotonic()+2)),receiver_public)
                        confirmed+=1;success=True
                    except (OSError,ValueError):unconfirmed+=1
                else:success=True
        except OSError:
            failed+=1
            if connected:send_failures+=1
            else:connect_failures+=1
        if success:
            if consecutive:recovered+=1
            consecutive=0
        else:
            consecutive+=1;peak_failures=max(peak_failures,consecutive)
        if max_attempts is not None and attempts>=max_attempts:break
        delay=min(60,interval*(2**min(max(consecutive-1,0),4)))
        stop.wait(max(0,min(delay,end-time.monotonic())))
    reason='cancelled' if stop.is_set() else 'time limit' if time.monotonic()>=end else 'attempt limit'
    result=f'Crew outbound session finished: {sent} sent, {failed} connection failures. {recovered} recovered interruptions. End: {reason}; {attempts} attempts; {connect_failures} connect failures, {send_failures} send failures; longest unsuccessful streak {peak_failures}; trailing unsuccessful streak {consecutive}.'
    return result+(f' {confirmed} signed acceptances verified, {unconfirmed} unconfirmed.' if receiver_public is not None else ' Receiver acceptance not confirmed.')


def listen(kb, host, group, public, stop, *, seconds=600, port=PORT, ready=None, receiver_private=None):
    duration(seconds); validate_port(port); host=address(host); dec(public); cipher(group)
    if receiver_private is not None:dec(receiver_private)
    end=time.monotonic()+seconds; accepted=rejected=receipts=receipt_failures=0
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
                    if stop.is_set() or time.monotonic()>=end:break
                    accept(kb,token,group,public);accepted+=1
                    if receiver_private is not None:
                        try:
                            conn.settimeout(max(.01,min(2,end-time.monotonic())))
                            conn.sendall(receipt(token,receiver_private));receipts+=1
                        except OSError:receipt_failures+=1
                except (ValueError,OSError,InvalidSignature,RecursionError):rejected+=1
    reason='cancelled' if stop.is_set() else 'time limit'
    result=f'Crew inbound session finished: {accepted} authenticated updates, {rejected} rejected. Remote boards remain separate. End: {reason}.'
    return result+(f' {receipts} receipts transmitted, {receipt_failures} receipt delivery failures.' if receiver_private is not None else '')
