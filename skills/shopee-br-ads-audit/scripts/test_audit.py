import unittest
from audit import audit
r=dict(shop='one',scope='BRL direct',item='A',ad='1',date='2026-10-01',period='current',impressions=1000,clicks=50,orders=4,sales=200,spend=40,pre=60,mature=True)
def calc(**kw): return audit([{**r,**kw}])['groups'][0]['current']
class Test(unittest.TestCase):
    def test_positive(self):
        z=calc()
        self.assertEqual((z['ctr'],z['cvr'],z['cpa'],z['roas'],z['break_acos'],z['contribution']),(.05,.08,10,5,.3,20))
    def test_loss(self): self.assertEqual(calc(pre=15)['contribution'],-25)
    def test_missing(self): self.assertNotIn('contribution',calc(pre=None))
    def test_delay(self): self.assertNotIn('contribution',calc(mature=False))
    def test_zero(self): self.assertIsNone(calc(spend=0)['roas'])
    def test_no_orders(self): self.assertIsNone(calc(sales=0,orders=0,pre=0)['cpa'])
    def test_duplicate(self): self.assertRaises(ValueError,audit,[r,r])
    def test_mixed(self):
        for k in ['shop','scope']: self.assertRaises(ValueError,audit,[r,dict(r,**{k:'other'})])
    def test_bad(self):
        for v in [-1,None,True,float('nan')]: self.assertRaises(ValueError,calc,spend=v)
    def test_gap(self): self.assertIn('coverage_gap',audit([r,dict(r,date='2026-10-03')])['groups'][0]['current']['flags'])
    def test_weighted(self): self.assertEqual(audit([r,dict(r,date='2026-10-02',spend=60)])['groups'][0]['current']['roas'],4)
    def test_delta(self): self.assertEqual(audit([r,dict(r,date='2026-09-24',period='prior',spend=20,pre=50)])['groups'][0]['descriptive_only']['delta_pre_per_spend'],.5)
if __name__=='__main__': unittest.main()
