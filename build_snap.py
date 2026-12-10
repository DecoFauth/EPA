import json,sys
slug,league,season,sid,col=sys.argv[1:6]
S={k:[] for k in ["goals","goal_assist","expected_goals","expected_assists","mins_played","total_tackle","effective_clearance","outfielder_block","interception"]}
dp={}
def f(x): return float(x) if x!='' else None
for l in open(f'{slug}_players.txt',encoding='utf-8'):
    p=l.rstrip('\n').split('|')
    if len(p)<14: continue
    pid,name,tid,pos,g,a,xg,xa,mn,tk,cl,bl,it,dc=p[:14]
    base=dict(id=int(pid),name=name,teamId=int(tid),position=int(pos),mp=0,min=int(float(mn or 0)))
    def add(k,v,key='statValue'):
        if v!='': S[k].append({**base,'statValue':float(v) if key=='statValue' else 0,'substatValue':float(v) if key=='substatValue' else 0})
    add('goals',g);add('goal_assist',a);add('expected_goals',xg);add('expected_assists',xa);add('mins_played',mn)
    if dc=='1':
        dp[pid]={'tkl':float(tk or 0),'clearances':float(cl or 0),'blocks':float(bl or 0),'interceptions':float(it or 0)}
    else:
        add('total_tackle',tk,'substatValue');add('effective_clearance',cl,'substatValue');add('outfielder_block',bl,'substatValue');add('interception',it,'substatValue')
table=[]
for l in open(f'{slug}_table.txt',encoding='utf-8'):
    i,tid,n,pl,w,d,lo,sc,pts=l.strip().split('|')
    table.append(dict(name=n,shortName=n,id=int(tid),played=int(pl),wins=int(w),draws=int(d),losses=int(lo),scoresStr=sc,pts=int(pts),idx=int(i)))
ids=[t['id'] for t in table];nm={t['id']:t['name'] for t in table}
res=[l.strip().split('|') for l in open(f'{slug}_results.txt')]
M=[];seen=set()
for h,a,s in res:
    h,a=int(h),int(a);seen.add((h,a))
    M.append(dict(id=f'{h}-{a}',home=dict(id=str(h),name=nm[h]),away=dict(id=str(a),name=nm[a]),status=dict(finished=True,cancelled=False,scoreStr=s.replace('-',' - '))))
for h in (ids if len(sys.argv)<7 else []):
    for a in ids:
        if h!=a and (h,a) not in seen:
            M.append(dict(id=f'{h}-{a}',home=dict(id=str(h),name=nm[h]),away=dict(id=str(a),name=nm[a]),status=dict(finished=False,cancelled=False,scoreStr='')))
snap=dict(league=int(league),seasonName=season,seasonId=int(sid),collectedAt=col,stats=S,defense_from_player_page=dp,overview=dict(table=[dict(data=dict(table=dict(all=table)))],fixtures=dict(allMatches=M),details={}))
json.dump(snap,open(f'{slug}_snap.json','w'),ensure_ascii=False)
print({k:len(v) for k,v in S.items()},len(dp),len(M),sum(1 for m in M if m['status']['finished']))
