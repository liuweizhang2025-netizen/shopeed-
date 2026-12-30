"""Pure local Shopee report calculator. JSON stdin to stdout."""
import sys,json
from datetime import date
from decimal import Decimal as D

def div(x,y):
    return float(x/y) if y and y>0 else None

def audit(rows):
    if not isinstance(rows,list) or not rows:
        raise ValueError('expected nonempty array')
    groups,seen,dates={},set(),{}
    shop=scope=None
    for row in rows:
        if not isinstance(row,dict): raise ValueError('invalid row')
        for k in ('shop','item','ad','scope','date','period'):
            if not isinstance(row.get(k),str) or not row[k].strip() or row[k]!=row[k].strip():
                raise ValueError('invalid '+k)
        if shop is None: shop,scope=row['shop'],row['scope']
        if (shop,scope)!=(row['shop'],row['scope']): raise ValueError('mixed shop or scope')
        day=date.fromisoformat(row['date'])
        p=row['period']
        if p not in ('prior','current') or dates.setdefault(day,p)!=p: raise ValueError('overlapping or invalid period')
        key=(row['item'],row['ad'])
        if (key,day) in seen: raise ValueError('duplicate day')
        seen.add((key,day))
        g=groups.setdefault(key,{}).setdefault(p,dict(days=set(),mature=True,known=True))
        g['days'].add(day)
        g['mature'] &= row.get('mature') is True
        for f in ('impressions','clicks','orders','sales','spend','pre'):
            v=row.get(f)
            if f=='pre' and v is None:
                g['known']=False
                continue
            if type(v) not in (int,float,D): raise ValueError('missing or invalid '+f)
            v=D(str(v))
            if not v.is_finite() or (f!='pre' and v<0): raise ValueError('invalid '+f)
            if f in ('impressions','clicks','orders') and v!=int(v): raise ValueError('noninteger count')
            g[f]=g.get(f,D(0))+v
    if 'current' not in dates.values(): raise ValueError('no current window')
    prior=[d for d in dates if dates[d]=='prior']
    if prior and max(prior)>=min(d for d in dates if dates[d]=='current'): raise ValueError('period order')
    periods={p:{d for d in dates if dates[d]==p} for p in ('prior','current')}
    out=[]
    for (item,ad),windows in groups.items():
        res=dict(item=item,ad=ad)
        for p,g in windows.items():
            i,c,o,r,s=[g[k] for k in ('impressions','clicks','orders','sales','spend')]
            z=dict(days=len(g['days']),impressions=int(i),clicks=int(c),orders=int(o),
                   sales=float(r),spend=float(s),ctr=div(c,i),cpc=div(s,c),cvr=div(o,c),
                   aov=div(r,o),cpa=div(s,o),roas=div(r,s),acos=div(s,r),flags=[])
            flags=z['flags']
            if not g['mature']: flags.append('unsettled')
            if not g['known']: flags.append('missing_cost')
            if c>i or (not o and r) or (o and not r): flags.append('check_counts')
            if s and not o: flags.append('spend_no_orders')
            if s and not c: flags.append('verify_billing')
            if g['days']!=periods[p] or (max(g['days'])-min(g['days'])).days+1!=len(g['days']): flags.append('coverage_gap')
            if not set(flags)-{'spend_no_orders'}:
                m=g['pre']
                z.update(pre=float(m),contribution=float(m-s),contribution_roas=div(m,s),
                         break_roas=div(r,m) if r else None,break_acos=div(m,r) if m>0 else None)
                if m<s: flags.append('negative_contribution')
            res[p]=z
        if len(windows)==2:
            a,b=windows['prior'],windows['current']
            delta=b['spend']-a['spend']
            if (delta>0 and sorted(d.weekday() for d in a['days'])==sorted(d.weekday() for d in b['days'])
                and all('contribution' in res[w] for w in windows)):
                res['descriptive_only']=dict(delta_roas=div(b['sales']-a['sales'],delta),
                    delta_pre_per_spend=div(b['pre']-a['pre'],delta))
        out.append(res)
    return dict(shop=shop,scope=scope,rows=len(rows),groups=out)

if __name__=='__main__':
    try: print(json.dumps(audit(json.load(sys.stdin,parse_float=D)),ensure_ascii=False,allow_nan=False))
    except (ValueError,ArithmeticError,TypeError) as e: sys.exit(str(e))
