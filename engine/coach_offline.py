from __future__ import annotations
import random
import sys
import itertools
import crest_engine as ce
import faith_engine as fe
import experimental_recovery
import amulet_engine as am
import bishop_count as bc
import spellcraft as sc
import witch_plus as wp
import royal_contracts as rc
import royal_nemesis_plus as rnp
import elf_neutral as en
import dragon_plus as dp
import silence_contracts as sl
import event_queue as eq
import generic_dragon as gd
import fusion
import own_bounce as ob
import pirate_contracts as pc
import royal_evidence as re
import nightmare_evidence
import nightmare_hand
import final_small
import newpack_support as p11
from extensions.neutral_elf_royal import contracts as ner
from extensions.neutral_elf_royal import additional as ner2
from extensions import witch_dragon as wd
from extensions.witch_dragon import extra_contracts as wd2
from extensions import lazuli as lazuli11
from extensions.neutral_elf_royal import advanced as adv11
from extensions.witch_dragon import barzent as bz11
from extensions.new_experimental import alice_jasper as aj11
import crystallize
import sys
import copy
import advanced_amulets as aa
import direct_summon as ds
from dataclasses import dataclass, field, replace
from typing import Dict, Any, List, Tuple, Optional

@dataclass
class CardDef:
    id: str
    name: str
    cost: int
    kind: str  # "follower" | "spell"
    atk: int
    hp: int
    keywords: Tuple[str, ...]
    effects: Dict[str, Any]


class _DeckCostFive(str):
    """Immutable card-ID occurrence with an effective cost of 5 in deck/hand."""
    __slots__ = ()


class _BaneToken(str):
    # The granted keyword belongs to this hand occurrence, not the definition.
    __slots__ = ()


class _Spellboosted(str):
    """A specific card occurrence; a copy's counters survive a hand-to-deck move."""
    __slots__ = ("count", "base_five")

    def __new__(cls, cid, count=0, base_five=False):
        ob = super().__new__(cls, str(cid))
        ob.count = count
        ob.base_five = base_five
        return ob


def occurrence_find(cid,cls):
    while cid is not None:
        if isinstance(cid,cls):return cid
        cid=getattr(cid,'origin',getattr(cid,'prior',getattr(cid,'original',None)))
    return None

def spellboost_count(cid):
    if isinstance(cid,_Spellboosted):return cid.count
    if hasattr(cid,'boost_count'):return cid.boost_count
    prior=getattr(cid,'origin',getattr(cid,'prior',getattr(cid,'original',None)))
    return spellboost_count(prior) if prior is not None else 0

def bane_granted(cid):
    return occurrence_find(cid,_BaneToken) is not None or bool(getattr(cid,'bane_granted',False))


class _HandCost(str):
    def __new__(cls,cid,cost,boost_count=None,bane_granted=None):
        obj=super().__new__(cls,cid)
        obj.cost=cost
        obj.origin=cid
        obj.boost_count=spellboost_count(cid) if boost_count is None else boost_count
        obj.bane_granted=globals()['bane_granted'](cid) if bane_granted is None else bane_granted
        return obj
    def __getnewargs__(self):
        return (self.origin,self.cost,self.boost_count,self.bane_granted)


class _EvolveTempCost(str):
    def __new__(cls, prior, discount=1):
        obj=super().__new__(cls,str(prior))
        obj.prior=prior;obj.origin=prior
        obj.discount=discount
        return obj
    def __getnewargs__(self):return (self.prior,self.discount)


def persistent_cost(cid,cards):
    """v25 permanent adjustments reference the underlying price, not temporary zero."""
    if cards.get('11173110') and cards['11173110'].effects.get('p11_v25_user_cost'):
        while (tmp:=occurrence_find(cid,lazuli11.TemporaryZero)) is not None:
            cid=lazuli11.expire_occurrence(sys.modules[__name__],cid,tmp.pid,tmp.turn)
    return effective_cost(cid,cards)

def set_persistent_cost(cid,cost,rules):
    # A later absolute set supersedes Lazuli's old duration-limited setting.
    if rules.get('user_rulings_v26'):
        while (tmp:=occurrence_find(cid,lazuli11.TemporaryZero)) is not None:
            cid=lazuli11.expire_occurrence(sys.modules[__name__],cid,tmp.pid,tmp.turn)
    return _HandCost(cid,cost)

def effective_cost(cid: str, card_db: Dict[str, CardDef]) -> int:
    if card_db.get('11173110') and card_db['11173110'].effects.get('p11_v25_user_cost') and occurrence_find(cid,lazuli11.TemporaryZero) is not None:return 0
    if isinstance(cid,lazuli11.TemporaryZero):return 0
    if isinstance(cid,_EvolveTempCost):return max(0,effective_cost(cid.prior,card_db)-cid.discount)
    if isinstance(cid,wp.HandGrant):return effective_cost(cid.prior,card_db)
    if isinstance(cid,(sc.HandBuff,gd.HandGrant)):return effective_cost(cid.origin,card_db)
    if isinstance(cid,_HandCost): return cid.cost
    if isinstance(cid,fusion.FusionCard): return effective_cost(cid.original,card_db)
    c = card_db[cid]
    if isinstance(cid, _DeckCostFive) or isinstance(cid, _Spellboosted) and cid.base_five:
        return 5  # A fixed setting resets earlier discounts.
    return max(0, c.cost - spellboost_count(cid)) if c.effects.get("boost_cost") else c.cost


def _boost_hand(p, count, cards):
    for i, cid in enumerate(p.hand):
        eff = cards[cid].effects
        if eff.get("boost_cost") or eff.get("boost_value"):
            p.hand[i]=_boosted_occurrence(cid,count,cards)

def _boosted_occurrence(cid,count,cards):
    eff=cards[cid].effects
    if isinstance(cid,lazuli11.TemporaryZero):
        return lazuli11.TemporaryZero(_boosted_occurrence(cid.prior,count,cards),cid.turn,cid.pid)
    if isinstance(cid,_EvolveTempCost):
        return _EvolveTempCost(_boosted_occurrence(cid.prior,count,cards),cid.discount)
    if isinstance(cid,_HandCost):
        return _HandCost(cid,max(0,cid.cost-count) if eff.get("boost_cost") else cid.cost,spellboost_count(cid)+count)
    if isinstance(cid,fusion.FusionCard):
        return fusion.FusionCard(_boosted_occurrence(cid.original,count,cards),cid.turn,cid.materials)
    if isinstance(cid,sc.HandBuff):return sc.HandBuff(_boosted_occurrence(cid.origin,count,cards),cid.atk,cid.hp)
    if isinstance(cid,gd.HandGrant):return gd.HandGrant(_boosted_occurrence(cid.origin,count,cards),cid.keyword)
    if isinstance(cid,wp.HandGrant):return wp.HandGrant(_boosted_occurrence(cid.prior,count,cards),cid.kw)
    return _Spellboosted(cid,spellboost_count(cid)+count,isinstance(cid,_DeckCostFive) or isinstance(cid,_Spellboosted) and cid.base_five)


def _reset_hand(state, pid, draw, cards, rules):
    p = state.players[pid]
    returned = len(p.hand)
    if returned:
        # Per official FAQ, a returned copy may be redrawn, retaining effects.
        p.deck.extend(p.hand)
        p.hand.clear()
        rng = random.Random(state.deck_shuffle_seed + state.deck_shuffle_seq)
        state.deck_shuffle_seq += 1
        rng.shuffle(p.deck)
    _draw_cards(state, pid, returned if draw == "returned" else draw, rules)


@dataclass
class Follower:
    uid: int
    card_id: str
    atk: int
    hp: int
    max_hp: int
    keywords: List[str]
    summoning_sick: bool = True
    attacked_this_turn: bool = False
    evolved: bool = False
    super_evolved: bool = False
    last_buff_heal_turn: int = -1
    wp_buff_turn: int = -1
    gd_temp_atk: int = 0
    royal_spell_turn: int = -1
    olmerio_step: int = 0
    attacks_this_turn: int = 0
    attack_limit: int = 1
    stealth_until_enemy_end: bool = False
    no_last_words: bool = False
    dead_trait: bool = False
    granted_respawn: int = 0
    fusion_used: bool = False
    owner: int = -1
    no_ability_destroy: bool = False
    damage_cap: int = 0
    no_attack: bool = False
    crest_attack_lock: bool = False
    crest_banish_own_end: bool = False
    crest_temp_attack_limit: int = 0
    crest_temp_no_attack: bool = False
    # Cast-instance spellboost count is battle state, not an incidental attribute.
    sc_play_boost: int = 0
    silenced: bool = False
    p11_gabriel_stage: int=0
    p11_attack_aoe: bool=False
    bz_granted_snowman: bool=False

    def field_effects(self,cards):
        effects=bz11.merge_traits(self,cards[self.card_id].effects)
        if not self.silenced:return effects
        return {k:v for k,v in effects.items() if k in ("class_name","official_tribes","artifact_type","dead_trait","puppet","snowman")}

    # Granted attack limitation is per follower occurrence, not CardDef.
    awakening_attack_lock: bool = False

    def clone(self) -> "Follower":
        # Keep every declared field on snapshots/replays, but isolate mutable keywords.
        return replace(self,keywords=list(self.keywords))


@dataclass
class PlayerState:
    deck_name: str
    deck: List[str]
    hand: List[str] = field(default_factory=list)
    board: List[Follower] = field(default_factory=list)
    hp: int = 20
    hp_cap: Optional[int] = None
    pp: int = 0
    max_pp: int = 0
    evo_points: int = 2
    super_evo_points: int = 2
    extra_pp_early: int = 0
    extra_pp_late: int = 0
    extra_pp_used_this_turn: bool = False
    extra_pp_pending: bool = False
    evo_used_this_turn: bool = False
    spells_played: int = 0
    combo: int = 0
    destroyed_puppets: int = 0
    grave: int = 0
    destroyed_followers: List[str] = field(default_factory=list)
    mulligan_done: bool = False
    prayers: int = 0
    vampy_crest_count: int = 0
    puppet_crest: bool = False
    artifact_types: set[str] = field(default_factory=set)
    sc_experiment_count: int = 0
    crests: Dict[str, Optional[int]] = field(default_factory=dict)
    crest_heal_ping: bool = False
    faith: Dict[str,int] = field(default_factory=dict)
    faith_purchase_counts: Dict[str,int] = field(default_factory=dict)
    draak_spawn_count: int = 0
    crest_play_used: set[str] = field(default_factory=set)
    crest_sequence: Dict[str,int] = field(default_factory=dict)
    ep_experimental_crest_step: int = 0
    amulets: List[am.Amulet] = field(default_factory=list)
    acts_this_turn: int = 0
    wp_act_turn: int = -1
    rally: int = 0
    rally_before_play: int = 0
    prior_face_attack: bool = False
    current_face_attack: bool = False
    evidence_acts_this_turn: int = 0
    played_costs: set[int] = field(default_factory=set)
    named_actions: Dict[Tuple[str,str],int] = field(default_factory=dict)
    destroyed_amulets: List[str] = field(default_factory=list)
    p11_damaged_this_turn: bool = False

    def extra_pp_available(self, turn: int) -> bool:
        if self.extra_pp_used_this_turn:
            return False
        if turn <= 5:
            return self.extra_pp_early > 0
        return self.extra_pp_late > 0

    @property
    def extra_pp_total(self) -> int:
        return self.extra_pp_early + self.extra_pp_late

    def clone(self) -> "PlayerState":
        return PlayerState(
            deck_name=self.deck_name,
            deck=list(self.deck),
            hand=list(self.hand),
            board=[f.clone() for f in self.board],
            hp=self.hp,
            hp_cap=self.hp_cap,
            pp=self.pp,
            max_pp=self.max_pp,
            evo_points=self.evo_points,
            super_evo_points=self.super_evo_points,
            extra_pp_early=self.extra_pp_early,
            extra_pp_late=self.extra_pp_late,
            extra_pp_used_this_turn=self.extra_pp_used_this_turn,
            extra_pp_pending=self.extra_pp_pending,
            evo_used_this_turn=self.evo_used_this_turn,
            spells_played=self.spells_played,
            combo=self.combo,
            destroyed_puppets=self.destroyed_puppets,
            grave=self.grave,
            destroyed_followers=list(self.destroyed_followers),
            mulligan_done=self.mulligan_done,
            prayers=self.prayers,
            vampy_crest_count=self.vampy_crest_count,
            puppet_crest=self.puppet_crest,
            artifact_types=set(self.artifact_types),
            sc_experiment_count=self.sc_experiment_count,
            crests=dict(self.crests),
            crest_heal_ping=self.crest_heal_ping,
            faith=dict(self.faith),
            faith_purchase_counts=dict(self.faith_purchase_counts),
            draak_spawn_count=self.draak_spawn_count,
            crest_play_used=set(self.crest_play_used),
            crest_sequence=dict(self.crest_sequence),
            ep_experimental_crest_step=self.ep_experimental_crest_step,
            amulets=[a.clone() for a in self.amulets],
            acts_this_turn=self.acts_this_turn,
            wp_act_turn=self.wp_act_turn,
            rally=self.rally,
            rally_before_play=self.rally_before_play,
            prior_face_attack=self.prior_face_attack,
            current_face_attack=self.current_face_attack,
            evidence_acts_this_turn=self.evidence_acts_this_turn,
            played_costs=set(self.played_costs),
            named_actions=dict(self.named_actions),
            destroyed_amulets=list(self.destroyed_amulets),
            p11_damaged_this_turn=self.p11_damaged_this_turn,
        )


@dataclass(frozen=True)
class Action:
    kind: str  # PLAY | ATTACK | EVO | SUPER_EVO | EXTRA_PP | END_TURN
    src: int = -1
    dst: int = -1
    card_id: str = ""
    modes: Tuple[int, ...] = ()
    hand_targets: Tuple[int, ...] = ()
    board_targets: Tuple[int, ...] = ()


@dataclass
class GameState:
    players: List[PlayerState]
    current_player: int = 0
    turn: int = 1
    phase: str = "MULLIGAN"  # MULLIGAN | MAIN | DONE
    winner: Optional[int] = None
    next_uid: int = 1
    deck_shuffle_seed: int = 0
    deck_shuffle_seq: int = 0
    effect_rng_seq: int = 0
    pending_effects: list[eq.Pending] = field(default_factory=list)
    draining_effects: bool = False
    effect_trace: list[tuple] = field(default_factory=list)

    def clone(self) -> "GameState":
        if self.draining_effects:raise RuntimeError("cannot snapshot a partially resolved effect")
        return GameState(
            players=[self.players[0].clone(), self.players[1].clone()],
            current_player=self.current_player,
            turn=self.turn,
            phase=self.phase,
            winner=self.winner,
            next_uid=self.next_uid,
            deck_shuffle_seed=self.deck_shuffle_seed,
            deck_shuffle_seq=self.deck_shuffle_seq,
            effect_rng_seq=self.effect_rng_seq,
            pending_effects=copy.deepcopy(self.pending_effects),
            draining_effects=self.draining_effects,
            effect_trace=list(self.effect_trace),
        )


def parse_database(data: Dict[str, Any]):
    rules = dict(data["rules"])
    card_db: Dict[str, CardDef] = {}
    for cid, c in data["cards"].items():
        card_db[cid] = CardDef(
            id=cid,
            name=str(c["name"]),
            cost=int(c["cost"]),
            kind=str(c["kind"]),
            atk=int(c.get("atk", 0)),
            hp=int(c.get("hp", 0)),
            keywords=tuple(c.get("keywords", [])),
            effects=dict(c.get("effects", {})),
        )
    decks: Dict[str, List[str]] = {}
    for dname, recipe in data["decks"].items():
        cards: List[str] = []
        for cid, count in recipe.items():
            if cid not in card_db:
                raise ValueError(f"デッキ「{dname}」に未定義カードID '{cid}' があります。")
            cards.extend([cid] * int(count))
        decks[dname] = cards
    return rules, card_db, decks


def _draw_cards(state: GameState, pid: int, count: int, rules: Dict[str, Any]):
    p = state.players[pid]
    for _ in range(count):
        if not p.deck:
            state.winner = 1 - pid
            state.phase = "DONE"
            return
        cid = p.deck.pop()
        if len(p.hand) < rules["max_hand"]:
            p.hand.append(cid)
        else:
            p.grave += 1


def new_game(
    rules: Dict[str, Any],
    deck0_name: str,
    deck0: List[str],
    deck1_name: str,
    deck1: List[str],
    seed: Optional[int] = None,
) -> GameState:
    rng = random.Random(seed)
    d0 = list(deck0)
    d1 = list(deck1)
    rng.shuffle(d0)
    rng.shuffle(d1)
    p0 = PlayerState(deck_name=deck0_name, deck=d0, hp=rules["max_hp"], extra_pp_early=0, extra_pp_late=0)
    p1 = PlayerState(deck_name=deck1_name, deck=d1, hp=rules["max_hp"], extra_pp_early=1, extra_pp_late=1)
    fe.initialize(p0);fe.initialize(p1)
    state = GameState(players=[p0, p1], current_player=0, turn=1, phase="MULLIGAN", deck_shuffle_seed=rng.getrandbits(128))
    opening = rules["opening_hand"]
    _draw_cards(state, 0, opening, rules)
    _draw_cards(state, 1, opening, rules)
    return state


def apply_mulligan(state: GameState, pid: int, replace_mask: int, rules: Dict[str, Any], seed: Optional[int] = None):
    p = state.players[pid]
    if p.mulligan_done:
        return
    rng = random.Random(seed)
    kept: List[str] = []
    returned: List[str] = []
    for i, cid in enumerate(p.hand):
        if (replace_mask >> i) & 1:
            returned.append(cid)
        else:
            kept.append(cid)
    p.hand = kept
    _draw_cards(state, pid, len(returned), rules)
    p.deck.extend(returned)
    rng.shuffle(p.deck)
    p.mulligan_done = True
    if state.players[0].mulligan_done and state.players[1].mulligan_done:
        state.phase = "MAIN"
        _start_turn(state, 0, rules)


# Official FAQ: EXPP may raise current PP to 11; while unused it can be toggled
# off, or automatically returned at the end of turn if at least 1 PP remains.
def activate_extra_pp(p,turn):
    if not p.extra_pp_available(turn):raise ValueError("EXPP unavailable")
    if turn<=5:p.extra_pp_early-=1
    else:p.extra_pp_late-=1
    p.extra_pp_used_this_turn=True
    p.extra_pp_pending=True
    p.pp+=1

def cancel_extra_pp(p,turn):
    if not p.extra_pp_pending or p.pp<1:raise ValueError("EXPP cannot be cancelled")
    if turn<=5:p.extra_pp_early+=1
    else:p.extra_pp_late+=1
    p.pp-=1
    p.extra_pp_pending=False
    p.extra_pp_used_this_turn=False

def spend_pp(p,n):
    if n<0 or p.pp<n:raise ValueError("PP payment unavailable")
    p.pp-=n
    if p.pp==0:p.extra_pp_pending=False

def recover_pp(p,n):
    # Retain a selected but unspent extra PP separately from the regular maximum.
    # Exact behavior when effect-based PP recovery interleaves with EXPP pending
    # is not independently confirmed in the official FAQ.
    p.pp=min(p.max_pp+int(p.extra_pp_pending),p.pp+n)

def _start_turn(state: GameState, pid: int, rules: Dict[str, Any], cards=None):
    if state.phase == "DONE":
        return
    state.current_player = pid
    p = state.players[pid]
    p.max_pp = min(10, p.max_pp + 1)
    p.pp = p.max_pp
    p.evo_used_this_turn = False
    p.combo = 0
    for player in state.players:player.p11_damaged_this_turn=False
    p.current_face_attack=False
    p.acts_this_turn = 0
    p.named_actions.clear()
    p.evidence_acts_this_turn = 0
    p.extra_pp_used_this_turn = False
    p.extra_pp_pending = False
    if state.turn>=6:p.extra_pp_early=0
    if p.vampy_crest_count:
        p.vampy_crest_count -= 1
    for f in p.board:
        f.summoning_sick = False
        f.attacked_this_turn = False
        f.attacks_this_turn = 0
    if cards is not None:ce.start_turn(sys.modules[__name__],state,pid,cards,rules)
    if cards is not None and state.phase!='DONE':am.start_turn(sys.modules[__name__],state,pid,cards,rules)
    if cards is not None:eq.drain(sys.modules[__name__],state,cards,rules)
    if state.phase!='DONE':_draw_cards(state, pid, 1, rules)


def can_attack(f: Follower) -> bool:
    if "royal_attack_lock" in f.keywords:return False
    if f.no_attack or f.crest_attack_lock or f.crest_temp_no_attack:return False
    if (f.attacked_this_turn and max(1,f.attacks_this_turn)>=max(f.attack_limit,f.crest_temp_attack_limit)):
        return False
    if not f.summoning_sick:
        return True
    return f.evolved or ("rush" in f.keywords) or ("storm" in f.keywords)


def can_evo(state: GameState, pid: int, rules: Dict[str, Any]) -> bool:
    p = state.players[pid]
    thr = rules["evo_turn_first"] if pid == 0 else rules["evo_turn_second"]
    return (not p.evo_used_this_turn) and p.evo_points > 0 and state.turn >= thr and len(p.board) > 0


def can_super_evo(state: GameState, pid: int, rules: Dict[str, Any]) -> bool:
    p = state.players[pid]
    thr = rules["super_evo_turn_first"] if pid == 0 else rules["super_evo_turn_second"]
    return (not p.evo_used_this_turn) and p.super_evo_points > 0 and state.turn >= thr and len(p.board) > 0


def _cleanup_board(state: GameState, cards, rules, *, destroyed_amulets=()):
    dead=[];banished=[]
    for pid in (state.current_player,1-state.current_player):
        p=state.players[pid]
        for f in p.board:
            if f.hp<=0 and f.field_effects(cards).get("banish_on_leave"):
                banished.append((pid,f))
            if f.hp<=0 and not f.field_effects(cards).get("banish_on_leave"):
                p.grave+=1
                p.destroyed_followers.append(f.card_id)
                if not f.no_last_words or f.granted_respawn:dead.append((pid,f))
        p.board=[f for f in p.board if f.hp>0]
    def finish():
        scores=[p.hp for p in state.players]
        if state.phase=='DONE': return True
        if min(scores)<=0:
            state.phase='DONE'
            state.winner=(1 if scores[1]>0 else 0) if max(scores)>0 else 1-state.current_player  # Official FAQ: simultaneous zero => non-turn player wins.
            return True
        return False
    if finish(): return
    for pid,f in banished:
        _notify_banish(state,pid,f,cards,rules)
        if finish():return
    if eq.enabled(rules):
        eq.queue_deaths(sys.modules[__name__],state,dead,destroyed_amulets,cards)
        return
    combined=[(pid,f,None) for pid,f in dead]+list(destroyed_amulets)
    for pid,f,observers in sorted(combined,key=lambda pf:(pf[0]!=state.current_player,pf[1].uid if pf[1] is not None else 10**9)):
        if observers is not None:
            if f is not None:
                _exact_ops(state,pid,cards[f.card_id].effects.get('exact_ops',{}).get('death',[]),cards,rules)
            if finish():return
            for observer in sorted(observers,key=lambda g:g.uid):
                if finish():return
                if observer.hp<=0 or not any(x is observer for x in state.players[pid].board):continue
                observer.olmerio_step=(observer.olmerio_step+1)%3
                if observer.olmerio_step==1:
                    available=[x for x in state.players[1-pid].board if x.hp>0]
                    for _ in range(min(2,len(available))):
                        target=_effect_random(state,available);available.remove(target);_damage_follower(target,3,observer,state=state)
                elif observer.olmerio_step==2:_heal(state,pid,2,cards,rules)
                else:_spawn_follower(state,pid,'90061110',cards,rules)
                _cleanup_board(state,cards,rules)
            continue
        eff=f.field_effects(cards) if not f.no_last_words else {}
        if eff.get('death_damage'):
            _leader_damage(state,{1-pid:eff['death_damage']},cards,rules)
        if eff.get('death_add_hand'):
            p=state.players[pid]
            if len(p.hand)<rules['max_hand']:
                p.hand.append(eff['death_add_hand'])
        if eff.get('death_draw'):_draw_cards(state,pid,eff['death_draw'],rules)
        if state.phase!='DONE' and eff.get('death_self_damage'):
            _leader_damage(state,{pid:eff['death_self_damage']},cards,rules)
        if eff.get('death_summon'):_spawn_follower(state,pid,eff['death_summon'],cards,rules)
        if eff.get('exact_ops'):_exact_ops(state,pid,eff['exact_ops'].get('death',[]),cards,rules)
        for _ in range(f.granted_respawn):
            if finish():return
            _spawn_follower(state,pid,f.card_id,cards,rules)
        if finish():return
    # A Last Words can destroy another follower; complete the resulting death
    # wave before returning to legal action generation.
    if any(f.hp<=0 for p in state.players for f in p.board):
        _cleanup_board(state,cards,rules)


def _heal(state,pid,n,cards,rules):
 # Official old Burn Knight QA confirms a heal event even at effective +0.
 if n<0:raise ValueError('negative leader heal')
 if eq.enabled(rules):eq.queue_heal(sys.modules[__name__],state,pid,n,cards,rules);return
 p=state.players[pid]; pending=[('heal',n)]
 while pending and state.phase!='DONE':
  kind,v=pending.pop(0)
  if kind=='heal':
   p.hp=min(p.hp_cap if p.hp_cap is not None else rules['max_hp'],p.hp+v)
   if state.current_player==pid:
    ce.heal(sys.modules[__name__],state,pid,cards,rules)
    pending.extend([('prayer',1)]*p.prayers)
    for source in sorted(p.board,key=lambda x:x.uid):
     if source.hp<=0:continue
     eff=source.field_effects(cards)
     if eff.get('on_own_heal_evolve') and not source.evolved:
      _effect_evolve(state,pid,source,cards,rules)
     if n:=eff.get('p11_own_heal_ping'):
      target=_effect_random(state,[x for x in state.players[1-pid].board if x.hp>0])
      if target is not None:_damage_follower(target,n,source,state=state)
     if eff.get('on_own_heal_destroy'):
      target=_effect_random(state,[x for x in state.players[1-pid].board if x.hp>0])
      if target is not None:_destroy_follower(state,target)
  else:
   followers=[f for f in p.board if f.hp>0]
   for f in followers:
    f.atk+=v;f.hp+=v;f.max_hp+=v
   for f in followers:
    if _mark_buff_heal(state,pid,f,cards):pending.append(('heal',1))
    wp.buff(sys.modules[__name__],state,pid,f,cards,rules)

def _mark_buff_heal(state,pid,f,cards):
 if not f.field_effects(cards).get('once_own_turn_buff_heal') or pid!=state.current_player or f.last_buff_heal_turn==state.turn:return False
 f.last_buff_heal_turn=state.turn
 return True

def _grow(state,pid,f,atk,hp,cards,rules):
 f.atk+=atk;f.hp+=hp;f.max_hp+=hp
 if (atk>0 or hp>0) and _mark_buff_heal(state,pid,f,cards):
  if eq.enabled(rules):eq.push(state,'buff_heal',pid,f.uid,'follower')
  else:_heal(state,pid,1,cards,rules)
 if atk>0 or hp>0:wp.buff(sys.modules[__name__],state,pid,f,cards,rules)

def _observe_evolution(state,pid,f,cards,rules):
    """Ordinary and effect-induced evolution both emit an evolution event.
    EP/SEP keyword abilities are intentionally separate (official Help/FAQ).
    """
    me=state.players[pid]
    for j,cid in enumerate(me.hand):
        eff=cards[cid].effects
        delta=eff.get('evolve_hand_discount',0)
        if f.super_evolved:
            delta+=eff.get('super_hand_discount',0)
            if 'super_hand_set_cost' in eff:
                me.hand[j]=set_persistent_cost(cid,eff['super_hand_set_cost'],rules)
                continue
        if delta:me.hand[j]=_HandCost(cid,max(0,persistent_cost(cid,cards)-delta))
    own=f.field_effects(cards)
    if eq.enabled(rules):
        aj11.queue_neutral_evolve(sys.modules[__name__],state,pid,f,cards,rules)
        if (ops:=own.get('exact_ops',{}).get('evolved_event')):eq.push(state,'evolved_self',pid,f.uid,'follower',payload={'ops':ops})
        for source in sorted(tuple(me.board),key=lambda x:x.uid):
            if source.hp>0 and (n:=source.field_effects(cards).get('evolution_heal')):eq.push(state,'evolved_heal',pid,source.uid,'follower',payload={'n':n})
        if '10614120' in me.faith:eq.push(state,'evolved_faith',pid)
        return
    if own.get('exact_ops',{}).get('evolved_event'):
        _exact_ops(state,pid,own['exact_ops']['evolved_event'],cards,rules,f=f)
    for source in sorted(tuple(me.board), key=lambda x:x.uid):
        eff=source.field_effects(cards)
        if source.hp>0 and eff.get('evolution_heal'):
            _heal(state,pid,eff['evolution_heal'],cards,rules)
    fe.evolution(sys.modules[__name__],state,pid,cards,rules)

def _effect_evolve(state,pid,f,cards,rules,is_super=False):
    if f is None or f.evolved or f.hp<=0 or state.phase=='DONE':return False
    f.evolved=True;f.super_evolved=is_super
    boost=3 if is_super else 2
    _grow(state,pid,f,boost,boost,cards,rules);_grant(f,'rush')
    _observe_evolution(state,pid,f,cards,rules)
    return True


def _spawn_follower(state: GameState, pid: int, card_id: str, card_db: Dict[str, CardDef], rules: Dict[str, Any], *, reanimated=False,copy_from=None):
    p = state.players[pid]
    if am.board_count(p) >= rules["max_board"]:
        return
    cdef = card_db[card_id]
    if cdef.kind!='follower':raise ValueError('non-follower spawn requires amulet dispatch')
    f = Follower(
        uid=state.next_uid,
        card_id=str(card_id),
        atk=cdef.atk,
        hp=cdef.hp,
        max_hp=cdef.hp,
        keywords=list(cdef.keywords),
        summoning_sick=True,
        attack_limit=cdef.effects.get("attack_limit",1),
        dead_trait=reanimated or cdef.effects.get("dead_trait",False),
        fusion_used=fusion.info(card_id) is not None,
        owner=pid,
        no_ability_destroy=cdef.effects.get("no_ability_destroy",False),
        damage_cap=cdef.effects.get("damage_cap",0),
        no_attack=cdef.effects.get("no_attack",False),
    )
    if copy_from is not None:
        f=copy_from.clone()
        f.uid=state.next_uid;f.owner=pid;f.attacked_this_turn=False;f.attacks_this_turn=0;f.summoning_sick=True
        f.last_buff_heal_turn=-1;f.wp_buff_turn=-1;f.royal_spell_turn=-1
        if rules.get('user_rulings_v24'):f.p11_gabriel_stage=0
    state.next_uid += 1
    delayed_snowman=rules.get('user_rulings_v24') and not rules.get('peer_early_snowman') and isinstance(card_id,bz11.SnowmanOccurrence)
    if not delayed_snowman:bz11.before_entry(card_id,f)
    sc.before_entry(sys.modules[__name__],state,pid,card_id,f,card_db,rules)
    for kw in wp.occurrence_keywords(sys.modules[__name__],card_id):_grant(f,kw)
    gd.before_entry(sys.modules[__name__],card_id,f)
    if rc.has_rush(card_id):_grant(f,"rush")
    if copy_from is not None:f.sc_play_boost=copy_from.sc_play_boost
    if bane_granted(card_id) and "bane" not in f.keywords:
        f.keywords.append("bane")
    if cdef.effects.get('puppet') and p.puppet_crest:
        for kw in ('storm', 'ward'):
            if kw not in f.keywords:
                f.keywords.append(kw)
    if not eq.enabled(rules) and cdef.effects.get('puppet'):
        for source in p.board:
            n=source.field_effects(card_db).get('puppet_spawn_enemy_damage',0)
            if n:_leader_damage(state,{1-pid:n},card_db,rules,source)
    if not eq.enabled(rules) and cdef.effects.get('snowman'):
        bonus=sum(x.field_effects(card_db).get('snowman_entry_buff',0) for x in p.board)
        if bonus:
            f.atk += bonus
            if 'rush' not in f.keywords:f.keywords.append('rush')
    p.board.append(f)
    if eq.enabled(rules):p.rally+=1
    else:rc.on_spawn(sys.modules[__name__],state,pid,f,card_db,rules)
    if f.card_id=='10844110':p.draak_spawn_count+=1
    if cdef.cost>=5:
        for j,cid in enumerate(p.hand):
            if card_db[cid].effects.get('cost5_entry_temp_discount'):
                old=p.hand[j]
                p.hand[j]=_EvolveTempCost(old.prior,old.discount+1) if isinstance(old,_EvolveTempCost) else _EvolveTempCost(old)
    if cdef.effects.get("artifact_type"):p.artifact_types.add(str(card_id))
    if eq.enabled(rules):
        eq.queue_entry(sys.modules[__name__],state,pid,f,card_db,rules)
        if delayed_snowman:eq.push(state,'p11_bz_grant_snowman',pid,target_owner=pid,target_uid=f.uid)
        return f
    if n:=f.field_effects(card_db).get('entry_heal_leader'):
        _heal(state,pid,n,card_db,rules)
    for source in sorted(p.board,key=lambda x:x.uid):
        if source.hp>0:
            eff=source.field_effects(card_db)
            if source is not f and eff.get('gildaria_observer') and pid==state.current_player:_grant(f,'rush')
            if eff.get('on_spawn_named_rush')==str(card_id):_grant(f,'rush')
            if eff.get('on_spawn_named_heal')==str(card_id):_heal(state,pid,1,card_db,rules)
            if source is not f and eff.get('cost5_entry_evolve') and cdef.cost>=5:
                _effect_evolve(state,pid,f,card_db,rules)
            sc.other_spawn(sys.modules[__name__],state,pid,source,f,card_db,rules)
            if source is not f and eff.get('on_other_abyss_spawn_rush') and cdef.effects.get('class_name')=='ナイトメア':_grant(f,'rush')
            if f.dead_trait and eff.get('on_dead_spawn_storm'):_grant(f,'storm')
            if f.dead_trait and eff.get('on_dead_spawn_macmillan') and pid==state.current_player:
                _grow(state,pid,f,1,0,card_db,rules);_grant(f,'rush');_grant(f,'ward')
                _leader_damage(state,{1-pid:1},card_db,rules,source)
                if min(x.hp for x in state.players)<=0:
                    _cleanup_board(state,card_db,rules);break
    am.spawn_follower_event(sys.modules[__name__],state,pid,f,card_db,rules)
    fusion.on_spawn(sys.modules[__name__],state,pid,f,card_db,rules)
    if (entry:=f.field_effects(card_db).get('exact_ops',{}).get('entry')):_exact_ops(state,pid,entry,card_db,rules,f=f)
    ce.spawn(sys.modules[__name__],state,pid,card_db,rules,f)
    fe.spawn(sys.modules[__name__],state,pid,card_db,rules,f)
    ner2.spawn_crest(sys.modules[__name__],state,pid,card_db,rules,f)
    ner2.snow_spawn_draw(sys.modules[__name__],state,pid,card_db,rules,f)
    return f

def _reveal(f):
    if f is not None and 'stealth' in f.keywords:f.keywords.remove('stealth')

def _grant(f,kw):
    if f is not None and kw not in f.keywords:f.keywords.append(kw)

def _super_immunity(state,f):
    if state is None or not f.super_evolved:return False
    if f.owner>=0:return f.owner==state.current_player
    return any(x is f for x in state.players[state.current_player].board)

def _destroy_follower(state,f):
    if f.no_ability_destroy or _super_immunity(state,f):return False
    f.hp=0;return True

def _notify_banish(state,pid,f,cards,rules):
    """Field-banish events, with None for non-follower cards (no idol copy)."""
    if eq.enabled(rules):eq.queue_banish(sys.modules[__name__],state,pid,f,cards,rules);return
    active=state.current_player
    for source in sorted(tuple(state.players[active].board),key=lambda x:x.uid):
        if source.hp<=0 or state.phase=='DONE':continue
        eff=source.field_effects(cards)
        if active==pid and eff.get('own_banish_heal'):_heal(state,active,eff['own_banish_heal'],cards,rules)
        elif active!=pid and f is not None and eff.get('enemy_banish_copy'):
            _spawn_follower(state,active,f.card_id,cards,rules,copy_from=f)
        if active==pid:nightmare_evidence.on_own_banish(sys.modules[__name__],state,pid,source,cards,rules)

def _banish_follower(state,pid,f,cards,rules):
    if f not in state.players[pid].board:return
    state.players[pid].board.remove(f)
    _notify_banish(state,pid,f,cards,rules)

def _damage_follower(f,n,source=None,*,state=None):
    if n<=0:return 0
    # The universal super-evolution own-turn rule reduces damage to zero.
    if _super_immunity(state,f):return 0
    if f.damage_cap:n=min(n,f.damage_cap)
    if 'barrier' in f.keywords:
        f.keywords.remove('barrier');return 0
    f.hp-=n;_reveal(source);return n

def _leader_damage(state, amounts, cards, rules, source=None):
    """Apply simultaneous leader damage before enqueuing own-turn triggers."""
    for pid, damage in amounts.items():
        state.players[pid].hp -= damage
        if damage>0:
            state.players[pid].p11_damaged_this_turn=True
            _reveal(source)
    pid=state.current_player
    p=state.players[pid]
    if (amounts.get(pid,0)>0 and p.vampy_crest_count and
            all(x.hp>0 for x in state.players)):
        if eq.enabled(rules):eq.push(state,'legacy_vampy',pid);return
        before=len(p.board)
        _spawn_follower(state,pid,'90051120',cards,rules)
        if len(p.board)>before:
            p.board[-1].keywords.append('rush')


def _ability_targets(board, cards):
    eligible=[i for i,f in enumerate(board) if not {'aura','stealth'} & set(f.keywords)]
    lloyd=[i for i,f in enumerate(board) if f.field_effects(cards).get('choose_only_me')]
    return [i for i in eligible if i in lloyd] if lloyd else eligible


def _active_ops(ops,combo):
    return [op[2] if op[0]=='combo_if' else op for op in ops if op[0]!='combo_if' or combo>=op[1]]

def _no_deck_duplicates(me):
    return len({str(cid) for cid in me.deck})==len(me.deck)

def _exact_targets(eff, phases, combo):
    return [op[0] for ph in phases for op in _active_ops(eff.get('exact_ops',{}).get(ph,[]),combo)
            if sc.target_kind(op[0]) or aj11.target_kind(op[0]) or op[0] in ('wp_earth_destroy','target_silence_damage','target_stat_loss','target_hp_loss_atk','experimental_rampage','target_damage','target_destroy','target_banish','target_banish_copy','target_bounce','own_other_buff','own_buff','target_banish_hp','target_damage_atk','own_other_grant','sacrifice_draw','sacrifice_random_enemy','grant_respawn','highlander_target_damage','highlander_destroy','combo_target_damage','own_other_destroy_evolve','own_other_evolve','target_grant_ward','fused_own_named_grant','faith_target_evolve','mixed_destroy_refund','mixed_destroy_aoe','if_amulet_banish','evidence_target_damage','own_cost5_copy_discount','target_damage_and_other_random','royal_damage_lock','royal_damage_aoe','royal_lock','royal_damage_return','bc_target3','pirate_face_or_follower','mixed_bounce_own')]

def _has_exact_target(eff, phases, combo=0):
    return bool(_exact_targets(eff, phases,combo))

def _exact_action_targets(me,opp,eff,phases,combo,cards,exclude=-1):
    target=_exact_targets(eff,phases,combo)
    if not target:return None
    if target[0]=="mixed_bounce_own":return [k for k in aa.choices(sys.modules[__name__],me,opp,cards) if k%2==0]
    if target[0]=="pirate_face_or_follower":return [-1]+_ability_targets(opp.board,cards)
    if target[0]=="bc_target3" and bc.count(me)<3:return [-1]
    if target[0]=='wp_earth_destroy' and am.stack_count(me,'earth',cards)<1:return [-1]
    if sc.target_kind(target[0]):
        return sc.target_choices(sys.modules[__name__],target[0],me,cards,[op for ph in phases for op in eff.get('exact_ops',{}).get(ph,[])])
    if aj11.target_kind(target[0]):return aj11.target_choices(sys.modules[__name__],target[0],me,opp,cards)
    if target[0]=='faith_target_evolve':return [i for i,f in enumerate(me.board) if f.hp>0 and not f.evolved]
    if target[0]=='fused_own_named_grant':
        if exclude<0 or not me.board[exclude].fusion_used:return [-1]
        named=next(op[1] for ph in phases for op in eff.get('exact_ops',{}).get(ph,[]) if op[0]=='fused_own_named_grant')
        return [j for j,x in enumerate(me.board) if x.hp>0 and x.card_id==named]
    if target[0] in ('mixed_destroy_refund','mixed_destroy_aoe'):return aa.choices(__import__(__name__),me,opp,cards,me.board[exclude].uid if exclude>=0 else None)
    if target[0]=='if_amulet_banish' and not (me.amulets or me.prayers):return [-1]
    if target[0]=='combo_target_damage' and combo>=3:return [-1]
    if target[0] in ('highlander_target_damage','highlander_destroy'):
        high=_no_deck_duplicates(me)
        if (target[0]=='highlander_destroy' and high) or (target[0]=='highlander_target_damage' and not high):
            return [-1]
    if target[0]=='own_cost5_copy_discount':
        return [i for i,f in enumerate(me.board) if f.hp>0 and cards[f.card_id].cost>=5]
    if target[0] in ('own_other_buff','own_buff','own_other_grant','own_other_destroy_evolve','own_other_evolve','sacrifice_draw','sacrifice_random_enemy','grant_respawn'):
        return [i for i,f in enumerate(me.board) if (target[0] in ('own_buff','sacrifice_draw','grant_respawn') or i!=exclude) and f.hp>0 and (target[0]!='own_other_evolve' or not f.evolved)]
    selection=_ability_targets(opp.board,cards)
    if target[0]=='target_banish_hp':
        limit=next(op[1] for ph in phases for op in eff.get('exact_ops',{}).get(ph,[]) if op[0]=='target_banish_hp')
        return [i for i in selection if opp.board[i].hp<=limit]
    return selection


def _effect_random(state, seq):
    if not seq:return None
    # Independent deterministic event stream, included in state.clone.
    rng=random.Random(state.deck_shuffle_seed ^ (0x9E3779B97F4A7C15*(1+state.effect_rng_seq)))
    state.effect_rng_seq+=1
    return rng.choice(seq)

def _reanimate_candidates(me,cards,limit):
    eligible=[cid for cid in me.destroyed_followers if cards[cid].cost<=limit]
    if not eligible:return []
    maximum=max(cards[cid].cost for cid in eligible)
    return [cid for cid in eligible if cards[cid].cost==maximum]

def _exact_ops(state,pid,ops,cards,rules,f=None,dst=-1,paid_cost=None):
    me,opp=state.players[pid],state.players[1-pid]
    for op,*a in _active_ops(ops,me.combo):
        if state.phase=='DONE':break
        if op=='sep_recover':me.super_evo_points=min(2,me.super_evo_points+a[0])
        elif op=='draw':_draw_cards(state,pid,a[0],rules)
        elif op=='target_banish_copy':
            if 0<=dst<len(opp.board):
                target=opp.board[dst]
                _banish_follower(state,1-pid,target,cards,rules)
                _spawn_follower(state,pid,target.card_id,cards,rules,copy_from=target)
        elif op=='self_copy':
            if f is not None and f.hp>0:_spawn_follower(state,pid,f.card_id,cards,rules,copy_from=f)
        elif op=='copy_enemy_hand':
            original=_effect_random(state,opp.hand)
            if original is not None:
                new=copy.deepcopy(original) if not a[0] else _HandCost(original,max(0,persistent_cost(original,cards)-a[0]))
                if len(me.hand)<rules['max_hand']:me.hand.append(new)
                else:me.grave+=1
        elif op=='necromance_abyss_hand_discount':
            if me.grave>=a[0]:
                me.grave-=a[0]
                for j,cid in enumerate(me.hand):
                    if cards[cid].effects.get('class_name')=='ナイトメア':me.hand[j]=_HandCost(cid,max(0,persistent_cost(cid,cards)-a[1]))
        elif op=='other_abyss_buff':
            for target in tuple(me.board):
                if target is not f and target.hp>0 and target.field_effects(cards).get('class_name')=='ナイトメア':_grow(state,pid,target,a[0],a[1],cards,rules)
        elif op=='summon_abyss_distinct':
            used=set()
            for _ in range(a[0]):
                if am.board_count(me)>=rules['max_board']:break
                idx=_effect_random(state,[j for j,cid in enumerate(me.deck) if str(cid) not in used and cards[cid].kind=='follower' and cards[cid].effects.get('class_name')=='ナイトメア' and effective_cost(cid,cards)<=a[1]])
                if idx is None:break
                cid=me.deck.pop(idx);used.add(str(cid));_spawn_follower(state,pid,cid,cards,rules)
        elif op=='set_attack_limit':
            if f is not None:f.attack_limit=max(f.attack_limit,a[0])
        elif op=='reanimate':
            for _ in range(a[1] if len(a)>1 else 1):
                if am.board_count(me)>=rules['max_board']:break
                cid=_effect_random(state,_reanimate_candidates(me,cards,a[0]))
                if cid is not None:_spawn_follower(state,pid,cid,cards,rules,reanimated=True)
                if state.phase=='DONE':break
        elif op=='draw_follower_random':
            # Search effect, not an ordinary draw from an empty deck.
            for _ in range(a[0]):
                index=_effect_random(state,[i for i,cid in enumerate(me.deck) if cards[cid].kind=='follower'])
                if index is None:break
                cid=me.deck.pop(index)
                if len(me.hand)<rules['max_hand']:me.hand.append(cid)
                else:me.grave+=1
        elif op=='necromance_self_evolve':
            if me.grave>=a[0]:
                me.grave-=a[0];_effect_evolve(state,pid,f,cards,rules)
        elif op=='necromance_face':
            if me.grave>=a[0]:
                me.grave-=a[0];_leader_damage(state,{1-pid:a[1]},cards,rules,f)
        elif op=='divide_damage_fixed':
            remaining=a[0]
            targets=sorted([x for x in opp.board if x.hp>0],key=lambda x:x.uid)
            for j,target in enumerate(targets):
                if remaining<=0:break
                amount=remaining if j==len(targets)-1 else min(remaining,target.hp)
                _damage_follower(target,amount,f,state=state);remaining-=amount
        elif op=='necromance_spawn':
            if me.grave>=a[0]:
                me.grave-=a[0]
                for _ in range(a[2]):
                    if state.phase=='DONE':break
                    _spawn_follower(state,pid,a[1],cards,rules)
        elif op=='sacrifice_draw':
            if 0<=dst<len(me.board):
                _destroy_follower(state,me.board[dst])
                _draw_cards(state,pid,a[0],rules)
        elif op=='sacrifice_random_enemy':
            if 0<=dst<len(me.board) and me.board[dst] is not f:
                _destroy_follower(state,me.board[dst])
                target=_effect_random(state,[x for x in opp.board if x.hp>0])
                if target is not None:_destroy_follower(state,target)
        elif op=='grant_respawn':
            if 0<=dst<len(me.board):me.board[dst].granted_respawn+=1
        elif op=='heal':_heal(state,pid,a[0],cards,rules)
        elif op in ('enemy_face','self_face','both_face'):
            who={1-pid:a[0]} if op=='enemy_face' else {pid:a[0]} if op=='self_face' else {pid:a[0],1-pid:a[0]}
            _leader_damage(state,who,cards,rules,f)
            if min(q.hp for q in state.players)<=0:_cleanup_board(state,cards,rules)
        elif op=='add_fixed_cost':
            if len(me.hand)<rules['max_hand']:me.hand.append(_HandCost(a[0],a[1]))
            else:me.grave+=1
        elif op=='draak_repeat_growth':
            x=max(0,me.draak_spawn_count-1)
            if f is not None:
                _grow(state,pid,f,x,x,cards,rules)
                if x>=2:_effect_evolve(state,pid,f,cards,rules)
        elif op=='self_damage':
            if f is not None:_damage_follower(f,a[0],f,state=state)
        elif op=='deck_super_evolve_follower':
            if am.board_count(me)<rules['max_board']:
                j=_effect_random(state,[j for j,cid in enumerate(me.deck) if cards[cid].kind=='follower' and effective_cost(cid,cards)<=a[0]])
                if j is not None:
                    target=_spawn_follower(state,pid,me.deck.pop(j),cards,rules)
                    _effect_evolve(state,pid,target,cards,rules,is_super=True)
        elif op=='faith_purchase':
            fe.purchase(sys.modules[__name__],state,pid,cards,rules,*a)
        elif op=='faith_riantors_purchase':fe.riantors_purchase(sys.modules[__name__],state,pid,cards,rules)
        elif op=='olmerio_destroy_own':
            removed=[am.remove_destroyed(sys.modules[__name__],state,pid,x,cards,rules) for x in list(me.amulets)]
            removed.extend(am.remove_prayer(state,pid,cards) for _ in range(me.prayers))
            am.resolve_destroyed(sys.modules[__name__],state,[x for x in removed if x is not None],cards,rules)
        elif op=='faith_abyss':
            fe.crystal_abyss(sys.modules[__name__],state,pid,cards,rules)
        elif op=='faith_target_evolve':
            if 0<=dst<len(me.board):_effect_evolve(state,pid,me.board[dst],cards,rules)
        elif op=='gildaria_rally':
            if me.rally_before_play>=20:
                ce.obtain(me,'10724110',cards)
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='cutthroat_tutor':
            j=_effect_random(state,[j for j,cid in enumerate(me.deck) if cards[cid].kind=='follower' and cards[cid].effects.get('class_name')=='ネメシス' and ('bane' in cards[cid].keywords or bane_granted(cid))])
            if j is not None:
                cid=me.deck.pop(j)
                if len(me.hand)<rules['max_hand']:me.hand.append(cid)
                else:me.grave+=1
        elif op=='highlander_crest':
            if _no_deck_duplicates(me):ce.obtain(me,a[0],cards)
        elif op=='isten_lw_destroy':
            # Snapshot both chosen objects before either removal; selections
            # include acquired Last Words and exclude suppressed original LW.
            allies=[x for x in me.board if x.hp>0 and ce.has_last_words(x,cards)]+[x for x in me.amulets if ce.has_last_words(x,cards)]
            own=_effect_random(state,allies)
            if own is not None:
                enemy=_effect_random(state,[x for x in opp.board if x.hp>0])
                if enemy is not None:_destroy_follower(state,enemy)
                if isinstance(own,am.Amulet):am.destroy(sys.modules[__name__],state,pid,own,cards,rules)
                else:_destroy_follower(state,own)
                _cleanup_board(state,cards,rules)
        elif op=='crest_get':
            ce.obtain(opp if len(a)>1 and a[1]=='enemy' else me,a[0],cards)
        elif op=='crest_count':
            if a[0] in me.crests and me.crests[a[0]] is not None:me.crests[a[0]]+=a[1]
        elif op=='discount_tribe_spell':
            for j,cid in enumerate(me.hand):
                if cards[cid].kind=='spell' and a[0] in cards[cid].effects.get('official_tribes',()):
                    me.hand[j]=_HandCost(cid,max(0,persistent_cost(cid,cards)-a[1]))
        elif op=='divide_attack':
            n=max(0,f.atk) if f is not None else 0
            targets=sorted((x for x in opp.board if x.hp>0),key=lambda u:u.uid)
            for i,target in enumerate(targets):
                if n<=0:break
                take=n if i==len(targets)-1 else min(n,max(0,target.hp));_damage_follower(target,take,f,state=state);n-=take
        elif op=='banish_min_hand':
            if me.hand:
                low=min(effective_cost(cid,cards) for cid in me.hand)
                j=_effect_random(state,[j for j,cid in enumerate(me.hand) if effective_cost(cid,cards)==low])
                me.hand.pop(j)
        elif op=='necromance_draw':
            if me.grave>=a[0]:
                me.grave-=a[0];_draw_cards(state,pid,a[1],rules)
        elif op=='combo_add':me.combo+=a[0]
        elif op=='self_evolve':
            _effect_evolve(state,pid,f,cards,rules)
        elif op=='own_other_destroy_evolve':
            if f is not None and 0<=dst<len(me.board) and me.board[dst] is not f:
                _destroy_follower(state,me.board[dst])
                _cleanup_board(state,cards,rules)
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='own_cost5_copy_discount':
            if 0<=dst<len(me.board) and cards[me.board[dst].card_id].cost>=5:
                cid=me.board[dst].card_id
                if len(me.hand)<rules['max_hand']:
                    me.hand.append(_HandCost(cid,max(0,cards[cid].cost-a[0])))
                else:me.grave+=1
        elif op=='cost5_add':
            if any(x.hp>0 and cards[x.card_id].cost>=5 for x in me.board):
                if len(me.hand)<rules['max_hand']:me.hand.append(a[0])
                else:me.grave+=1
        elif op=='cost5_face':
            n=sum(x.hp>0 and cards[x.card_id].cost>=5 for x in me.board)
            if n:_leader_damage(state,{1-pid:n},cards,rules,f)
        elif op=='spawn_and_source_evolve':
            target=_spawn_follower(state,pid,a[0],cards,rules)
            _effect_evolve(state,pid,target,cards,rules)
            _effect_evolve(state,pid,f,cards,rules)
        elif op=='spawn_many_buff':
            for cid in a[0]:
                target=_spawn_follower(state,pid,cid,cards,rules)
                if target is not None:_grow(state,pid,target,a[1],a[2],cards,rules)
        elif op=='target_damage_and_other_random':
            selected=opp.board[dst] if 0<=dst<len(opp.board) else None
            if selected is not None:_damage_follower(selected,a[0],f,state=state)
            target=_effect_random(state,[x for x in opp.board if x is not selected and x.hp>0])
            if target is not None:_damage_follower(target,a[1],f,state=state)
        elif op=='own_other_evolve':
            if 0<=dst<len(me.board) and me.board[dst] is not f:
                _effect_evolve(state,pid,me.board[dst],cards,rules)
        elif op=='random_other_evolve':
            target=_effect_random(state,[x for x in me.board if x is not f and not x.evolved and x.hp>0])
            _effect_evolve(state,pid,target,cards,rules)
        elif op=='cost5_random_evolve':
            target=_effect_random(state,[x for x in me.board if cards[x.card_id].cost>=5 and not x.evolved and x.hp>0])
            _effect_evolve(state,pid,target,cards,rules)
        elif op=='super_turn_evolve':
            if state.turn>=rules['super_evo_turn_first' if pid==0 else 'super_evo_turn_second']:
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='if_other_evolved_self_evolve':
            if any(x is not f and x.evolved and x.hp>0 for x in me.board):
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='all_enemy_and_enemy_face':
            for target in tuple(opp.board):_damage_follower(target,a[0],f,state=state)
            _leader_damage(state,{1-pid:a[0]},cards,rules,f)
            _cleanup_board(state,cards,rules)
        elif op=='target_grant_ward':
            if 0<=dst<len(opp.board):_grant(opp.board[dst],'ward')
        elif op=='random_ward_destroy':
            candidates=[x for x in opp.board if 'ward' in x.keywords and x.hp>0]
            for _ in range(a[0]):
                target=_effect_random(state,candidates)
                if target is not None:_destroy_follower(state,target);candidates.remove(target)
        elif op=='self_storm':
            if f is not None and 'storm' not in f.keywords:f.keywords.append('storm')
        elif op=='necromance_storm':
            if me.grave>=a[0]:
                me.grave-=a[0]
                if f is not None and 'storm' not in f.keywords:f.keywords.append('storm')
        elif op=='necromance_heal':
            if me.grave>=a[0]:
                me.grave-=a[0];_heal(state,pid,a[1],cards,rules)
        elif op=='pp10_evolve':
            if me.max_pp==10 and f is not None and not f.evolved:
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='awake_evolve':
            if me.max_pp>=7 and f is not None and not f.evolved:
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='self_grant':
            for kw in a:_grant(f,kw)
        elif op=='temp_stealth':
            if f is not None:_grant(f,'stealth');f.stealth_until_enemy_end=True
        elif op=='random_grant3':
            seq=['storm','bane','intimidate','drain','aura','barrier']
            for _ in range(3):
                kw=_effect_random(state,seq);seq.remove(kw);_grant(f,kw)
        elif op=='spawn_evolve_grant':
            for _ in range(a[1]):
                target=_spawn_follower(state,pid,a[0],cards,rules)
                if target is not None:
                    _effect_evolve(state,pid,target,cards,rules)
                    for kw in a[2:]:_grant(target,kw)
        elif op=='divide_damage':
            n=max(0,(opp.hp_cap if opp.hp_cap is not None else rules['max_hp'])-opp.hp) if a[0]=='missing_hp' else a[0]
            targets=sorted((x for x in opp.board if x.hp>0),key=lambda u:u.uid)
            for i,target in enumerate(targets):
                if n<=0:break
                take=n if i==len(targets)-1 else min(n,target.hp)
                _damage_follower(target,take,f,state=state);n-=take
        elif op=='hp10_evolve':
            if me.hp<=10 and f is not None and not f.evolved:
                _effect_evolve(state,pid,f,cards,rules)
        elif op=='cost5_draw':
            if (any(cards[x.card_id].cost>=5 for x in me.board if x.hp>0) or any(cards[x.card_id].cost>=5 for x in me.amulets) or me.prayers>0):_draw_cards(state,pid,a[0],rules)
        elif op=='super_turn_heal':
            if state.turn>=rules['super_evo_turn_first' if pid==0 else 'super_evo_turn_second']:_heal(state,pid,a[0],cards,rules)
        elif op=='spawn_no_last_words':
            target=_spawn_follower(state,pid,a[0],cards,rules)
            if target is not None:
                target.no_last_words=True
                if len(a)>1:_grow(state,pid,target,a[1],a[2],cards,rules)
                if len(a)>3:_grant(target,a[3])
        elif op=='cost1_other_buff':
            if f is not None and sum(x is not f and x.hp>0 and cards[x.card_id].cost==1 for x in me.board)+sum(cards[x.card_id].cost==1 for x in me.amulets)>=2:
                _grow(state,pid,f,a[0],a[1],cards,rules)
        elif op=='random_damage_both_repeat':
            for _ in range(a[0]):
                target=_effect_random(state,[x for x in opp.board if x.hp>0])
                if target is not None:_damage_follower(target,3,f,state=state)
                _leader_damage(state,{pid:1,1-pid:1},cards,rules,f)
                _cleanup_board(state,cards,rules)
                if state.phase=='DONE':break
        elif op=='spawn_evolve':
            for _ in range(a[1]):
                target=_spawn_follower(state,pid,a[0],cards,rules)
                _effect_evolve(state,pid,target,cards,rules)
        elif op=='spawn_buff_source':
            targets=[f] if f is not None else []
            for _ in range(a[1]):
                target=_spawn_follower(state,pid,a[0],cards,rules)
                if target is not None:targets.append(target)
            for target in targets:
                _grow(state,pid,target,a[2],a[3],cards,rules)
                if a[4] not in target.keywords:target.keywords.append(a[4])
        elif op=='highlander_target_damage':
            if _no_deck_duplicates(me):
                if 0<=dst<len(opp.board):_damage_follower(opp.board[dst],a[0],f,state=state)
                if len(a)>1:_heal(state,pid,a[1],cards,rules)
        elif op=='highlander_destroy':
            if _no_deck_duplicates(me):
                for target in opp.board:_destroy_follower(state,target)
            elif 0<=dst<len(opp.board):_destroy_follower(state,opp.board[dst])
        elif op=='highlander_storm':
            if _no_deck_duplicates(me):_grant(f,'storm')
        elif op=='hp_ahead_spawn':
            if me.hp>opp.hp:
                for _ in range(a[1]):_spawn_follower(state,pid,a[0],cards,rules)
        elif op=='allies_grant':
            for target in me.board:
                if target.hp>0:_grant(target,a[0])
        elif op=='own_other_grant':
            if 0<=dst<len(me.board) and me.board[dst] is not f:_grant(me.board[dst],a[0])
        elif op=='all_enemy_and_both_face':
            # A single damage event includes all opponent followers and both leaders.
            for target in opp.board:_damage_follower(target,a[0],f,state=state)
            _leader_damage(state,{pid:a[0],1-pid:a[0]},cards,rules,f)
            _cleanup_board(state,cards,rules)
        elif op=='target_banish_hp':
            if 0<=dst<len(opp.board) and opp.board[dst].hp<=a[0]:_banish_follower(state,1-pid,opp.board[dst],cards,rules)
        elif op=='all_banish_hp':
            for target in tuple(opp.board):
                if target.hp<=a[0]:_banish_follower(state,1-pid,target,cards,rules)
        elif op=='target_damage_atk':
            if f is not None and 0<=dst<len(opp.board):_damage_follower(opp.board[dst],f.atk,f,state=state)
        elif op=='repeat_random_damage':
            for _ in range(a[0]):
                target=_effect_random(state,[x for x in opp.board if x.hp>0])
                if target is not None:_damage_follower(target,a[1],f,state=state)
                if state.phase=='DONE':break
        elif op=='random_destroy_diff':
            # Text counts followers only; prayer amulets do not enter X.
            num=max(0,len(opp.board)-len(me.board))
            candidates=list(opp.board)
            for _ in range(num):
                target=_effect_random(state,candidates)
                if target is not None:_destroy_follower(state,target);candidates.remove(target)
        elif op=='pp10_draw':
            if me.max_pp==10:_draw_cards(state,pid,a[0],rules)
        elif op=='awakening_pp':
            if me.max_pp>=7:me.max_pp=min(10,me.max_pp+a[0])
        elif op=='boost_hand':
            _boost_hand(me,a[0],cards)
        elif op=='others_rush':
            for target in me.board:
                if target is not f and 'rush' not in target.keywords:target.keywords.append('rush')
        elif op=='spawn_grant':
            for _ in range(a[1]):
                target=_spawn_follower(state,pid,a[0],cards,rules)
                if target is not None and a[2] not in target.keywords:target.keywords.append(a[2])
        elif op in ('own_other_buff','own_buff'):
            if 0<=dst<len(me.board) and (op=='own_buff' or me.board[dst] is not f):
                target=me.board[dst];_grow(state,pid,target,a[0],a[1],cards,rules)
                if len(a)>2 and a[2] not in target.keywords:target.keywords.append(a[2])
        elif op=='named_buff':
            for target in tuple(me.board):
                if target.card_id==a[0] and target.hp>0:_grow(state,pid,target,a[1],a[2],cards,rules)
        elif final_small.hook(sys.modules[__name__],state,pid,op,a,cards,rules):pass
        elif op=='draw_filtered':
            for _ in range(a[0]):
                live=[j for j,cid in enumerate(me.deck) if (not a[1] or cards[cid].effects.get('class_name')==a[1]) and (not a[2] or cards[cid].kind==a[2]) and (len(a)<4 or a[3] in cards[cid].keywords or a[3]=='bane' and isinstance(cid,_BaneToken))]
                j=_effect_random(state,live)
                if j is None:break
                cid=me.deck.pop(j)
                if len(me.hand)<rules['max_hand']:me.hand.append(cid)
                else:me.grave+=1
        elif op=='highlander_draw':
            if _no_deck_duplicates(me):_draw_cards(state,pid,a[0],rules)
        elif op=='paid_cost_aoe':
            if paid_cost is None:raise ValueError('missing effective cost')
            for target in opp.board:_damage_follower(target,paid_cost,f,state=state)
        elif op=='enemy_aoe_face':
            for target in opp.board:_damage_follower(target,a[0],f,state=state)
            _leader_damage(state,{1-pid:a[0]},cards,rules,f)
        elif op=='enemy_random_face':
            target=_effect_random(state,[x for x in opp.board if x.hp>0])
            if target is not None:_damage_follower(target,a[0],f,state=state)
            _leader_damage(state,{1-pid:a[0]},cards,rules,f)
        elif op=='random_highest_destroy':
            live=[x for x in opp.board if x.hp>0]
            if live:
                highest=max(x.atk for x in live)
                target=_effect_random(state,[x for x in live if x.atk==highest]);_destroy_follower(state,target)
        elif op=='all_enemy_shrink':
            for target in opp.board:
                if target.hp>0:_grow(state,1-pid,target,a[0],a[1],cards,rules)
        elif op=='spawn_buff_grant':
            for _ in range(a[1]):
                target=_spawn_follower(state,pid,a[0],cards,rules)
                if target is not None:
                    _grow(state,pid,target,a[2],a[3],cards,rules)
                    for kw in a[4:]:_grant(target,kw)
        elif op=='others_buff_grant':
            for target in tuple(me.board):
                if target is not f and target.hp>0:
                    _grow(state,pid,target,a[0],a[1],cards,rules);_grant(target,a[2])
        elif op=='combo_target_damage':
            if me.combo>=3:
                for target in opp.board:_damage_follower(target,a[0],f,state=state)
            elif 0<=dst<len(opp.board):_damage_follower(opp.board[dst],a[0],f,state=state)
        elif op=='necromance_aoe':
            if me.grave>=a[0]:
                me.grave-=a[0]
                for target in opp.board:_damage_follower(target,a[1],f,state=state)
        elif op=='grave_add':me.grave+=a[0]
        elif op=='dustdays_deck_growth':
            for j,cid in enumerate(me.deck):
                if cards[cid].kind!='follower':continue
                prev=occurrence_find(cid,sc.HandBuff)
                me.deck[j]=sc.HandBuff(cid,1+(prev.atk if prev else 0),1+(prev.hp if prev else 0))
        elif op=='experimental_fusion_tutor':
            j=_effect_random(state,[j for j,cid in enumerate(me.deck) if cards[cid].effects.get('fusion_kind')])
            if j is not None:
                cid=me.deck.pop(j)
                if len(me.hand)<rules['max_hand']:me.hand.append(cid)
                else:me.grave+=1
        elif op=='experimental_rampage':
            if 0<=dst<len(opp.board):
                name=cards[opp.board[dst].card_id].name
                for target in tuple(opp.board):
                    if cards[target.card_id].name==name:_destroy_follower(state,target)
            if f is not None and f.fusion_used:
                previous=opp.hp_cap if opp.hp_cap is not None else rules['max_hp']
                if a[0] not in ('floor','ceil'):raise ValueError('explicit experimental rounding required')
                opp.hp_cap=(previous+(a[0]=='ceil'))//2
                opp.hp=min(opp.hp,opp.hp_cap)
        elif op=='target_hp_loss_atk':
            if f is not None and 0<=dst<len(opp.board):
                target=opp.board[dst];amount=max(0,f.atk)
                target.hp-=amount;target.max_hp-=amount
        elif op=='target_stat_loss':
            if 0<=dst<len(opp.board):
                target=opp.board[dst];target.atk=max(0,target.atk-a[0]);target.hp-=a[1];target.max_hp-=a[1]
        elif op=='draw_superturn_discount':nightmare_hand.draw_superturn_discount(sys.modules[__name__],state,pid,*a,cards,rules)
        elif op=='target_damage':
            if 0<=dst<len(opp.board):_damage_follower(opp.board[dst],(a[1] if len(a)>1 and me.max_pp>=7 else a[0]),f,state=state)
        elif op=='target_destroy':
            if 0<=dst<len(opp.board):_destroy_follower(state,opp.board[dst])
        elif op=='target_banish':
            if 0<=dst<len(opp.board):_banish_follower(state,1-pid,opp.board[dst],cards,rules)
        elif op=='target_silence_damage':
            if 0<=dst<len(opp.board):
                target=opp.board[dst];sl.silence(target);_damage_follower(target,a[0],f,state=state)
        elif op=='target_bounce':
            if 0<=dst<len(opp.board):
                target=opp.board[dst]
                if target.field_effects(cards).get('banish_on_leave'):_banish_follower(state,1-pid,target,cards,rules)
                else:
                    opp.board.pop(dst)
                    if len(opp.hand)<rules['max_hand']:opp.hand.append(str(target.card_id))
                    else:opp.grave+=1
        elif op in ('all_enemy_damage','all_damage'):
            for q in [opp] if op=='all_enemy_damage' else [me,opp]:
                for target in q.board:_damage_follower(target,a[0],f,state=state)
        elif op in ('random_damage','random_destroy'):
            target=_effect_random(state,[x for x in opp.board if x.hp>0])
            if target is not None:
                if op=='random_destroy':_destroy_follower(state,target)
                else:_damage_follower(target,a[0],f,state=state)
        elif op=='pp_heal':recover_pp(me,a[0])
        elif op=='pp_max':me.max_pp=min(10,me.max_pp+a[0])
        elif op in ('self_buff','others_buff','allies_buff'):
            selected=[f] if op=='self_buff' and f is not None else [x for x in me.board if x is not f] if op=='others_buff' else list(me.board) if op=='allies_buff' else []
            for target in selected:
                if target.hp>0:_grow(state,pid,target,a[0],a[1],cards,rules)
        elif op=='spawn':
            for _ in range(a[1]):_spawn_follower(state,pid,a[0],cards,rules)
        elif op=='add':
            for _ in range(a[1]):
                if len(me.hand)<rules['max_hand']:me.hand.append(a[0])
                else:me.grave+=1
        elif aa.hook(sys.modules[__name__],am,state,pid,op,a,cards,rules,f,dst):pass
        elif am.exact_hook(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif sc.effect(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif fusion.dispatch(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif wp.effect(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif experimental_recovery.hook(sys.modules[__name__],state,pid,op,a,cards,rules):pass
        elif rnp.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif rc.op(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst,paid_cost):pass
        elif gd.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif en.apply(sys.modules[__name__],am,state,pid,op,a,cards,rules,f,dst):pass
        elif dp.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif bc.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif pc.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif re.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif op=='mixed_bounce_own':ob.bounce(sys.modules[__name__],state,pid,dst,cards,rules)
        elif p11.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif ner.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif ner2.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif wd.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif wd2.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif aj11.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif bz11.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif adv11.apply(sys.modules[__name__],state,pid,op,a,cards,rules,f,dst):pass
        elif lazuli11.op(sys.modules[__name__],state,pid,op,a,cards,rules):pass
        else:raise ValueError('unimplemented exact operation '+op)

def mode_options(eff,phase,me,cards):
    choices=eff.get('mode_'+phase)
    if not choices:return [()]
    all_if=eff.get('mode_all_if')
    if all_if:
        kind,n=all_if
        condition=(me.pp>=n if kind=='enhance' else me.combo+1>=n if kind=='combo' else
                   am.board_count(me)>=n if kind=='board' else
                   len(me.artifact_types)>=n if kind=='artifact_types' else
                   (any(cards[f.card_id].cost>=n for f in me.board if f.hp>0) or any(cards[a.card_id].cost>=n for a in me.amulets) or (n<=5 and bool(me.prayers))) if kind=='board_cost' else False)
        if condition:return [tuple(range(len(choices)))]
    return list(itertools.combinations(range(len(choices)),eff.get('mode_count',1)))

def selected_mode_ops(eff,phase,modes):
    options=eff.get('mode_'+phase,())
    return [op for n in modes for op in options[n]]

def _hand_choices(me,count,exclude=-1,required=False):
    pool=[i for i in range(len(me.hand)) if i!=exclude]
    if required and len(pool)<count:return []
    return list(itertools.combinations(pool,min(count,len(pool))))

def _selected_hand(state,pid,indices,src,action_type,cards,rules):
    # Selection indices address the original hand. PLAY removed src already.
    p=state.players[pid]
    indices=[j-int(src>=0 and j>src) for j in indices]
    values=[p.hand[j] for j in indices]
    for j in sorted(indices,reverse=True):p.hand.pop(j)
    if action_type=='discard':
        p.grave+=len(values)
        if eq.enabled(rules):
            _resolve_discard(state,pid,values,cards,rules)
            return eq.QueuedDiscards(values)
        return values
    if action_type=='return' and values:
        p.deck.extend(values)
        rng=random.Random(state.deck_shuffle_seed+state.deck_shuffle_seq)
        state.deck_shuffle_seq+=1;rng.shuffle(p.deck)
    return []

def _resolve_discard(state,pid,values,cards,rules):
    if isinstance(values,eq.QueuedDiscards):return
    p=state.players[pid]
    for cid in values:
        if state.phase=='DONE':break
        ops=cards[cid].effects.get('exact_ops',{}).get('discard',[])
        if eq.enabled(rules):
            cost=cards[cid].effects.get('discard_readd_cost',{}).get(str(effective_cost(cid,cards)))
            if ops or cost is not None:eq.push(state,'discarded_hand',pid,payload={'ops':ops,'cid':str(cid),'cost':cost})
            continue
        if ops:
            _exact_ops(state,pid,ops,cards,rules)
            _cleanup_board(state,cards,rules)
            if state.phase=='DONE':break
        new=cards[cid].effects.get('discard_readd_cost',{}).get(str(effective_cost(cid,cards)))
        if new is not None:
            if len(p.hand)<rules['max_hand']:p.hand.append(_HandCost(str(cid),new))
            else:p.grave+=1

# Official Japanese help: same-name PLAY, ATTACK, ACT individually up to 20 per turn.
def _named_action_key(player,action,cards):
    if action.kind=='PLAY': return ('PLAY',cards[player.hand[action.src]].name)
    if action.kind=='ATTACK': return ('ATTACK',cards[player.board[action.src].card_id].name)
    if action.kind=='ACT': return ('ACT',cards[player.amulets[action.src].card_id].name)
    return None

def get_legal_actions(state: GameState, rules: Dict[str, Any], card_db: Dict[str, CardDef]) -> List[Action]:
    if state.phase != "MAIN" or (eq.enabled(rules) and state.pending_effects):
        return []
    pid = state.current_player
    me = state.players[pid]
    opp = state.players[1 - pid]
    actions: List[Action] = []

    if me.extra_pp_available(state.turn):
        actions.append(Action(kind="EXTRA_PP"))
    if me.extra_pp_pending and me.pp>=1:
        actions.append(Action(kind="CANCEL_EXTRA_PP"))

    actions.extend(Action(kind="FUSE",src=i,card_id=str(me.hand[i]),hand_targets=js) for i,js in fusion.choices(me,card_db,state.turn) if eq.enabled(rules) or not card_db[me.hand[i]].effects.get("experimental_only"))
    seen_card_keys = set()
    selection = None
    for i, cid in enumerate(me.hand):
        cdef = card_db[cid]
        cost = effective_cost(cid, card_db)
        if cdef.effects.get("unplayable") or (cdef.effects.get("experimental_only") and not eq.enabled(rules)):continue
        if cost > me.pp:
            alt=crystallize.alternative(sys.modules[__name__],me,cid,card_db)
            if alt is not None and (alt[1]!='crystallize' or am.board_count(me)<rules['max_board']):
                key=(str(cid),alt[1])
                if key not in seen_card_keys:
                    seen_card_keys.add(key)
                    actions.append(Action(kind='PLAY',src=i,dst=-1,card_id=str(cid)))
            continue
        if cdef.kind in ("follower","amulet") and am.board_count(me) >= rules["max_board"]:
            continue
        key = (str(cid), cost, bane_granted(cid), spellboost_count(cid) if cdef.effects.get("boost_value") else 0, (hb.atk,hb.hp) if (hb:=occurrence_find(cid,sc.HandBuff)) is not None else None, bool(fusion.info(cid)),tuple(wp.occurrence_keywords(sys.modules[__name__],cid)),rc.has_rush(cid),tuple(gd.traits(cid)[0]),gd.traits(cid)[1])
        cid = str(cid)  # The action carries the canonical identifier.
        if key in seen_card_keys:
            continue
        seen_card_keys.add(key)
        if cdef.effects.get('hand_play_amulet'):
            poss=[j for j in range(len(me.hand)) if i!=j]
            actions.extend(Action(kind='PLAY',src=i,dst=j,card_id=cid) for j in (poss or [-1]))
        elif cdef.effects.get('hand_play'):
            kind,n=cdef.effects['hand_play']
            targets=_exact_action_targets(me,opp,cdef.effects,('play',),me.combo+1,card_db)
            if targets is not None and not targets and cdef.kind=='spell':continue
            actions.extend(Action(kind='PLAY',src=i,dst=j,card_id=cid,hand_targets=h) for h in _hand_choices(me,n,i,cdef.kind=='spell') for j in (targets or [-1]))
        elif cdef.effects.get('mixed_destroy_count'):
            eligible=aa.choices(sys.modules[__name__],me,opp,card_db)
            count=cdef.effects['mixed_destroy_count']
            if cdef.kind=='spell' and len(eligible)<count:continue
            actions.extend(Action(kind='PLAY',src=i,card_id=cid,board_targets=choice) for choice in itertools.combinations(eligible,min(count,len(eligible))))
        elif cdef.effects.get('two_enemy_destroy') or cdef.effects.get('two_enemy_damage'):
            eligible=_ability_targets(opp.board,card_db)
            actions.extend(Action(kind='PLAY',src=i,card_id=cid,board_targets=choice) for choice in itertools.combinations(eligible,min(2,len(eligible))))
        elif cdef.effects.get('two_own_targets'):
            eligible=[j for j,x in enumerate(me.board) if x.hp>0]
            if cdef.kind=='spell' and len(eligible)<2:continue
            actions.extend(Action(kind='PLAY',src=i,card_id=cid,board_targets=choice) for choice in itertools.combinations(eligible,min(2,len(eligible))))
        elif cdef.effects.get('mode_play'):
            actions.extend(Action(kind='PLAY',src=i,card_id=cid,modes=choice) for choice in mode_options(cdef.effects,'play',me,card_db))
        elif cdef.effects.get('discount_own_hand'):
            seen_targets=set()
            for j,target in enumerate(me.hand):
                key=(str(target),effective_cost(target,card_db))
                if i!=j and key not in seen_targets:
                    seen_targets.add(key)
                    actions.append(Action(kind="PLAY",src=i,dst=j,card_id=cid))
        elif cdef.effects.get('replace_play_on_enhance') and me.pp>=cdef.effects['exact_enhance'] and not _has_exact_target(cdef.effects,('enhance',),me.combo+1):
            actions.append(Action(kind='PLAY',src=i,dst=-1,card_id=cid))
        elif _exact_targets(cdef.effects,('play',),me.combo+1) in (['own_other_buff'],['own_buff'],['own_other_grant'],['own_other_destroy_evolve'],['sacrifice_draw'],['sacrifice_random_enemy'],['grant_respawn'],['sc_own_attack_limit'],['sc_own_named_destroy'],['faith_target_evolve'],['own_cost5_copy_discount']):
            targets=_exact_action_targets(me,opp,cdef.effects,('play',),me.combo+1,card_db)
            if cdef.kind=='spell' and not targets:continue
            actions.extend(Action(kind='PLAY',src=i,dst=j,card_id=cid) for j in (targets or [-1]))
        elif {"dmg_enemy_follower","destroy_target","banish_target"} & cdef.effects.keys() or _has_exact_target(cdef.effects,("play",),me.combo+1):
            targets=_exact_action_targets(me,opp,cdef.effects,('play',),me.combo+1,card_db)
            if targets is None:
                if selection is None:selection=_ability_targets(opp.board,card_db)
                targets=selection
            if cdef.kind == "spell" and not targets:continue
            if targets:
                for j in targets:
                    actions.append(Action(kind="PLAY", src=i, dst=j, card_id=cid))
            else:
                actions.append(Action(kind="PLAY", src=i, dst=-1, card_id=cid))
        else:
            actions.append(Action(kind="PLAY", src=i, dst=-1, card_id=cid))

    if can_evo(state, pid, rules):
        for i, f in enumerate(me.board):
            if not f.evolved:
                targets=_exact_action_targets(me,opp,f.field_effects(card_db),('evo',),me.combo,card_db,exclude=i)
                actions.extend(Action(kind="EVO",src=i,dst=j,card_id=f.card_id,modes=m,hand_targets=h) for j in (targets or [-1]) for m in mode_options(f.field_effects(card_db),"evo",me,card_db) for h in _hand_choices(me,f.field_effects(card_db).get("hand_evo",("",0))[1]))
    if can_super_evo(state, pid, rules):
        for i, f in enumerate(me.board):
            if not f.evolved:
                eff=f.field_effects(card_db)
                targets=_exact_action_targets(me,opp,eff,('super',) if eff.get('replace_evo_on_super') else ('evo','super'),me.combo,card_db,exclude=i)
                actions.extend(Action(kind="SUPER_EVO",src=i,dst=j,card_id=f.card_id,modes=m,hand_targets=h) for j in (targets or [-1]) for m in mode_options(eff,"evo",me,card_db) for h in _hand_choices(me,eff.get("hand_evo",("",0))[1]))

    ward_indices = [j for j, f in enumerate(opp.board) if 'ward' in f.keywords and not {'intimidate','stealth'} & set(f.keywords)]
    for i, f in enumerate(me.board):
        if not can_attack(f) or not wd2.attack_allowed(me,f):
            continue
        can_face = (not f.summoning_sick) or ("storm" in f.keywords)
        if ward_indices and 'ignore_ward' not in f.keywords:
            for j in ward_indices:
                actions.append(Action(kind="ATTACK", src=i, dst=j, card_id=f.card_id))
        else:
            for j,target in enumerate(opp.board):
                if not {'intimidate','stealth'} & set(target.keywords):actions.append(Action(kind="ATTACK", src=i, dst=j, card_id=f.card_id))
            if can_face:
                actions.append(Action(kind="ATTACK", src=i, dst=-1, card_id=f.card_id))

    actions.extend(am.legal_acts(sys.modules[__name__],state,card_db))
    actions.append(Action(kind="END_TURN"))
    return [a for a in actions if (key:=_named_action_key(me,a,card_db)) is None or me.named_actions.get(key,0)<20]


def step(state: GameState, action: Action, rules: Dict[str, Any], card_db: Dict[str, CardDef]):
    if eq.enabled(rules) and state.pending_effects:raise RuntimeError("cannot take action while effects are pending")
    if action.kind in ("PLAY","FUSE") and card_db[state.players[state.current_player].hand[action.src]].effects.get("experimental_only") and not eq.enabled(rules):raise ValueError("experimental card requires explicit queue opt-in")
    _step_impl(state,action,rules,card_db)
    eq.drain(sys.modules[__name__],state,card_db,rules)

def _step_impl(state: GameState, action: Action, rules: Dict[str, Any], card_db: Dict[str, CardDef]):
    pid = state.current_player
    me = state.players[pid]
    opp = state.players[1 - pid]

    if (named_key:=_named_action_key(me,action,card_db)) is not None:
        if me.named_actions.get(named_key,0)>=20:raise ValueError("same-name action limit reached")
        if action.kind=="ACT" and action not in am.legal_acts(sys.modules[__name__],state,card_db):raise ValueError("illegal ACT")
        me.named_actions[named_key]=me.named_actions.get(named_key,0)+1

    if action.kind == "FUSE":
        fusion.apply(sys.modules[__name__],state,pid,action,card_db,rules)
        return
    if action.kind == "EXTRA_PP":
        activate_extra_pp(me,state.turn)
        return
    if action.kind == "CANCEL_EXTRA_PP":
        cancel_extra_pp(me,state.turn)
        return

    if action.kind == "ACT":
        me.acts_this_turn+=1
        is_ev=card_db[me.amulets[action.src].card_id].effects.get('stack_kind')=='evidence'
        prior_n=len(me.hand)
        if is_ev:me.evidence_acts_this_turn+=1
        am.act(sys.modules[__name__],state,action,card_db,rules)
        if is_ev and state.phase!='DONE':re.act(sys.modules[__name__],me,card_db,prior_n)
        return

    if action.kind == "PLAY":
        mixed_count=card_db[me.hand[action.src]].effects.get('mixed_destroy_count')
        selected_mixed=[(code,*aa.target(me,opp,code)) for code in action.board_targets] if mixed_count else []
        selected_board=() if mixed_count else tuple((opp.board if any(card_db[me.hand[action.src]].effects.get(k) for k in ("two_enemy_destroy","two_enemy_damage")) else me.board)[j] for j in action.board_targets)
        if mixed_count:
            eligible=aa.choices(sys.modules[__name__],me,opp,card_db)
            n=mixed_count if card_db[me.hand[action.src]].kind=='spell' else min(mixed_count,len(eligible))
            if len(action.board_targets)!=n or len(set(action.board_targets))!=n or not all(j in eligible for j in action.board_targets):raise ValueError('invalid mixed board selection')
        prior_crests=tuple(me.crests)
        cid = me.hand.pop(action.src)
        me.rally_before_play=me.rally
        me.combo += 1
        wp.played(sys.modules[__name__],state,pid,card_db)
        cdef = card_db[cid]
        eff = cdef.effects
        # Acceleration is a spell, not a follower play and no normal fanfare.
        alt=crystallize.alternative(sys.modules[__name__],me,cid,card_db)
        spell_queue=rc.queue_spell(state,pid,card_db) if (alt and alt[1]=='accelerate') or (alt is None and cdef.kind=='spell') else []
        adv_queue=[(f.uid,what) for f,what in adv11.queue_play(state,pid,card_db,('spell' if alt[1]=='accelerate' else 'amulet') if alt else cdef.kind)] if eq.enabled(rules) else []
        if alt is not None and alt[1]=='crystallize':
            cost=alt[0];variant=card_db[eff['crystallize_id']]
            if am.board_count(me)>=rules['max_board']:raise ValueError('full board crystallize')
            me.played_costs.add(cost);spend_pp(me,cost)
            a=am.spawn(sys.modules[__name__],state,pid,variant.id,card_db,rules)
            if a is None:raise ValueError('crystallize failed')
            if eq.enabled(rules) and (prior_crests or adv_queue):eq.push(state,'play_observers',pid,payload={'id':variant.id,'enhanced':False,'crests':tuple(prior_crests),'adv':adv_queue,'spell':[]})
            _exact_ops(state,pid,variant.effects.get('exact_ops',{}).get('play',[]),card_db,rules,dst=action.dst)
            if not eq.enabled(rules):ce.play(sys.modules[__name__],state,pid,card_db,rules,prior_crests,False,variant)
            _cleanup_board(state,card_db,rules)
            return
        accel=eff.get('accelerate_cost')
        if alt is not None and alt[1]=='accelerate':
            me.played_costs.add(accel)
            spend_pp(me,accel);me.grave+=1;me.spells_played+=1
            if 'spellboost' in rules:_boost_hand(me,1,card_db)
            am.spell_played(sys.modules[__name__],state,pid,card_db,rules)
            if eq.enabled(rules) and (prior_crests or spell_queue or adv_queue):eq.push(state,'play_observers',pid,payload={'id':str(cid),'enhanced':False,'crests':tuple(prior_crests),'adv':adv_queue,'spell':[(f.uid,what) for f,what in spell_queue],'virtual_spell':True,'cost':accel})
            _exact_ops(state,pid,eff['accelerate_ops'],card_db,rules)
            if not eq.enabled(rules):
                ce.play(sys.modules[__name__],state,pid,card_db,rules,prior_crests,False,CardDef(str(cid),cdef.name,accel,'spell',0,0,(),{}))
                rc.resolve_spell(sys.modules[__name__],state,pid,spell_queue,card_db,rules)
            _cleanup_board(state,card_db,rules)
            return
        me.played_costs.add(cdef.cost)
        enh = eff.get('enhance') or ()
        sumenh=eff.get('summon_enhance')
        threshold=enh[0] if enh else sumenh[2] if sumenh else eff.get('exact_enhance',0)
        if eff.get('multi_enhance'):
            threshold=max((int(n) for n in eff['multi_enhance'] if me.pp>=int(n)),default=0)
        if eff.get('monika_snowman'):
            threshold=5 if me.pp>=5 else 3 if me.pp>=3 else 0
        enhanced=threshold>0 and me.pp>=threshold
        current_cost = effective_cost(cid, card_db)
        spend_pp(me,threshold if enhanced else current_cost)
        if eff.get('hand_play_amulet'):
            am.return_card(__import__(__name__),state,pid,action.dst-int(action.dst>action.src),card_db,rules)
        if eff.get('discount_own_hand'):
            j=action.dst-int(action.dst>action.src)
            if action.dst==action.src or not 0<=j<len(me.hand):
                raise ValueError('invalid own-hand target')
            target=me.hand[j]
            me.hand[j]=_HandCost(target,max(0,persistent_cost(target,card_db)-eff['discount_own_hand']))
        bonus = me.spells_played if eff.get("bonus_per_spell") else 0

        played=None
        if cdef.kind == "follower":
            played=_spawn_follower(state, pid, cid, card_db, rules)
            if enhanced and enh:
                f=me.board[-1]; _grow(state,pid,f,enh[1],enh[1],card_db,rules)
                if eff.get('enhance_super_evo'):
                    # Card-effect super-evolution: no EP/SEP or manual evolution action spent.
                    f.evolved=f.super_evolved=True
                    if 'rush' not in f.keywords:f.keywords.append('rush')
                    _observe_evolution(state,pid,f,card_db,rules)
        elif cdef.kind == "amulet":
            if eff.get("legacy_prayer"):me.prayers+=1
            elif am.spawn(sys.modules[__name__],state,pid,cid,card_db,rules) is None:raise ValueError("full board amulet")
        else:
            if not eff.get('delay_own_spell_grave'):me.grave += 1
            me.spells_played += 1
            if "spellboost" in rules:
                _boost_hand(me, 1, card_db)
            am.spell_played(sys.modules[__name__],state,pid,card_db,rules)

        if eq.enabled(rules) and (prior_crests or spell_queue or enhanced or adv_queue):
            eq.push(state,'play_observers',pid,target_owner=pid,target_uid=played.uid if played is not None else -1,payload={'id':cdef.id,'enhanced':enhanced,'crests':tuple(prior_crests),'adv':adv_queue,'spell':[(f.uid,what) for f,what in spell_queue]})
            if rules.get('user_rulings_v26') and played is not None:
                eq.order_peer_play_observers(state,played.uid)
        discarded=_selected_hand(state,pid,action.hand_targets,action.src,eff['hand_play'][0],card_db,rules) if eff.get('hand_play') else []
        if mixed_count:aa.destroy_batch(sys.modules[__name__],am,state,pid,selected_mixed,card_db,rules,eff.get('riantors_abyss',False))
        if eff.get('two_enemy_destroy'):
            for target in selected_board:
                if target in opp.board and target.hp>0:_destroy_follower(state,target)
        if eff.get('two_enemy_damage'):
            wd2.damage_targets(sys.modules[__name__],state,pid,selected_board,eff['two_enemy_damage'],played,card_db,rules)
        wd2.cast(sys.modules[__name__],state,pid,cid,eff,card_db,rules)
        if eff.get('two_own_targets'):
            atk,hp=eff['two_own_targets']
            for target in selected_board:
                if target in me.board and target.hp>0:_grow(state,pid,target,atk,hp,card_db,rules)
        if eff.get('exact_ops'):
            if not (enhanced and eff.get('replace_play_on_enhance')):_exact_ops(state,pid,eff['exact_ops'].get('play',[]),card_db,rules,f=played,dst=ner2.adjusted_play_dst(sys.modules[__name__],eff,action),paid_cost=current_cost)
            if enhanced:_exact_ops(state,pid,eff['exact_ops'].get('enhance',[]),card_db,rules,f=played,dst=action.dst)
        for n,ops in sorted(eff.get('multi_enhance',{}).items(),key=lambda v:int(v[0])):
            if threshold>=int(n):_exact_ops(state,pid,ops,card_db,rules,f=played,dst=action.dst)
        fusion.play_effect(sys.modules[__name__],state,pid,cid,card_db,rules)
        if eff.get('mode_play'):_exact_ops(state,pid,selected_mode_ops(eff,'play',action.modes),card_db,rules,f=played)
        _resolve_discard(state,pid,discarded,card_db,rules)
        if count:=eff.get('fanfare_self_summon'):
            for _ in range(count):
                _spawn_follower(state,pid,str(cid),card_db,rules)
        if eff.get('puppet_crest') and ce.crest_capacity(me):
            me.puppet_crest = True
        if eff.get('summon_sequence'):
            for tok in eff['summon_sequence']:
                _spawn_follower(state,pid,tok,card_db,rules)
        if sumenh:
            tok,count,_,boost=sumenh
            for _ in range(min(count,rules['max_board']-am.board_count(me))):
                _spawn_follower(state,pid,tok,card_db,rules)
                if enhanced:
                    f=me.board[-1]; _grow(state,pid,f,boost,boost,card_db,rules)
        if eff.get('destroy_target') and 0<=action.dst<len(opp.board):
            _destroy_follower(state,opp.board[action.dst])
        if eff.get('banish_target') and 0<=action.dst<len(opp.board):
            _banish_follower(state,1-pid,opp.board[action.dst],card_db,rules)
        if eff.get('destroy_one_hp'):
            for f in opp.board:
                if f.hp==1:_destroy_follower(state,f)
        if "dmg_enemy_follower" in eff and 0 <= action.dst < len(opp.board):
            _damage_follower(opp.board[action.dst],int(eff["dmg_enemy_follower"]) + bonus + (spellboost_count(cid) if eff.get("boost_damage") else 0),played,state=state)
        if eff.get("hochan_deck_discount"):
            # Change only occurrences remaining in this deck. The copy already
            # played (and other copies already in hand) is not in this zone.
            me.deck[:] = [_DeckCostFive(x) if effective_cost(x, card_db) >= 6 else x
                          for x in me.deck]
            if current_cost <= 5:
                for f in opp.board:
                    _damage_follower(f,5,played,state=state)
        if "dmg_all_enemies" in eff:
            dmg = int(eff["dmg_all_enemies"]) + bonus
            for ef in opp.board:
                _damage_follower(ef,dmg,played,state=state)
        if "dmg_enemy_leader" in eff:
            _leader_damage(state,{1-pid:int(eff["dmg_enemy_leader"]) + bonus},card_db,rules,played)
        if eff.get('vampy_crest'):
            # v28 user-confirmed: re-obtaining this existing crest resets its
            # countdown (one occupied slot, not a second crest). A full leader
            # area blocks a new crest but not resetting the one already held.
            if me.vampy_crest_count:
                if rules.get('vampy_crest_reset_v28'):
                    me.vampy_crest_count = 3
            elif ce.crest_capacity(me):
                me.vampy_crest_count = 3
        if eff.get('dmg_both_leaders'):
            n=eff['dmg_both_leaders']
            _leader_damage(state,{pid:n,1-pid:n},card_db,rules,played)
        if eff.get('dmg_self_leader'):
            _leader_damage(state,{pid:eff['dmg_self_leader']},card_db,rules,played)
        if "heal_leader" in eff:
            _heal(state,pid,int(eff["heal_leader"]),card_db,rules)
        if me.max_pp >= 7 and eff.get("awake_draw"):
            _draw_cards(state,pid,eff["awake_draw"],rules)
        if "draw" in eff:
            _draw_cards(state, pid, int(eff["draw"]), rules)
        if eff.get("draw_opp") and state.phase != "DONE":
            _draw_cards(state, 1-pid, int(eff["draw_opp"]), rules)
        if eff.get("boost_hand") and state.phase != "DONE":
            _boost_hand(me, int(eff["boost_hand"]), card_db)
        if "reset_hand" in eff and state.phase != "DONE":
            _reset_hand(state, pid, eff["reset_hand"], card_db, rules)
            if state.phase != "DONE" and eff.get("boost_after_reset"):
                _boost_hand(me, int(eff["boost_after_reset"]), card_db)
        if eff.get("steel_bonus") and spellboost_count(cid) >= 5 and state.phase != "DONE":
            _heal(state,pid,2,card_db,rules)
            recover_pp(me,2)
        if "add_hand_token" in eff:
            tok = eff["add_hand_token"]
            if tok in card_db:
                for _ in range(int(eff.get("add_count", 1))):
                    if len(me.hand) < rules["max_hand"]:
                        me.hand.append(tok)
        if eff.get('monika_snowman'):
            # Official Help: all lower Enhances work when highest is paid.
            # Card-specific effect replaces 1 summon with 2 at Enhance 5.
            for _ in range(2 if threshold>=5 else 1):
                f=_spawn_follower(state,pid,eff['monika_snowman'],card_db,rules)
                if f is not None and threshold>=3:
                    _effect_evolve(state,pid,f,card_db,rules)
            if threshold>=5:
                for f in tuple(me.board):
                    if f.field_effects(card_db).get('snowman'):
                        _grow(state,pid,f,1,1,card_db,rules)
        if "summon_token" in eff:
            tok = eff["summon_token"]
            if tok in card_db:
                for _ in range(int(eff.get("summon_count", 1))):
                    _spawn_follower(state, pid, tok, card_db, rules)
        if eff.get('delay_own_spell_grave'):me.grave+=1
        _cleanup_board(state, card_db, rules)
        if not eq.enabled(rules):
            if enhanced:fe.enhance(sys.modules[__name__],state,pid,card_db,rules)
            ce.play(sys.modules[__name__],state,pid,card_db,rules,prior_crests,enhanced,cdef,played)
            rc.resolve_spell(sys.modules[__name__],state,pid,spell_queue,card_db,rules)
        return

    if action.kind in ("EVO", "SUPER_EVO"):
        is_super = action.kind == "SUPER_EVO"
        me.evo_used_this_turn = True
        if is_super:
            me.super_evo_points -= 1
            boost = 3
        else:
            me.evo_points -= 1
            boost = 2
        f = me.board[action.src]
        f.evolved = True
        f.super_evolved = is_super
        f.atk += boost
        f.hp += boost
        f.max_hp += boost
        wp.buff(sys.modules[__name__],state,pid,f,card_db,rules)
        _observe_evolution(state,pid,f,card_db,rules)
        eff=f.field_effects(card_db)
        heal=eff.get('super_heal',eff.get('evo_heal',0)) if is_super else eff.get('evo_heal',0)
        if eff.get('evo_prayer') and am.board_count(me)<rules['max_board']:me.prayers+=1
        if heal:_heal(state,pid,heal,card_db,rules)
        extra=eff.get('evo_buff',0)
        _grow(state,pid,f,extra,extra,card_db,rules)
        if eff.get('evo_draw'):_draw_cards(state,pid,eff['evo_draw'],rules)
        if "rush" not in f.keywords:
            f.keywords.append("rush")
        if eff.get('vampy_crest'):
            # Super-evolution replaces the repeat count, it does not add to it.
            for _ in range(2 if is_super else 1):
                _leader_damage(state,{pid:1,1-pid:1},card_db,rules,f)
                if min(x.hp for x in state.players)<=0:
                    break
            _cleanup_board(state,card_db,rules)
        for tok in eff.get('evo_add_tokens',()):
            if len(me.hand)<rules['max_hand']:
                me.hand.append(tok)
        count=eff.get('super_evo_clone',eff.get('evo_clone',0)) if is_super else eff.get('evo_clone',0)
        for _ in range(count):
            _spawn_follower(state,pid,str(f.card_id),card_db,rules)
        discarded=_selected_hand(state,pid,action.hand_targets,-1,eff['hand_evo'][0],card_db,rules) if eff.get('hand_evo') else []
        if eff.get('exact_ops'):
            if not (is_super and eff.get('replace_evo_on_super')):_exact_ops(state,pid,eff['exact_ops'].get('evo',[]),card_db,rules,f=f,dst=action.dst)
            if is_super:_exact_ops(state,pid,eff['exact_ops'].get('super',[]),card_db,rules,f=f,dst=action.dst)
            _cleanup_board(state,card_db,rules)
        if eff.get("mode_evo"):_exact_ops(state,pid,selected_mode_ops(eff,"evo",action.modes),card_db,rules,f=f)
        _resolve_discard(state,pid,discarded,card_db,rules)
        if is_super:
            for tok in eff.get('super_add_bane_tokens',()):
                if len(me.hand)<rules['max_hand']:
                    me.hand.append(_BaneToken(tok))
        _cleanup_board(state,card_db,rules)
        return

    if action.kind == "ATTACK":
        attacker = me.board[action.src]
        if not wd2.attack_allowed(me,attacker):raise ValueError("awakening attack is locked")
        attacker.attacked_this_turn = True
        if action.dst==-1:me.current_face_attack=True
        attacker.attacks_this_turn += 1
        state._peer_blowoff_uid=-1
        _reveal(attacker)
        defender=opp.board[action.dst] if action.dst>=0 else None
        if eq.enabled(rules):
            atk_eff=attacker.field_effects(card_db)
            target_uid=defender.uid if defender is not None else -1
            if defender is not None and atk_eff.get('honey_attack'):
                eq.push(state,'attack_honey',pid,attacker.uid,'follower',1-pid,target_uid)
            for cid in tuple(me.crests):
                data=card_db[cid].effects['crest_definition']
                named=data.get('attack_named')==attacker.card_id
                twice=bool(data.get('super_attack_twice') and attacker.super_evolved and defender is not None)
                heal=bool(data.get('p11_attack_heal_once') and ('p11:attack:'+cid) not in me.crest_play_used)
                if heal:me.crest_play_used.add('p11:attack:'+cid)
                if named or twice or heal or data.get('bz_snow_attack'):eq.push(state,'attack_crest',pid,attacker.uid,'follower',1-pid,target_uid,{'cid':cid,'named':named,'twice':twice,'heal':data.get('p11_attack_heal_once',0) if heal else 0})
            payload={'p11_follower_twice':bool(atk_eff.get('p11_attack_follower_twice') and defender is not None),'barrier':bool(atk_eff.get('dp_attack_barrier_multi')),'repeat_damage':atk_eff.get('evolved_attack_repeat_damage',0),
                     'reps':(3 if attacker.evolved else 1) if atk_eff.get('evolved_attack_repeat_damage') and defender is not None else 0,
                     'strike':bool(atk_eff.get('strike_damage_by_attack') and defender is not None),'ops':atk_eff.get('exact_ops',{}).get('attack',[])}
            if any(payload.values()) or attacker.p11_attack_aoe:eq.push(state,'attack_native',pid,attacker.uid,'follower',1-pid,target_uid,payload)
            eq.drain(sys.modules[__name__],state,card_db,rules)
        else:
            if defender is not None and attacker.field_effects(card_db).get('honey_attack'):
                _grant(attacker,'barrier');defender.crest_attack_lock=True;defender.crest_banish_own_end=True
            ce.attack(sys.modules[__name__],state,pid,card_db,rules,attacker,defender)
            ner2.attack_crest(sys.modules[__name__],state,pid,card_db,rules,attacker,defender)
            atk_eff=attacker.field_effects(card_db)
            if defender is not None and atk_eff.get('p11_attack_follower_twice'):
                attacker.crest_temp_attack_limit=max(2,attacker.crest_temp_attack_limit)
            if atk_eff.get('dp_attack_barrier_multi'):
                _grant(attacker,'barrier')
                if defender is not None:attacker.crest_temp_attack_limit=max(2,attacker.crest_temp_attack_limit)
            if defender is not None and atk_eff.get('evolved_attack_repeat_damage'):
                repetitions=3 if attacker.evolved else 1
                for _ in range(repetitions):
                    _damage_follower(defender,atk_eff['evolved_attack_repeat_damage'],attacker,state=state)
                    if defender.hp<=0:break
                _cleanup_board(state,card_db,rules)
            attack_ops=atk_eff.get('exact_ops',{}).get('attack',[])
            if attack_ops:
                _exact_ops(state,pid,attack_ops,card_db,rules,f=attacker)
                _cleanup_board(state,card_db,rules)
        def precombat_ended():
            if state.phase=='DONE':return True
            if defender is not None and defender not in opp.board:
                if attacker in me.board and attacker.super_evolved and defender.hp<=0 and (
                    not rules.get('user_rulings_v26') or state._peer_blowoff_uid!=defender.uid):
                    _leader_damage(state,{1-pid:1},card_db,rules);_cleanup_board(state,card_db,rules)
                return True
            return attacker not in me.board
        if precombat_ended():return
        if eq.enabled(rules):
            if defender is not None:
                for owner,source,target in ((pid,attacker,defender),(1-pid,defender,attacker)):
                    eff=source.field_effects(card_db)
                    if eff.get('clash_destroy') or eff.get('clash_damage'):
                        eq.push(state,'clash',owner,source.uid,'follower',1-owner,target.uid,{'destroy':bool(eff.get('clash_destroy')),'damage':eff.get('clash_damage',0)})
                eq.drain(sys.modules[__name__],state,card_db,rules)
                if precombat_ended():return
        else:
            if defender is not None:
                for source,target in ((attacker,defender),(defender,attacker)):
                    eff=source.field_effects(card_db)
                    if eff.get('clash_destroy'):_destroy_follower(state,target)
                    if eff.get('clash_damage'):_damage_follower(target,eff['clash_damage'],source,state=state)
                    _cleanup_board(state,card_db,rules)
                    if precombat_ended():return
        dealt=0
        if action.dst == -1:
            dealt=attacker.atk
            _leader_damage(state,{1-pid:attacker.atk},card_db,rules,attacker)
        else:
            if not eq.enabled(rules) and attacker.field_effects(card_db).get('strike_damage_by_attack'):
                _damage_follower(defender,attacker.atk,attacker,state=state)
                if defender.hp <= 0:
                    if attacker.super_evolved:
                        _leader_damage(state,{1-pid:1},card_db,rules)
                    _cleanup_board(state,card_db,rules)
                    return
            def_atk = defender.atk
            dealt=_damage_follower(defender,attacker.atk,attacker,state=state)
            if "bane" in attacker.keywords:_destroy_follower(state,defender)
            if not attacker.super_evolved:
                _damage_follower(attacker,def_atk,state=state)
                if "bane" in defender.keywords:_destroy_follower(state,attacker)
            if attacker.super_evolved and defender.hp <= 0:
                _leader_damage(state,{1-pid:1},card_db,rules)
        if 'drain' in attacker.keywords and opp.hp>0:
            _heal(state,pid,dealt,card_db,rules)
        _cleanup_board(state, card_db, rules)
        return

    if action.kind == "END_TURN":
        if me.extra_pp_pending and me.pp>=1:cancel_extra_pp(me,state.turn)
        # Crests precede board end effects. Snapshot existing board first.
        end_amulet_count=len(me.amulets)+me.prayers
        end_followers=sorted(me.board+me.amulets,key=lambda x:x.uid)
        if eq.enabled(rules):
            eq.queue_end_turn(sys.modules[__name__],state,pid,card_db,rules)
            eq.drain(sys.modules[__name__],state,card_db,rules)
            for f in me.board:f.crest_temp_attack_limit=0;f.crest_temp_no_attack=False
        else:
            ce.end_turn(sys.modules[__name__],state,pid,card_db,rules)
            wp.end(sys.modules[__name__],state,pid,card_db,rules)
            if state.phase=='DONE':return
            ds.run(sys.modules[__name__],am,state,pid,card_db,rules,'end')
            if state.phase=='DONE':return
            for f in end_followers:
                if isinstance(f,am.Amulet):
                    am.end_amulet(sys.modules[__name__],state,pid,f,card_db,rules,end_amulet_count)
                    if state.phase=='DONE':return
                    continue
                if f not in me.board:continue
                eff=f.field_effects(card_db)
                if f.hp>0 and eff.get('end_evolve') and not f.evolved:
                    _effect_evolve(state,pid,f,card_db,rules)
                if f.hp>0 and (n:=eff.get('end_heal')):
                    _heal(state,pid,n[1] if f.evolved else n[0],card_db,rules)
                if f.hp>0 and eff.get('exact_ops'):_exact_ops(state,pid,eff['exact_ops'].get('end',[]),card_db,rules,f=f)
                if f in me.board and (eff.get('banish_own_end') or f.crest_banish_own_end):_banish_follower(state,pid,f,card_db,rules)
                f.crest_temp_attack_limit=0
                f.crest_temp_no_attack=False
                _cleanup_board(state,card_db,rules)
                if state.phase=='DONE':return
        if state.phase=='DONE':return
        for f in me.board:
            if "royal_attack_lock" in f.keywords:f.keywords.remove("royal_attack_lock")
            if f.gd_temp_atk:f.atk=max(0,f.atk-f.gd_temp_atk);f.gd_temp_atk=0
        me.prior_face_attack=me.current_face_attack
        lazuli11.expire_turn(sys.modules[__name__],state,pid)
        me.hand[:]=[cid.prior if isinstance(cid,_EvolveTempCost) else cid for cid in me.hand]
        wp.before_end(sys.modules[__name__],state,pid,card_db)
        if me.hp<=12:
            for j,cid in enumerate(me.hand):
                if card_db[cid].effects.get('low_hp_end_discount'):
                    me.hand[j]=_HandCost(cid,max(0,persistent_cost(cid,card_db)-1))
        for f in opp.board:
            if f.stealth_until_enemy_end:
                _reveal(f);f.stealth_until_enemy_end=False
        expiring=[f for f in opp.board if f.field_effects(card_db).get('expire_enemy_end')]
        if expiring:
            for f in expiring:
                _destroy_follower(state,f)
            _cleanup_board(state,card_db,rules)
            if state.phase=='DONE':return
        eq.drain(sys.modules[__name__],state,card_db,rules)
        if state.phase=='DONE':return
        if pid == 1:
            state.turn += 1
        if state.turn > rules["max_turns"]:
            state.winner = None
            state.phase = "DONE"
            return
        _start_turn(state, 1 - pid, rules, card_db)


def format_action(state: GameState, action: Action, card_db: Dict[str, CardDef]) -> str:
    me = state.players[state.current_player]
    opp = state.players[1 - state.current_player]
    if action.kind=="FUSE":return f"「{card_db[me.hand[action.src]].name}」に{len(action.hand_targets)}枚融合"
    if action.kind == "PLAY":
        cname = card_db[me.hand[action.src]].name
        if action.hand_targets:
            names=','.join(card_db[me.hand[j]].name for j in action.hand_targets)
            return f"「{cname}」をプレイ（選択手札 {names}）"
        if action.board_targets and card_db[me.hand[action.src]].effects.get('mixed_destroy_count'):
            names=[card_db[t.card_id].name if kind!='prayer' else 'エイラの祈祷' for kind,t in (aa.target(me,opp,k) for k in action.board_targets) if t is not None]
            return f"「{cname}」をプレイ（対象: {','.join(names)}）"
        if action.board_targets:
            return f"「{cname}」をプレイ（対象: {','.join(card_db[(opp.board if any(card_db[me.hand[action.src]].effects.get(k) for k in ('two_enemy_destroy','two_enemy_damage')) else me.board)[j].card_id].name for j in action.board_targets)}）"
        if action.modes:
            return f"「{cname}」をプレイ（モード {','.join(str(m+1) for m in action.modes)}）"
        if card_db[me.hand[action.src]].effects.get('hand_play_amulet') and action.dst>=0:
            return f"「{cname}」をプレイ（対象: 自分の手札 {card_db[me.hand[action.dst]].name}）"
        if card_db[me.hand[action.src]].effects.get('discount_own_hand'):
            return f"「{cname}」をプレイ（対象: 自分の手札 {card_db[me.hand[action.dst]].name}）"
        if _exact_targets(card_db[me.hand[action.src]].effects,('play',),me.combo+1)in (['own_other_buff'],['own_buff'],['own_other_grant'],['sacrifice_draw'],['sacrifice_random_enemy'],['grant_respawn'],['sc_own_attack_limit'],['sc_own_named_destroy'],['faith_target_evolve']) and 0<=action.dst<len(me.board):
            return f"「{cname}」をプレイ（対象: 味方 {card_db[me.board[action.dst].card_id].name}）"
        if any(x.startswith('mixed_destroy') or x=='mixed_bounce_own' for x in _exact_targets(card_db[me.hand[action.src]].effects,('play',),me.combo+1)) and action.dst>=0:
            kind,t=aa.target(me,opp,action.dst)
            if t is not None:return f"「{cname}」をプレイ（対象: {card_db[t.card_id].name if kind!='prayer' else 'エイラの祈祷'}）"
        if 0 <= action.dst < len(opp.board):
            tname = card_db[opp.board[action.dst].card_id].name
            return f"「{cname}」をプレイ（対象: 相手 {tname}）"
        return f"「{cname}」をプレイ"
    if action.kind == "ACT":
        return f"「{card_db[me.amulets[action.src].card_id].name}」をアクト"
    if action.kind == "EVO":
        return f"「{card_db[me.board[action.src].card_id].name}」を進化"
    if action.kind == "SUPER_EVO":
        return f"「{card_db[me.board[action.src].card_id].name}」を超進化"
    if action.kind == "ATTACK":
        aname = card_db[me.board[action.src].card_id].name
        if action.dst == -1:
            return f"「{aname}」で相手リーダーへ攻撃"
        tname = card_db[opp.board[action.dst].card_id].name
        return f"「{aname}」で相手「{tname}」にトレード"
    if action.kind == "EXTRA_PP":
        return "エクストラPPを使用"
    return "ターン終了"

