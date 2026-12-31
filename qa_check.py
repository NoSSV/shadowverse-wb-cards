"""Exact copied QA recomputation, no policy execution."""
import math,collections as C
Q=("insufficientDecisions","possibleMissedLethal","overBudgetTurns","omittedToggleCount")
def qcheck(g,qa,el,rules,rr):
 acts=g['actions'];assert len(acts)==g['steps']+2 and [x['player'] for x in acts[:2]]==[0,1]
 assert all('mulligan' in x and type(x['mulligan']) is int and 0<=x['mulligan']<=15 for x in acts[:2])
 assert [x['seed'] for x in acts[:2]]==[rr.getrandbits(63),rr.getrandbits(63)]
 s=C.Counter();tm=C.defaultdict(float);played=[C.Counter(),C.Counter()];deficient=[]
 for x in acts[2:]:
  d=x['decision'];p=x['player'];turn=x['turn'];a=x['action']
  assert d.get('roleStatus')=='installed' and (type(turn) is int and turn>0) and p in (0,1)
  assert isinstance(d.get('decisionSeconds'),(int,float)) and math.isfinite(d['decisionSeconds']) and d['decisionSeconds']>=0
  s['decisions']+=1;s['stableEarly']+=int(d.get('stableEarly',False));s['forced']+=int(d.get('adaptiveStopReason')=='forced');s['legalCandidates']+=d.get('allLegalCountRaw',d.get('allLegalCount',0));s['omittedToggleCount']+=d.get('omittedToggleCount',0);s['completeSamples']+=d.get('completeSamples',0);s['minimumCompleteSamples']+=sum(x.get('complete',False) for x in d.get('minimumComparisonRounds',[]));s['possibleMissedLethal']+=int(d.get('possibleMissedLethal',False))
  if d.get('qualityInsufficient'):
   s['insufficientDecisions']+=1;deficient.append({'turn':turn,'pid':p,'legal':d.get('allLegalCount'),'completeSamples':d.get('completeSamples'),'seconds':d.get('decisionSeconds'),'why':d.get('why')})
  tm[(p,turn)]+=d.get('decisionSeconds',0)
  if a['kind']=='PLAY':played[p][str(a['card_id'])]+=1
 s['overBudgetTurns']=sum(tsec>(58,73)[int(t>=rules['evo_turn_first' if p==0 else 'evo_turn_second'])]+.05 for (p,t),tsec in tm.items())
 s['measuredTurns']=len(tm);s['decisionSeconds']=sum(tm.values())
 for k,v in s.items():
  assert qa.get(k,0)==v,(g['idx'],k,qa.get(k,0),v)
 assert g['quality']['turnSeconds']==[{'pid':p,'turn':t,'seconds':v} for (p,t),v in tm.items()]
 assert g['quality']['deficient']==deficient and g['played']==[dict(p) for p in played]
 assert g['steps']==s['decisions'] and g['branches']==sum(x['decision']['nodes'] for x in acts[2:]) and g['branchErrors']==sum(x['decision']['sampleErrors'] for x in acts[2:])
 assert bool(el)==(not any(s[k] for k in Q) and g['branchErrors']==0)
 return s
