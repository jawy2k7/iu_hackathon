"""Kiểm độc lập các sơ đồ xuất ra (shapely, không dùng kiem_tra).

    python scripts/kiem_rieng_so_do.py THU_MUC     (mỗi đơn: THU_MUC/xg_*.don.json và THU_MUC/xg_*/ do ke_hoach.chay ghi)
"""
import json,sys,glob,math,os
from shapely.geometry import Polygon, Point
from shapely.strtree import STRtree
def sarea(v): return sum(v[i-1][0]*v[i][1]-v[i][0]*v[i-1][1] for i in range(len(v)))/2
tot=dict(don=0,sodo=0,manh=0,cap=0); bad=[]; mind=1e9
for d in sorted(glob.glob(sys.argv[1]+'/xg_*/')):
    n=d.rstrip('/').split('/')[-1]
    don=json.load(open(f'{sys.argv[1]}/{n}.don.json')); cd=don['cai_dat']
    if not os.path.exists(d+'ket_qua.json'): bad.append((n,'khong co ket qua',open(f'{sys.argv[1]}/{n}.log').read()[-200:])); continue
    kq=json.load(open(d+'ket_qua.json')); tot['don']+=1
    pieces={s['size']:{str(p['id']):p for p in s['pieces']} for s in don['rap']['sizes']}
    Q={c['ten']:c['so_luong'] for c in don['co']}
    W=cd['kho_mm'];D=cd['dai_ban_mm']-cd['dau_ban_mm']
    seen={}
    for pa in kq['phuong_an']:
        cut={k:0 for k in Q};vai=0;lan=0
        for sd in pa['so_do']:
            if sd['id'] not in seen:
                m=json.load(open(f"{d}so-do/{sd['id']}.json")); seen[sd['id']]=m; tot['sodo']+=1
                assert m['W']==W
                cnt={};gs=[];goc={};maxx=0
                for p in m['manh']:
                    tot['manh']+=1
                    src=pieces[p['co']][str(p['id'])]
                    key=(p['co'],p['bo'],str(p['id']));cnt[key]=cnt.get(key,0)+1
                    if 'dinh' not in p:
                        g=Point(p['tam']).buffer(p['r'],256); gs.append(g); 
                        b=(p['tam'][0]-p['r'],p['tam'][1]-p['r'],p['tam'][0]+p['r'],p['tam'][1]+p['r'])
                    else:
                        a=src['vertices'];v=p['dinh']
                        if len(a)!=len(v): bad.append((n,sd['id'],'so dinh'));continue
                        if sarea(a)*sarea(v)<0: bad.append((n,sd['id'],'LAT',key))
                        k=len(a);ca=(sum(x for x,y in a)/k,sum(y for x,y in a)/k);cv=(sum(x for x,y in v)/k,sum(y for x,y in v)/k)
                        P=[(x-ca[0],y-ca[1]) for x,y in a];Qv=[(x-cv[0],y-cv[1]) for x,y in v]
                        th=math.atan2(sum(p0*q1-p1*q0 for (p0,p1),(q0,q1) in zip(P,Qv)),sum(p0*q0+p1*q1 for (p0,p1),(q0,q1) in zip(P,Qv)))
                        c,s=math.cos(th),math.sin(th)
                        res=max(math.hypot(c*p0-s*p1-q0,s*p0+c*p1-q1) for (p0,p1),(q0,q1) in zip(P,Qv))
                        if res>1e-5: bad.append((n,sd['id'],'meo',res))
                        deg=math.degrees(th)%360
                        if min(deg,360-deg)<1e-4: h=0
                        elif abs(deg-180)<1e-4: h=180
                        else: h=None; bad.append((n,sd['id'],'goc',deg))
                        if cd['huong']=='mot_chieu' and h!=0: bad.append((n,sd['id'],'mot_chieu',deg))
                        goc.setdefault((p['co'],p['bo']),set()).add(h)
                        g=Polygon(v); 
                        if not g.is_valid: bad.append((n,sd['id'],'da giac hong'))
                        gs.append(g); b=g.bounds
                    if b[0]<-1e-6 or b[1]<-1e-6 or b[3]>W+1e-6: bad.append((n,sd['id'],'ngoai kho',b))
                    maxx=max(maxx,b[2])
                if maxx>m['dai_mm']+1e-6 or m['dai_mm']>D+1e-6: bad.append((n,sd['id'],'dai',maxx,m['dai_mm'],D))
                if cd['huong']=='moi_bo' and any(len(x)>1 for x in goc.values()): bad.append((n,sd['id'],'bo nguoc chieu'))
                need={(sz,i,pid):p['quantity'] for sz,k in m['bo'].items() for i in range(1,k+1) for pid,p in pieces[sz].items()}
                if need!=cnt: bad.append((n,sd['id'],'thieu/thua manh',len(need),len(cnt)))
                if sum(m['bo'].values())>cd['max_bo']: bad.append((n,sd['id'],'qua max_bo'))
                tr=STRtree(gs)
                I,J=tr.query(gs,predicate='dwithin',distance=5.0)
                for i,j in zip(I,J):
                    if i<j:
                        x=gs[i].distance(gs[j]); tot['cap']+=1; mind=min(mind,x)
                        if x<1-1e-6: bad.append((n,sd['id'],'khe',x))
            m=seen[sd['id']]
            assert m['bo']==sd['bo']
            L=sd['lop_tung_lan']
            if sum(L)!=sd['tong_lop'] or any(l>cd['max_lop'] or l<cd['min_lop'] or (cd['lop_chan'] and l%2) for l in L): bad.append((n,pa['id'],'lop',L,sd['tong_lop']))
            for sz,k in m['bo'].items(): cut[sz]+=k*sd['tong_lop']
            lan+=len(L)
            v=sd['tong_lop']*(m['dai_mm']+cd['dau_ban_mm'])/1000; vai+=v
            if abs(v-sd['vai_m'])>0.002: bad.append((n,pa['id'],'vai_m',v,sd['vai_m']))
        if lan!=pa['so_lan_cat']: bad.append((n,pa['id'],'so lan',lan,pa['so_lan_cat']))
        if lan>cd['max_lan_cat'] and pa['id']!='rieng': bad.append((n,pa['id'],'qua max_lan_cat',lan,cd['max_lan_cat']))
        if abs(vai-pa['tong_vai_m'])>0.01: bad.append((n,pa['id'],'tong vai',vai,pa['tong_vai_m']))
        for sz,q in Q.items():
            t=math.floor(q*(1+cd['cat_du']/100)+1e-9)
            if cd['lop_chan'] and q%2 and t==q: t+=1
            if not q<=cut[sz]<=t: bad.append((n,pa['id'],'so luong',sz,q,cut[sz],t))
print(tot,'khe nho nhat',mind,'loi',len(bad))
for b in bad[:30]: print(b)
