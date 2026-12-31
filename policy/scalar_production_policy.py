"""Approved scalar-v2 evaluator, exact extracted definitions; no learned prior.
The subclass is bound to the existing pinned adaptive search, not a new search policy."""
import ast,hashlib
from pathlib import Path
from types import MappingProxyType
from strategic_policy import Policy
from adaptive_all_legal_candidate import AdaptiveAllLegalCandidate
HERE=Path(__file__).resolve().parent
CANDIDATE_SHA='232f4251118d7b4892596d94f305451e0804ed66805852e6ac719a08053097c9'
def file_sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify_source():
    assert file_sha(HERE/'scalar_v2_reviewed.py')==CANDIDATE_SHA
    assert file_sha(HERE/'strategic_policy.py')=='d6b7237c38afa15d2c0488d1112b9f280f9526deea7d429f0d15bcaee31cf40e'
    assert file_sha(HERE/'adaptive_all_legal_candidate.py')=='8634868cc73c035f7ca4705a88e90d4658fb55e485becdb6d2cb1fc61065e0f7'
    names={'board_terms','resources','ScalarMixin'}
    def nodes(p):return {n.name:ast.dump(n) for n in ast.parse(p.read_text(encoding='utf8')).body if getattr(n,'name',None) in names}
    assert len(nodes(HERE/'scalar_v2_reviewed.py'))==3 and nodes(HERE/'scalar_v2_reviewed.py')==nodes(Path(__file__))
verify_source()
def board_terms(q):
    """Retain builtin sum and the original per-follower arithmetic/iteration order."""
    if not q.board:
        return .75*len(q.amulets), 0, 0
    terms = []
    attack = ward = 0
    for f in q.board:
        guarded = "ward" in f.keywords
        terms.append(.88*f.atk + .46*f.hp + .8*guarded + .7*("barrier" in f.keywords)
                     + .4*("stealth" in f.keywords) - .22*f.attacks_this_turn)
        # These two accumulators are integral in the pinned engine.
        if not f.no_attack and not f.crest_attack_lock:
            attack += f.atk * (2 if f.attack_limit > 1 else 1)
        if guarded:
            ward += f.hp
    return sum(terms) + .75*len(q.amulets), attack, ward

def resources(q):
    return (.68*len(q.hand) + .8*q.evo_points + 1.8*q.super_evo_points
            + .6*q.extra_pp_total + .3*q.max_pp + .22*len(q.crests) + .18*q.combo)

class ScalarMixin:
    def value(self, s, p):
        if s.phase == "DONE" or self.role_status == "fallback":
            return super().value(s, p)
        me, op = s.players[p], s.players[1-p]
        ours, my_attack, my_ward = board_terms(me)
        theirs, their_attack, their_ward = board_terms(op)
        v = 1.25*(me.hp-op.hp) + ours - theirs + resources(me) - resources(op)
        risk = max(0, their_attack-my_ward)
        v -= max(0, risk-me.hp+4)*2.0
        v += max(0, max(0, my_attack-their_ward)-op.hp+2)*.6
        if s.current_player == p:
            v += .2*me.pp
        if self._weights is None:  # one-pass-only ablation
            v += sum(.16*sum(self.role(k)) for k in me.hand)
        else:
            try:
                v += sum(map(self._weights.__getitem__, me.hand))
            except (TypeError, KeyError, AttributeError):
                self.role_status = "fallback"
                return super().value(s, p)
        if me.hp <= 5:
            v -= 2.
        return v
class ScalarPolicy(ScalarMixin,AdaptiveAllLegalCandidate):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        # Same immutable scalar weights as RoleTable.build/install, freshly built on pinned cards.
        scratch=Policy.__new__(Policy);scratch.cards=self.cards;scratch.role_cache={}
        rows=tuple((str(cid),Policy.role(scratch,cid)) for cid in sorted(self.cards))
        assert len(rows)==len(self.cards) and {k for k,_ in rows}==set(self.cards)
        assert all(type(v) is tuple and len(v)==4 and all(type(x) is bool for x in v) for _,v in rows)
        self._weights=MappingProxyType({k:.16*sum(v) for k,v in rows})
        self.role_status='installed'
    def choose(self,*args,**kwargs):
        a=super().choose(*args,**kwargs)
        assert self.role_status=='installed','scalar role fallback: refuse production registration'
        return a
