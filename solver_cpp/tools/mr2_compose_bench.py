import csv,json,subprocess,sys,os
T=os.path.dirname(os.path.abspath(__file__))+'/'
DS=os.environ.get('DS','/home/user/ds/train')
rows={}
for f in [sys.argv[1:] or ['p1_100.csv','p1_big.csv']]:
    for x in csv.DictReader(open(f)):
        if x['status']=='ok' and x['valid']=='1' and int(x['sets'])==int(x['N']): rows[(x['de'],int(x['N']))]=float(x['L'])
ids=sorted({d for d,n in rows})[1:13]
out=[]
for d in ids:
    for N in (10,20):
        if (d,N) not in rows: continue
        subprocess.run(['python3',T+'mr2_compose.py',DS+f'/{d}.json',str(N),'cc.json','--K','6','--time','5','--nest',T+'../bin/nest'],stdout=subprocess.PIPE)
        inst=json.load(open(DS+f'/{d}.json'));inst['objective']='min_length';json.dump(inst,open('di.json','w'))
        r=subprocess.run(['python3',T+'checker.py','di.json','cc.json'],stdout=subprocess.PIPE,text=True).stdout.strip().splitlines()[-1]
        pl=json.load(open('cc.json'))['placements']
        mx=max(v[0] for p in pl for v in p['vertices'])
        g=(mx-rows[(d,N)])/rows[(d,N)]*100
        out.append((d,N,rows[(d,N)],round(mx,1),round(g,2),'valid=True' in r))
        print(out[-1],flush=True)
import statistics as st
print('TB %.2f%% thang %d/%d hop le %d'%(st.mean(o[4] for o in out),sum(o[4]<0 for o in out),len(out),sum(o[5] for o in out)))
