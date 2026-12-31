"""シャドバAI改・大会品質試験。時間制限は実測、sleep禁止。"""
import random,time,math,dataclasses,collections as C
from strategic_policy import Policy
class AdaptiveAllLegalCandidate(Policy):
    def __init__(self,*args,turn_seconds=(58.0,73.0),sample_min=3,beam_max=24,depth_max=10,**kw):
        super().__init__(*args,**kw)
        self.turn_seconds=turn_seconds;self.sample_min=sample_min;self.beam_max=beam_max;self.depth_max=depth_max
        self.turnKey=None;self.turnDeadline=None;self.turnAct=0;self.lastToggle=None
    def allocate(self,s,p,legal):
        key=(p,s.turn);now=time.monotonic()
        if key!=self.turnKey:
            self.turnKey=key;self.turnAct=0;self.lastToggle=None
            thr=self.r.RULES['evo_turn_first' if p==0 else 'evo_turn_second']
            self.turnDeadline=now+self.turn_seconds[int(s.turn>=thr)]
        self.turnAct+=1
        rem=max(0,self.turnDeadline-now)
        if len(legal)==1:return now
        likely=max(1,min(6,sum(a.kind in ('ATTACK','PLAY','ACT','FUSE','EVO','SUPER_EVO','EXTRA_PP','CANCEL_EXTRA_PP') for a in legal)))
        quota=rem*max(.22,min(.55,2.0/likely))
        return min(self.turnDeadline,now+quota)
    def complexity(self,s,p,actions):
        me,op=s.players[p],s.players[1-p]
        def potential(q):
            return sum(max(0,f.atk)*max(1,f.attack_limit) for f in q.board if not f.no_attack and not f.crest_attack_lock)
        complexity=len(actions);kinds={a.kind for a in actions}
        near_lethal=op.hp<=potential(me)+6 or me.hp<=potential(op)+6 or min(me.hp,op.hp)<=8
        multi=any(a.hand_targets or a.board_targets or a.modes or (a.kind=='PLAY' and a.dst>=0) for a in actions)
        dangerous=near_lethal or complexity>=12 or len(me.board)+len(op.board)>=7 or ('SUPER_EVO' in kinds and 'ATTACK' in kinds)
        simple=(me.max_pp<=3 and complexity<=6 and len(me.board)+len(op.board)<=2 and min(me.hp,op.hp)>=14 and not multi and not ({'FUSE','EVO','SUPER_EVO','ACT'}&kinds) and not dangerous)
        return 'dangerous' if dangerous else 'simple' if simple else 'normal'
    def stable_early(self,level,candidates,score_sets,rounds,leaders,minimum_count):
        cfg={'simple':(6,3,.35,.25),'normal':(9,4,.70,None),'dangerous':(15,6,1.25,None)}
        n,window,gap,tie=cfg[level]
        if minimum_count<self.sample_min or len(rounds)<n or any(len(score_sets[a])<n for a in candidates):return False,None
        def util(a):
            xs=score_sets[a][-n:];return .8*sum(xs)/len(xs)+.2*min(xs)
        sorted_a=sorted(candidates,key=util,reverse=True);best=sorted_a[0]
        if len(sorted_a)==1:return True,'single_selectable_after_cycle_guard'
        if len(leaders)<window or any(a!=best for a in leaders[-window:]):return False,None
        if level=='dangerous' and min(score_sets[best][-n:])<=-9000:return False,None
        if min(score_sets[best][-n:])>=9000:return True,'sampled_terminal_win_all_recent_worlds'
        if any(max(score_sets[a][-n:])>=9000 for a in candidates):return False,None
        ds=[[a-b for a,b in zip(score_sets[best][-n:],score_sets[k][-n:])]for k in sorted_a[1:]]
        if all(sum(d)/n>=gap and sum(x>=0 for x in d)>=math.ceil(.8*n) and min(d)>=-gap for d in ds):return True,'consistent_advantage'
        if tie is not None and all(max(abs(x)for x in d)<=tie for d in ds):return True,'near_equivalent_low_risk'
        return False,None
    def choose(self,s,excluded=None):
        p=s.current_player;raw=[a for a in self.e.get_legal_actions(s,self.r.RULES,self.cards) if not(a.kind=='PLAY' and a.card_id==excluded)]
        actual=raw
        if not actual:raise ValueError('no legal action')
        start=time.monotonic();deadline=self.allocate(s,p,actual);seed=self.rng.getrandbits(64);rr=random.Random(seed);branch_rng=random.Random(seed);level=self.complexity(s,p,actual);stable_reason=None;leaders=[]
        nodes=errors=0;rounds=[];score_sets=C.defaultdict(list);best_plans={}
        def apply(x,a):
            nonlocal nodes,errors
            if time.monotonic()>=deadline:return None
            nodes+=1;y=x.clone()
            try:self.e.step(y,a,self.r.RULES,self.cards);self.r.invariant(y);return y
            except Exception:errors+=1;return None
        def legal(x):
            al=self.e.get_legal_actions(x,self.r.RULES,self.cards)
            return al
        def beam_line(y,path,depth,width):
            frontier=[(self.value(y,p),y,path)];allbest=frontier[0]
            for _ in range(depth-1):
                if time.monotonic()>=deadline:return None
                out=[]
                for v,x,h in frontier:
                    if x.phase!='MAIN' or x.current_player!=p:out.append((v,x,h));continue
                    ll=legal(x);branch_rng.shuffle(ll)
                    for _,a in self.rank(x,ll)[:width]:
                        if h and h[-1].kind in ('EXTRA_PP','CANCEL_EXTRA_PP') and a.kind in ('EXTRA_PP','CANCEL_EXTRA_PP'):continue
                        z=apply(x,a)
                        if z is None:
                            if time.monotonic()>=deadline:return None
                            continue
                        out.append((self.value(z,p),z,h+[a]))
                if not out:break
                branch_rng.shuffle(out);frontier=sorted(out,key=lambda z:z[0],reverse=True)[:width]
                if frontier[0][0]>allbest[0]:allbest=frontier[0]
            ends=[]
            for v,x,h in frontier+[allbest]:
                if time.monotonic()>=deadline:return None
                if x.phase=='MAIN' and x.current_player==p:
                    a=next(a for a in legal(x) if a.kind=='END_TURN');z=apply(x,a)
                    if z is None:continue
                    x=z;h=h+[a]
                ends.append((self.value(x,p),x,h))
            return max(ends,key=lambda z:z[0]) if ends else None
        def rollout(x):
            reply=[]
            for pass_no in range(2):
                if x.phase!='MAIN':break
                pid=x.current_player
                for _ in range(24):
                    if x.phase!='MAIN' or x.current_player!=pid:break
                    if time.monotonic()>=deadline:return None
                    ll=legal(x);branch_rng.shuffle(ll)
                    if reply and reply[-1][0]==pid and reply[-1][1] in ('EXTRA_PP','CANCEL_EXTRA_PP'):ll=[a for a in ll if a.kind not in ('EXTRA_PP','CANCEL_EXTRA_PP')] or ll
                    a=self.rank(x,ll)[0][1]
                    z=apply(x,a)
                    if z is None:return None
                    x=z;reply.append((pid,a.kind,a.card_id))
                if x.phase=='MAIN' and x.current_player==pid:
                    end=next(a for a in legal(x) if a.kind=='END_TURN');z=apply(x,end)
                    if z is None:return None
                    x=z;reply.append((pid,'END_TURN',''))
            return self.value(x,p),reply
        root=self.hypothesis(s,p,seed)
        roots=self.rank(root,actual);fallback=roots[0][1]
        minimum=[];minimumSets=C.defaultdict(list)
        if len(actual)==1:
            chosen=actual[0];reason='唯一の合法行動'
        else:
            candidates=[a for _,a in roots];roundnum=0
            # First: all-legal-root comparison, common samples, no partial bias.
            for j in range(self.sample_min):
                sampleSeed=rr.getrandbits(64);base=self.hypothesis(s,p,sampleSeed);order=candidates.copy();rr.shuffle(order);res={}
                for a in order:
                    x=apply(base,a)
                    if x is None:break
                    res[a]=self.value(x,p)
                full=len(res)==len(order)
                minimum.append({'sampleSeed':sampleSeed,'complete':full,'tested':len(res),'requested':len(order),'scores':[(dataclasses.asdict(a),round(v,4)) for a,v in res.items()]})
                if not full:break
                for a,v in res.items():minimumSets[a].append(v)
            while time.monotonic()<deadline:
                roundseed=rr.getrandbits(64);base=self.hypothesis(s,p,roundseed)
                depth=min(self.depth_max,2+roundnum//self.sample_min)
                width=min(self.beam_max,2+roundnum//self.sample_min)
                order=list(candidates);rr.shuffle(order);results={}
                for a in order:
                    branch_rng.seed(roundseed ^ 0x98452c)
                    x=apply(base,a)
                    if x is None:
                        if time.monotonic()>=deadline:break
                        continue
                    cut=beam_line(x,[a],depth,width)
                    if cut is None:break
                    v,y,path=cut;rr2=rollout(y)
                    if rr2 is None:break
                    future,reply=rr2;sc=.55*v+.45*future
                    results[a]=(sc,path,reply)
                full=len(results)==len(order)
                rounds.append({'sampleSeed':roundseed,'depth':depth,'width':width,'complete':full,'tested':len(results),'requested':len(order),'scores':[(dataclasses.asdict(a),round(z[0],4)) for a,z in results.items()]})
                if not full:break
                for a,(sc,path,reply) in results.items():score_sets[a].append(sc);best_plans[a]=(path,reply)
                roundnum+=1
                selectable_round=[a for a in candidates if not(self.lastToggle and a.kind in ('EXTRA_PP','CANCEL_EXTRA_PP'))] or candidates
                def current_util(a):
                    xs=score_sets[a];return .8*sum(xs)/len(xs)+.2*min(xs)
                leaders.append(max(selectable_round,key=current_util))
                done,why=self.stable_early(level,selectable_round,score_sets,rounds,leaders,sum(q['complete'] for q in minimum))
                if done:stable_reason=why;break
                if len(order)==1:break
            def mean(a):return sum(score_sets[a])/len(score_sets[a]) if score_sets[a] else -1e9
            def utility(a):
                xs=score_sets[a]
                if not xs:return -1e9
                if stable_reason:xs=xs[-{'simple':6,'normal':9,'dangerous':15}[level]:]
                return .8*sum(xs)/len(xs)+.2*min(xs)
            selectable=[a for a in candidates if not(self.lastToggle and a.kind in ('EXTRA_PP','CANCEL_EXTRA_PP'))] or candidates
            if roundnum:
                chosen=max(selectable,key=utility);reason='共通仮想相手ケースで各合法候補の期待値・低結果・次ターンを比較'
            elif minimumSets:chosen=max(selectable,key=lambda a:sum(minimumSets[a])/len(minimumSets[a]));reason='全候補最低比較済み・深探索は不足'
            else:chosen=next(a for _,a in roots if a in selectable);reason='時間内の共通比較未完了、合法性確認済み暫定手・品質監査対象'
        assert chosen in actual
        # Direct inversion without intermediate game action recreates an already considered state.
        # Both actions were still included in the root comparison.
        self.lastToggle=chosen.kind if chosen.kind in ('EXTRA_PP','CANCEL_EXTRA_PP') else None
        self.nodes+=nodes;self.errors+=errors
        vals=[(dataclasses.asdict(a),round(sum(xs)/len(xs),4)) for a,xs in score_sets.items() if xs]
        plan,reply=best_plans.get(chosen,([chosen],[]))
        winning=[dataclasses.asdict(a) for a,x in score_sets.items() if x and max(x)>=9000]
        self.trace.append({'policy':'未採用・適応型全合法手比較候補','complexity':level,'adaptiveStopReason':stable_reason or ('forced' if len(actual)==1 else 'time_or_unfinished'),'stableEarly':bool(stable_reason),'decisionBudgetSeconds':max(0,deadline-start),'turn':s.turn,'pp':s.players[p].pp,'selfHP':s.players[p].hp,'oppHP':s.players[1-p].hp,'action':dataclasses.asdict(chosen),'why':reason,'reasonNotes':'実際の秘密手札・山札・乱数は読まず共通ケースで比較','plan':[dataclasses.asdict(a) for a in plan],'reply':reply,'publicOpponentPlayed':dict(self.public[1-p]),'nodes':nodes,'sampleErrors':errors,'seed':seed,'candidateScores':vals,'allLegalCount':len(actual),'allLegalCountRaw':len(raw),'omittedToggleCount':len(raw)-len(actual),'cycleGuard':bool(self.lastToggle),'minimumComparisonRounds':minimum,'comparisonRounds':rounds,'completeSamples':sum(q['complete'] for q in rounds),'sampledWinningCandidates':winning,'possibleMissedLethal':chosen.kind=='END_TURN' and bool(winning),'decisionSeconds':time.monotonic()-start,'remainingTurnSeconds':max(0,self.turnDeadline-time.monotonic()),'qualityInsufficient':len(actual)>1 and (sum(q['complete'] for q in rounds)<self.sample_min or sum(q['complete'] for q in minimum)<self.sample_min)})
        return chosen
