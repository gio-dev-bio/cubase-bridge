import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server
import bridge
import compact
import rack_tools as rt


def size(obj, raw=False):
    return len(json.dumps(obj, separators=None if raw else (',', ':')).encode())


class TestCompact(unittest.TestCase):
    def setUp(self):
        compact.history.clear()
        self.token = 'b'*32
        self.slot = dict(slot=1, name='Pro-Q 4', bypass=False, token=self.token, ready=True)
        self.rack = dict(rack='a'*32, slots=[self.slot, dict(slot=2), dict(slot=3)])
        self.rows = []
        for i in range(1, 25):
            for k, v in [('Used', int(i in (1, 10))), ('Enabled', int(i != 10)),
                         ('Frequency', 0.575188457966), ('Gain', .5), ('Q', .5), ('Shape', 0)]:
                self.rows.append(dict(id=str(len(self.rows)), name=f'Band {i} {k}',
                    value=v, unit='', text=str(v), steps=0, automatable=True))
        self.queries = []

    def fetch(self, search, offset):
        self.queries.append(search)
        rows = [p for p in self.rows if search.lower() in p['name'].lower()]
        return dict(matches=len(rows), parameters=rows[offset:offset+32])

    def read(self, **kw):
        return compact.read(('a'*32, 1, self.token), self.slot, self.fetch, **kw)

    def test_active(self):
        first = self.read()
        self.assertEqual(first['bands'], [1])
        self.assertEqual(len(first['parameters']), 4)
        self.assertEqual(first['parameters'][0]['id'], '5')
        self.assertNotIn('Band 10 ', self.queries)
        self.assertNotIn('', self.queries)
        same = self.read(since=first['cursor'])
        self.assertTrue(same['unchanged'])
        self.rows[2]['value'] = .333333333333
        change = self.read(since=first['cursor'])
        self.assertEqual([x['value'] for x in change['parameters']], [.333333333333])
        self.rows[1]['value'] = 0
        off = self.read(since=change['cursor'])
        self.assertEqual(set(off['removed']), {'2','3','4','5'})
        print('EQ fixture bytes, RC2 page / active / unchanged:', size(self.fetch('',0),True),size(first),size(same))

    def test_bypass(self):
        self.slot['bypass'] = True
        self.assertEqual(self.read()['status'], 'bypassed')
        self.assertFalse(self.queries)
        self.assertEqual(self.read(full=True, offset=32),self.fetch('',32))
        self.assertTrue(self.read(search='Band 10 Gain')['parameters'])
        self.slot.update(bypass=False, name='Other')
        self.assertIn('unknown', self.read()['status'])

    def test_reset(self):
        first = self.read()
        self.token = 'c'*32
        self.assertTrue(self.read(since=first['cursor'])['reset'])
        self.assertTrue(self.read(search='Gain',since=first['cursor'])['reset'])
        for _ in range(70):
            self.read(search='Q')
        self.assertEqual(len(compact.history),64)
        self.assertTrue(self.read(since=first['cursor'])['reset'])
        self.rows.pop(0)
        with self.assertRaises(ValueError):
            self.read()

    def test_compressor(self):
        self.slot['name']='Pro-C 2'
        self.rows=[dict(name=n,id=str(i),value=v,text=str(v)) for i,(n,v) in enumerate(
            [('Threshold',0),('Auto Release',1),('Release',.4),('Meter',.8)])]
        self.assertEqual([p['name'] for p in self.read()['parameters']],['Threshold','Auto Release'])

    def test_batch(self):
        with patch.object(rt, 'discover', return_value=[self.rack]), patch.object(rt,'talk',
                side_effect=lambda r,s,t,a,search,offset:self.fetch(search,offset)):
            out=server.call('rack_list',dict(active_rack=self.rack['rack']))
            self.assertEqual(out['slots'][0]['bands'],[1])
            with self.assertRaises(ValueError):
                server.call('rack_list', dict(active_rack='wrong'))

    def test_audio(self):
        p=dict(id='a',bus='Mix',peak=-1,rms=-12,corr=-.15,bands=[-60]*5,
               rate=44100,start='0',fft=bytes(100 if i==31 else 0 for i in range(4352)))
        q=[(time.monotonic(),p)]
        with patch.object(bridge.engine,'capture',return_value={'a':q}):
            self.assertTrue(bridge.meters()['instances'][0]['checks'])
            self.assertIn('tone_Hz',bridge.meters(full=True))
        with patch.dict(bridge.engine.cache,{'a':q}):
            a=bridge.spectrum('a')
            b=bridge.spectrum('a',full=True)
            self.assertEqual(max(v['dbfs'] for v in a['peaks']),max(b['dbfs']))
            print('FFT fixture bytes, raw / compact:',size(b,True),size(a))


if __name__ == '__main__':
    unittest.main()
