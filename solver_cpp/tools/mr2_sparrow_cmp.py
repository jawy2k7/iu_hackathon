import json,subprocess,sys,csv,os
ids=json.load(open('/home/user/mihu_wt/solver_cpp/tools/mr2_split.json'))['phat_trien'][:int(sys.argv[1])]
N=int(sys.argv[2]); T=int(sys.argv[3]); out=sys.argv[4]
w=csv.writer(open(out,'w')); w.writerow(['de','N','L_sparrow','L_nest'])
for i in ids:
    d=json.load(open(f'/home/user/ds/train/set_{i:06d}.json'))
    items=[{"id":k,"demand":p['quantity']*N,"orientation":{"rotation":{"mode":"continuous"}},"shape":{"type":"simple_polygon","data":p['vertices']+[p['vertices'][0]]}} for k,p in enumerate(d['pieces'])]
    nm=f"c{i}_{N}"; json.dump({"name":nm,"min_item_separation":1.0005,"items":items,"strip_height":float(d.get('W',1500))},open(f'sp_{nm}.json','w'))
    subprocess.run(['/home/user/sparrow/target/release/sparrow','-i',f'/home/user/exp/sp_{nm}.json','-t',str(T),'-s','1','--workers','2'],cwd='/home/user/sparrow',stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    L=json.load(open(f'/home/user/sparrow/output/final_{nm}.json'))['solution']['strip_width']
    subprocess.run(['/home/user/mihu_wt/solver_cpp/bin/nest',f'/home/user/ds/train/set_{i:06d}.json',f'/home/user/exp/on_{nm}.json','--sets',str(N),'--time',str(T),'--quiet','--report',f'/home/user/exp/rn_{nm}.json','--threads','2'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    r=json.load(open(f'/home/user/exp/rn_{nm}.json'))
    w.writerow([i,N,round(L,2),r['length'] if r['status']=='ok' else '']); print(i,L,r['length'],flush=True)
