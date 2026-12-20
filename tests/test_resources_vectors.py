import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.intelligence import preferences
from sc_copilot.resources import cpu_percent,cpu_cap,parse_gpu_csv,gpu_cap
from sc_copilot.vector_index import build,status,search,clear,merge


class ResourceVectorTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'knowledge.sqlite')
        self.digest='a'*64
        self.digest_reader=lambda:self.digest

    def insert(self,name,body,version='v1'):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',
                       ('ships',name,json.dumps({'description':body}),'fixture',version))

    @staticmethod
    def embed(texts):
        return [[0,1] if 'low signature' in text else [1,0] for text in texts]

    def test_cpu_delta_and_caps(self):
        self.assertEqual(cpu_percent((10,20,10),(20,40,30)),75)
        self.assertIsNone(cpu_percent((10,20,10),(10,20,10)))
        self.assertIsNone(cpu_percent((0,0,0),(100,5,5)))
        self.assertIsNone(cpu_percent(None,(10,20,30)))
        self.assertEqual(cpu_cap('quality',85),'balanced')
        self.assertEqual(cpu_cap('quality',95),'light')
        self.assertEqual(cpu_cap('offline',99),'offline')
        self.assertEqual(cpu_cap('quality',None),'quality')

    def test_gpu_parse_and_caps(self):
        devices=parse_gpu_csv('0, 98, 7900, 8192\n1, 15, 100, 8192')
        self.assertEqual(len(devices),2)
        self.assertEqual(gpu_cap('quality',devices),'light')
        self.assertEqual(gpu_cap('quality',[(0,20,7500,8192)]),'balanced')
        self.assertEqual(gpu_cap('quality',[]),'quality')
        for raw in ('0, NaN, 2, 8','0, 20, 9, 8','0, N/A, 1, 8','0, 2, 1, 8\n0, 2, 1, 8'):
            with self.assertRaises(ValueError):parse_gpu_csv(raw)

    def test_optional_resource_guard(self):
        preferences(self.kb,'adaptive','on')
        preferences(self.kb,'gpu_guard','on');preferences(self.kb,'ai_gpu','shared')
        provider=Ollama(performance='quality')
        with patch('sc_copilot.core.available_memory_bytes',return_value=32*1024**3), \
             patch('sc_copilot.resources.system_cpu',return_value=90), \
             patch('sc_copilot.resources.nvidia_gpus',return_value=[(0,99,8000,8192)]), \
             patch.object(Ollama,'chat',return_value='fixture') as chat:
            result=answer('Explain shield mechanics',self.kb,provider)
        self.assertIn('quality → light',result)
        self.assertIn('NVIDIA GPU pressure',result)
        chat.assert_called_once()
        self.assertEqual(provider.performance[0],12288)

    def test_resumable_index_and_version_scoped_search(self):
        self.insert('Standard','general')
        self.insert('Stealth','low signature')
        self.insert('Other patch','low signature','v2')
        self.assertIn('0 / 3',status(self.kb))
        self.assertIn('Indexed or refreshed 1',build(self.kb,1,embed=self.embed,digest_reader=self.digest_reader))
        self.assertIn('1 / 3',status(self.kb))
        self.assertIn('Indexed or refreshed 2',build(self.kb,12,embed=self.embed,digest_reader=self.digest_reader))
        self.assertIn('3 / 3',status(self.kb))
        self.assertIn('Indexed or refreshed 0',build(self.kb,12,embed=self.embed,digest_reader=self.digest_reader))
        found=search(Knowledge(self.kb.path),'low signature','v1',embed=self.embed,digest_reader=self.digest_reader)
        self.assertEqual(found[0][1],'Stealth')
        self.assertTrue(all(row[4]=='v1' for row in found))

    def test_stale_records_and_model_change(self):
        self.insert('Original','low signature')
        build(self.kb,1,embed=self.embed,digest_reader=self.digest_reader)
        with self.kb.connect() as db:
            db.execute('UPDATE records SET body=? WHERE name=?',('replacement','Original'))
        self.assertIn('0 / 1',status(self.kb))
        self.assertEqual(search(self.kb,'low signature',embed=self.embed,digest_reader=self.digest_reader),[])
        build(self.kb,1,embed=self.embed,digest_reader=self.digest_reader)
        self.digest='b'*64
        self.assertEqual(search(self.kb,'low signature',embed=self.embed,digest_reader=self.digest_reader),[])
        build(self.kb,1,embed=self.embed,digest_reader=self.digest_reader)
        self.assertTrue(search(self.kb,'replacement',embed=self.embed,digest_reader=self.digest_reader))
        clear(self.kb)
        self.assertIn('0 / 1',status(self.kb))
        self.assertEqual(len(self.kb.search('Original')),1)

    def test_invalid_vectors_are_not_committed(self):
        self.insert('Test','general')
        with self.assertRaises(ValueError):
            build(self.kb,1,embed=lambda texts:[[0,0]],digest_reader=self.digest_reader)
        self.assertIn('0 / 1',status(self.kb))
        build(self.kb,1,embed=self.embed,digest_reader=self.digest_reader)
        with self.kb.connect() as db:db.execute('UPDATE local_vectors SET vector=?',(b'bad',))
        self.assertEqual(search(self.kb,'Test',embed=self.embed,digest_reader=self.digest_reader),[])

    def test_corpus_opt_in_and_lexical_merge(self):
        self.insert('Shield','shield')
        semantic=('ships','Semantic','meaning','fixture','v1')
        duplicate=('ships','Shield','different excerpt','fixture','v1')
        lexical=('ships','Shield','shield','fixture','v1')
        self.assertEqual(merge([lexical],[duplicate,semantic]),[lexical,semantic])
        provider=Ollama(performance='quality')
        with patch.object(provider,'chat',return_value='fixture'), \
             patch('sc_copilot.vector_index.search',return_value=[semantic]) as query:
            answer('Explain shield mechanics',self.kb,provider)
            query.assert_not_called()
            preferences(self.kb,'vector','on')
            result=answer('Explain shield mechanics',self.kb,provider)
            query.assert_called_once()
            self.assertIn('Semantic',result)
        with patch.object(Ollama,'chat',return_value='fixture'), \
             patch('sc_copilot.vector_index.search',side_effect=AssertionError('not in light mode')):
            answer('Explain shield mechanics',self.kb,Ollama(performance='light'))


if __name__=='__main__':unittest.main()
