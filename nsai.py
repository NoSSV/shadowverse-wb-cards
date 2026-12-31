import argparse,json,pathlib as P,hashlib,sys
sys.dont_write_bytecode=True
H=P.Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
def verify():
 m=json.loads((H/'MANIFEST.json').read_text());assert m['authority']=='HOLD_UNISSUED'
 for k,v in m['files'].items():
  p=H/k;assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(H);b=p.read_bytes();assert sha(b)==v['sha256'] and len(b)==v['bytes'],k
 d=json.loads((H/'data/decks.json').read_text());b=d['decks'];assert len(b)==52 and len(d['candidates'])==84 and len(d['main25'])==25 and len(d['opponentMain11'])==11
 assert len({x['candidateId'] for x in b})==52 and len({x['candidateId'] for x in d['candidates']})==84
 assert d['main25']==sorted(x['candidateId'] for x in b if x['role']=='main') and set(d['opponentMain11'])<=set(d['main25'])
 assert d['quality']==[58,73,3,24,10] and d['authority']=='HOLD_UNISSUED'
 canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();assert sha(canon([x for x in b if x['role']=='main']))==d['mainLockSHA']
 seen=set();by={x['candidateId']:x for x in b}
 for x in b:
  c=x['legalized'];assert sum(c.values())==40 and all(type(n) is int and 1<=n<=3 for n in c.values());k=sha(canon(c));assert k not in seen;seen.add(k)
 for x in d['candidates']:
  c=x['cards'];assert by[x['baseId']]['role']=='ai' and sum(c.values())==40 and all(type(n) is int and 1<=n<=3 for n in c.values());k=sha(canon(c));assert k==x['mapSHA'] and k not in seen;seen.add(k)
  a=by[x['baseId']]['legalized'];assert {i:c.get(i,0)-a.get(i,0) for i in sorted(set(c)|set(a)) if c.get(i,0)!=a.get(i,0)}==x['delta']
 if m['scope']=='owner-private':
  import runtime as r
  from scalar_production_policy import verify_source,ScalarPolicy
  verify_source()
  def flat(c):return [k for k,n in sorted(c.items()) for _ in range(n)]
  for x in b:r.check_deck(flat(x['legalized']),x['class'])
  for x in d['candidates']:r.check_deck(flat(x['cards']),by[x['baseId']]['class'])
  p=ScalarPolicy(r,flat(b[0]['legalized']),b[0]['class'],b[1]['class'],b,123,turn_seconds=(58.,73.),sample_min=3,beam_max=24,depth_max=10);assert p.role_status=='installed'
  print('PASS owner-private: 518 legal cards, 52 fixed decks + 84 variants; pinned policy initialized; HOLD/no games')
 else:print('PASS public deck/manifest verification; owner runtime NOT included; HOLD/no games')
a=argparse.ArgumentParser();a.add_argument('command',choices=['verify','run','status']);args=a.parse_args()
if args.command=='verify':verify()
elif args.command=='status':print('HOLD: no authenticated assignment issued; zero external games')
else:print('HOLD: authenticated scheduler not implemented / no job assigned');sys.exit(3)
