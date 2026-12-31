"""v29 experimental strategy; never scores actual opponent hidden identities."""
import random,math,collections as C,inspect,dataclasses

def prepare(lab):
    src=inspect.getsource(lab.pick)
    a=src.index(' return max(')
    src=src[:a].replace('def pick(', 'def ranked(')+' return [(a,val(a)) for a in e.get_legal_actions(s,RULES,cards) if not (a.kind=="PLAY" and a.card_id==excluded_play)]\n'
    ns=dict(vars(lab));exec(src,ns);return ns['ranked']

class Policy:
    def __init__(self,r,own,own_class,opp_class,pool,seed,beam=3,depth=3,budget=48):
        self.r=r;self.e=r.E;self.cards=r.CARDS
        self.own=list(own);self.own_class=own_class;self.opp_class=opp_class
        self.pool=[C.Counter(x['legalized']) for x in pool if x['class']==opp_class]
        self.rng=random.Random(seed);self.ranked=prepare(r.LAB)
        self.beam=beam;self.depth=depth;self.budget=budget
        self.public=[C.Counter(),C.Counter()];self.trace=[];self.nodes=0;self.errors=0
        self.role_cache={}
    def observe(self,p,a):
        if a.kind=='PLAY':self.public[p][str(a.card_id)]+=1
    def role(self,cid):
        k=str(cid)
        if k not in self.role_cache:
            c=self.cards[cid]; ef=c.effects;ops={str(o[0]) for xs in ef.get('exact_ops',{}).values() if isinstance(xs,list) for o in xs if isinstance(o,(tuple,list)) and o}
            removal=bool({'destroy_target','banish_target','dmg_enemy_follower','fused_aoe'}&ef.keys() or any('enemy' in v or 'target_destroy' in v or 'target_damage' in v for v in ops))
            heal=bool({'heal_leader','entry_heal_leader','end_heal'}&ef.keys() or 'heal' in ops)
            burst=bool('storm' in c.keywords or ef.get('dmg_enemy_leader') or ops&{'enemy_face','self_storm','enemy_aoe_face','enemy_random_face','highlander_storm'})
            setup=bool(ef.get('boost_cost') or ef.get('boost_value') or ef.get('discount_own_hand') or ops&{'pp_max','boost_hand','pp_heal','highlander_draw','draw_filtered'})
            self.role_cache[k]=(removal,heal,burst,setup)
        return self.role_cache[k]
    def mulligan(self,s,p):
        hand=s.players[p].hand;kept=[];early=[]
        fast=self.opp_class in ('ロイヤル','ナイトメア','エルフ')
        for i,k in enumerate(hand):
            c=self.cards[k];cost=self.e.effective_cost(k,self.cards)
            if cost<=2 and (c.kind=='follower' or self.role(k)[3] or (fast and self.role(k)[0])):early.append(i)
        for i,k in enumerate(hand):
            c=self.cards[k];cost=self.e.effective_cost(k,self.cards)
            rem,heal,burst,setup=self.role(k)
            if i in early or (cost<=3 and (c.kind=='follower' or (fast and rem) or setup)):kept.append(i)
            elif cost==4 and early and (setup or (p==1 and fast and rem)):kept.append(i)
            elif cost>=5 and early and setup and c.effects.get('boost_cost') and self.own_class=='ウィッチ':kept.append(i)
        cnt=C.Counter();keep=set()
        for i in kept:
            cnt[str(hand[i])]+=1
            if cnt[str(hand[i])]<=2:keep.add(i)
        mask=sum(1<<i for i in range(len(hand)) if i not in keep)
        self.trace.append({'mulligan':mask,'keep':[str(hand[i]) for i in sorted(keep)],'reason':'初動、先後、対面の速度、除去/展開、組合せ、重複'})
        return mask
    def hypothesis(self,s,p,seed):
        rr=random.Random(seed);enemy=s.players[1-p];me=s.players[p];played=self.public[1-p]
        def w(d):return math.exp(-min(16,sum(max(0,n-d[k])*1.0 for k,n in played.items())))
        hyp=rr.choices(self.pool,weights=[w(x) for x in self.pool])[0] if self.pool else C.Counter(self.own)
        def remaining(h,history,known):
            c=h.copy();c.subtract(history);c.subtract(C.Counter(str(k) for k in known));return list((+c).elements())
        def fit(xs,n,fallback):
            rr.shuffle(xs);return xs[:n]+rr.choices(fallback or self.own,k=max(0,n-len(xs)))
        od=fit(remaining(C.Counter(self.own),self.public[p],me.hand),len(me.deck),self.own)
        hidden=fit(remaining(hyp,played,[]),len(enemy.deck)+len(enemy.hand),list(hyp.elements()))
        players=[None,None]
        players[p]=dataclasses.replace(me,deck=od).clone()
        players[1-p]=dataclasses.replace(enemy,deck=hidden[:len(enemy.deck)],hand=hidden[len(enemy.deck):],deck_name='sampled').clone()
        return dataclasses.replace(s,players=players,deck_shuffle_seed=rr.getrandbits(128),deck_shuffle_seq=0,effect_rng_seq=0,pending_effects=[],effect_trace=[])
    def value(self,s,p):
        if s.phase=='DONE':return 10000 if s.winner==p else -10000 if s.winner==1-p else -20
        me,op=s.players[p],s.players[1-p]
        def board(q):
            return sum(.88*f.atk+.46*f.hp+.8*('ward' in f.keywords)+.7*('barrier' in f.keywords)+.4*('stealth' in f.keywords)-.22*f.attacks_this_turn for f in q.board)+.75*len(q.amulets)
        def res(q):return .68*len(q.hand)+.8*q.evo_points+1.8*q.super_evo_points+.6*q.extra_pp_total+.3*q.max_pp+.22*len(q.crests)+.18*q.combo
        def threat(q,defender):
            atk=sum(f.atk*(2 if f.attack_limit>1 else 1) for f in q.board if not f.no_attack and not f.crest_attack_lock)
            ward=sum(f.hp for f in defender.board if 'ward' in f.keywords)
            return max(0,atk-ward)
        v=1.25*(me.hp-op.hp)+board(me)-board(op)+res(me)-res(op)
        risk=threat(op,me);v-=max(0,risk-me.hp+4)*2.0;v+=max(0,threat(me,op)-op.hp+2)*.6
        if s.current_player==p:v+=.2*me.pp
        v+=sum(.16*sum(self.role(k)) for k in me.hand)
        if me.hp<=5:v-=2.0
        return v
    def rank(self,s,legal):
        try:scores=dict(self.ranked(s,self.cards,None))
        except Exception:scores={}
        out=[];p=s.current_player;me,op=s.players[p],s.players[1-p]
        for a in legal:
            v=scores.get(a,-2)
            if a.kind=='PLAY':
                rem,heal,burst,setup=self.role(a.card_id)
                if rem and not op.board:v-=3
                if heal and me.hp>=19:v-=1
                if burst and op.hp>12 and not op.board and self.cards[a.card_id].kind=='spell':v-=1
                if setup and s.turn<=5:v+=1.1
            if a.kind in ('EVO','SUPER_EVO') and not op.board and op.hp>8:v-=1.5
            if a.kind=='END_TURN':v+=.05
            if a.kind=='CANCEL_EXTRA_PP':v=-100000
            out.append((v,a))
        return sorted(out,key=lambda z:z[0],reverse=True)
    def choose(self,s,excluded=None):
        p=s.current_player;actual=[a for a in self.e.get_legal_actions(s,self.r.RULES,self.cards) if a.kind!='CANCEL_EXTRA_PP' and not(a.kind=='PLAY' and a.card_id==excluded)]
        seed=self.rng.getrandbits(64);root=self.hypothesis(s,p,seed)
        n=0;errors=0;candidates=[]
        def apply(x,a):
            nonlocal n,errors
            if n>=self.budget:return None
            n+=1;y=x.clone()
            try:self.e.step(y,a,self.r.RULES,self.cards);self.r.invariant(y);return y
            except Exception:errors+=1;return None
        ranked=self.rank(root,actual)
        if not ranked:raise ValueError('no legal action')
        take=[a for _,a in ranked[:self.beam+1]]
        for typ in ('END_TURN','ATTACK','EVO','SUPER_EVO','EXTRA_PP','FUSE','ACT'):
            a=next((a for _,a in ranked if a.kind==typ),None)
            if a is not None and a not in take and len(take)<self.beam+4:take.append(a)
        frontier=[]
        for a in take:
            y=apply(root,a)
            if y is not None:frontier.append((self.value(y,p),y,[a]))
        for _ in range(max(0,self.depth-1)):
            new=[]
            for v,x,path in sorted(frontier,key=lambda z:z[0],reverse=True)[:self.beam]:
                if x.phase!='MAIN' or x.current_player!=p:new.append((v,x,path));continue
                al=self.rank(x,[a for a in self.e.get_legal_actions(x,self.r.RULES,self.cards) if a.kind!='CANCEL_EXTRA_PP'])
                for _,a in al[:self.beam]:
                    y=apply(x,a)
                    if y is not None:new.append((self.value(y,p),y,path+[a]))
            if new:frontier+=new
            if n>=self.budget-10:break
        best={}
        for v,x,path in sorted(frontier,key=lambda z:z[0],reverse=True):
            if path[0] in best:continue
            best[path[0]]=(v,x,path)
        for v,x,path in sorted(best.values(),key=lambda z:z[0],reverse=True)[:self.beam]:
            y=x;reply=[]
            if y.phase=='MAIN' and y.current_player==p:
                end=next(a for a in self.e.get_legal_actions(y,self.r.RULES,self.cards) if a.kind=='END_TURN')
                y=apply(y,end)
            if y is not None:
                for _ in range(5):
                    if y.phase!='MAIN' or y.current_player==p:break
                    al=self.rank(y,self.e.get_legal_actions(y,self.r.RULES,self.cards))
                    if not al:break
                    a=al[0][1];z=apply(y,a)
                    if z is None:break
                    y=z;reply.append(a.kind+':'+a.card_id)
                if y.phase=='MAIN' and y.current_player!=p:
                    end=next(a for a in self.e.get_legal_actions(y,self.r.RULES,self.cards) if a.kind=='END_TURN')
                    z=apply(y,end)
                    if z is not None:y=z
                future_v=self.value(y,p)
                if y.phase=='MAIN' and y.current_player==p:
                    al=self.rank(y,self.e.get_legal_actions(y,self.r.RULES,self.cards))
                    if al:
                        z=apply(y,al[0][1])
                        if z is not None:future_v=max(future_v,self.value(z,p))
                score=.55*v+.45*future_v
                candidates.append((score,path[0],path,reply))
        if candidates:score,a,path,reply=max(candidates,key=lambda z:z[0])
        elif frontier:score,_,path=max(frontier,key=lambda z:z[0]);a=path[0];reply=[]
        else:score,a=ranked[0];path=[a];reply=[]
        self.nodes+=n;self.errors+=errors
        self.trace.append({'policy':'シャドバAI改','turn':s.turn,'pp':s.players[p].pp,'action':dataclasses.asdict(a),'why':'現在価値、PP/進化、手札役割、危険打点、同ターン候補、仮想相手の応手・次の一手を比較','score':score,'plan':[dataclasses.asdict(k) for k in path],'reply':reply,'publicOpponentPlayed':dict(self.public[1-p]),'nodes':n,'sampleErrors':errors,'seed':seed,'candidateScores':[(dataclasses.asdict(k),round(v,3)) for v,k,_,_ in candidates]})
        return a
