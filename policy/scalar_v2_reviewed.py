"""Experimental pure scalar evaluation v2. Exact role lookups, one board traversal per side."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from .frozen import check, deck, digest, file_sha
from .roles import Versions, baselines


def version(r):
    base = Versions.capture(r)
    return replace(base, evaluate=digest(["one-pass-v2", base.evaluate, file_sha(Path(__file__))]))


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


def candidate(r, table, own, enemy, policy_seed):
    _, adaptive = baselines()

    class ScalarCandidate(ScalarMixin, adaptive):
        pass

    check(own in r.COACH and enemy in r.CLASSES, "fixed deck or class")
    isolated = SimpleNamespace(E=r.E, LAB=r.LAB, RULES=deepcopy(r.RULES),
                               CARDS=deepcopy(r.CARDS), invariant=r.invariant)
    obj = ScalarCandidate(isolated, deck(own), own["class"], enemy, r.COACH, policy_seed)
    obj.version = version(r)
    obj._weights = None
    obj.role_status = "loop_only"
    if table is not None:
        try:
            obj._weights = table.install(r, obj.version)
            obj.role_status = "installed"
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            obj.role_status = "fallback"
    return obj
