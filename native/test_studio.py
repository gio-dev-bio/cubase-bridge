import sys
import time
import json
import threading
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import server
import studio as st
import engine
import rack_tools as rt
import compact
import control_config


def signal(db=0,bus='Kick',offset=0):
    return [(i*.1,dict(id=bus,bus=bus,start=str(i+offset),rate=44100,rms=-20+db,peak=-10+db,
                       tone=[-70,-25+db]+[-70]*8,bands=[-60]*5,corr=.9)) for i in range(6)]


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fp=patch.object(engine,'folder',Path(tmp.name))
        fp.start()
        self.addCleanup(fp.stop)
        self.rack='a'*32
        self.slot=dict(slot=1,ready=True,token='b'*32,name='Pro-Q 4',bypass=False)
        self.live=dict(rack=self.rack,slots=[self.slot,dict(slot=2),dict(slot=3)],label='KICK 01')
        st.maps.clear()

    def test_inventory(self):
        for name,count in [('Pro-Q 4',737),('FabFilter Pro-C 2',183),('Pro-C 3',71)]:
            self.slot.update(name=name)
            args=dict(rack=self.rack,slot=1,token=self.slot['token'])
            def data(*args,offset,**kw):
                return dict(matches=count,parameters=[dict(name='P'+str(i),id=str(i),value=.123)
                             for i in range(offset,min(count,offset+32))])
            with patch.object(rt,'discover',return_value=[self.live]),patch.object(rt,'talk',side_effect=data) as call:
                self.assertEqual(st.fabfilter_map(**args)['count'],count)
                row=st.fabfilter_map(**args,query='P0')['parameters'][0]
                self.assertNotIn('value',row)
                self.assertEqual(call.call_count,(count+31)//32)
                with self.assertRaises(ValueError):
                    st.fabfilter_map(**dict(args,token='c'*32))
        self.slot.update(name='other')
        with patch.object(rt,'discover',return_value=[self.live]),self.assertRaises(ValueError):
            st.fabfilter_map(**args)

    def test_compensate(self):
        def run(action,q):
            with patch.object(engine,'capture',return_value={'m':q}):
                return st.compare_pass('song','m',action)
        run('pre',signal())
        result=run('post',signal(4))
        self.assertAlmostEqual(result['match_gain_db'],-4)
        self.assertEqual(result['matched_band_delta_db'][1],0)
        with self.assertRaises(ValueError):
            run('post',signal(offset=50))
        run('reference',signal())
        self.assertEqual(run('compare',signal(-2))['matched_peak_delta_db'],0)
        with self.assertRaises(ValueError):
            run('pre',[])

    def test_review(self):
        self.assertEqual(st.roles('drum 01'),['Drums'])
        self.assertEqual(len(st.roles('kick + bass')),2)
        self.assertFalse(st.roles('kickstart'))
        with patch.object(engine,'capture',return_value={'Kick':signal(),'Bass':signal(1,'Bass')}),patch.object(rt,'discover',return_value=[self.live]):
            d=st.project_review(limit=1)
            self.assertEqual(d['total'],2)
            self.assertEqual(d['possible_masking'][0]['hz'],[40,80])
        self.assertEqual(st.overlap({'a':signal(),'b':signal(offset=20)},2)['unaligned_pairs'],1)

    def test_batch(self):
        barrier=threading.Barrier(2)
        def run(active_rack):
            barrier.wait(timeout=1)
            return active_rack
        ids=[self.rack,'c'*32]
        with patch.dict(server.server.tools,{'rack_list':run}):
            self.assertEqual(st.rack_batch(ids),ids)
            with self.assertRaises(ValueError):
                st.rack_batch(ids+ids)

    def test_memory(self):
        self.slot.update(bypass=True)
        with patch.object(rt,'discover',return_value=[self.live]):
            for action in ('save','diff'):
                res=st.project_memory('test',action,[self.rack])
            self.assertEqual(res['changed'],[])
            self.assertNotIn('token',str(st.project_memory('test','recall',[self.rack])))
            with self.assertRaises(ValueError):
                st.project_memory('other','recall',[self.rack])

    def test_metrics(self):
        self.assertTrue(set(control_config.TOOLS)<=set(server.specs))
        response=server.respond(dict(id=9,method='tools/call',params=dict(name='bridge_status')))
        row=st.session_cost()['outputs']['bridge_status']
        self.assertGreaterEqual(row['bytes'],len(response['result']['content'][0]['text'].encode()))
        self.assertGreaterEqual(row['ms'],0)
        self.assertFalse(server.specs['project_memory']['annotations']['readOnlyHint'])

    def test_dynamic(self):
        def fetch(q,start):
            fields={'Used':1,'Enabled':1,'Dynamic Enabled':1,'Dynamic Range':.3}
            rows=[dict(name=f'Band {i} {k}',value=v if i==1 else 0,id=f'{i}-{k}',text=str(v))
                  for i in range(1,25) for k,v in fields.items() if q in f'Band {i} {k}']
            return dict(matches=len(rows),parameters=rows)
        output=compact.read(('a',1,'b'),self.slot,fetch)
        self.assertTrue(any(p['name']=='Band 1 Dynamic Range' for p in output['parameters']))


if __name__=='__main__':
    unittest.main()
