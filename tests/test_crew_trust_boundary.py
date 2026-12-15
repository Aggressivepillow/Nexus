import tempfile
import time
import unittest
import json
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sc_copilot.core import Knowledge
from sc_copilot.crew_peer import identity,dec,packet,accept,send,receive
from sc_copilot.crew_secure import generate_key,cipher,receive_board,remote_boards

class CrewTrustBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.kb=Knowledge(Path(self.tmp.name)/'test.sqlite')

    def test_group_reencryption_cannot_reuse_sender_signature(self):
        private,public=identity()
        a,b=generate_key(),generate_key()
        token=packet(self.kb,private,a,'Peer')
        moved=cipher(b).encrypt(cipher(a).decrypt(token))
        with self.assertRaises(ValueError):accept(self.kb,moved,b,public)
        self.assertIn('Received signed',accept(self.kb,token,a,public))
        with self.assertRaises(ValueError):accept(self.kb,token,a,public)

    def test_legacy_undomained_signature_rejected(self):
        private,public=identity()
        group=generate_key()
        body=json.dumps({'sender':'Peer','created':time.time(),'crew':[]}).encode()
        raw=Ed25519PrivateKey.from_private_bytes(dec(private)).sign(body)+body
        with self.assertRaises(ValueError):accept(self.kb,cipher(group).encrypt(raw),group,public)

    def test_invalid_port_rejected_before_socket(self):
        private,public=identity()
        group=generate_key()
        with patch('sc_copilot.crew_peer.socket.socket') as sock,patch('sc_copilot.crew_peer.socket.create_connection') as connect:
            for port in (0,65536,True,'29423'):
                with self.assertRaises(ValueError):send('127.0.0.1',b'x',port)
                with self.assertRaises(ValueError):receive(self.kb,'127.0.0.1',group,public,port)
            sock.assert_not_called()
            connect.assert_not_called()

    def test_future_group_board_not_presented_as_ready(self):
        group=generate_key()
        now=time.time()
        p=Path(self.tmp.name)/'board'
        body={'format':'sc-copilot-encrypted-crew-v1','sender':'Peer','created':now+30,'crew':[{'role':'Pilot','player':'Alice','state':'ready','observed':now}]}
        p.write_bytes(cipher(group).encrypt(json.dumps(body).encode()))
        receive_board(self.kb,p,group)
        report=remote_boards(self.kb)
        self.assertIn('Future timestamp',report)
        self.assertNotIn('Alice',report)
