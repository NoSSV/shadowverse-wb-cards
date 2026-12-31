"""EXPERIMENTAL FIFO effect queue, disabled unless explicit rule is enabled.

Official Cygames FAQ: Fanfare precedes entry observers, newly triggered
effects append after pending effects, a field source that has left cannot
resolve, and silencing an already queued source does not clear its payload.
https://shadowverse-wb.com/ja/usersupport/?tab=1
This checkpoint does NOT register new card support.
"""
from dataclasses import dataclass
import copy

@dataclass(frozen=True)
class Pending:
    kind: str
    owner: int
    source_uid: int = -1
    source_zone: str = ''
    target_owner: int = -1
    target_uid: int = -1
    payload: object = None

class QueuedDiscards(list):
    """Removed values remain available for count; triggers already captured."""

def experimental_card(row,e):
    """Verify exact official snapshot only; this card remains excluded from
    production coverage/registry and cannot be played without opt-in rules."""
    expected='相手のフォロワーが場に出たとき、それとこれを破壊。'
    if (row['id']!='10911210' or row['kind']!='アミュレット' or row['cost']!=3
        or row.get('specials') or row.get('evo_text') not in ('',row['rules_text'])
        or ''.join(row['rules_text'].split())!=expected):
        raise ValueError('experimental trap source contract mismatch')
    return e.CardDef(row['id'],row['name'],row['cost'],'amulet',row['atk'],row['hp'],(),{'on_enemy_spawn_destroy':True,'experimental_only':True})

def enabled(rules):
    return bool(rules.get('experimental_event_queue'))

def push(state,kind,owner,source_uid=-1,source_zone='',target_owner=-1,target_uid=-1,payload=None):
    # Copy payload at trigger event. The source need not retain its abilities.
    state.pending_effects.append(Pending(kind,owner,source_uid,source_zone,target_owner,target_uid,copy.deepcopy(payload)))

def live(state,owner,uid,zone='follower'):
    if owner not in (0,1):return None
    p=state.players[owner]
    if zone=='follower':return next((f for f in p.board if f.uid==uid and f.hp>0),None)
    if zone=='amulet':return next((a for a in p.amulets if a.uid==uid),None)
    return None

def drain(e,state,cards,rules,max_events=10000):
    if not enabled(rules) or state.draining_effects:return
    state.draining_effects=True
    try:
        n=0
        while state.pending_effects and state.phase!='DONE':
            n+=1
            if n>max_events:raise RuntimeError('experimental effect queue budget exceeded')
            evt=state.pending_effects.pop(0)
            if rules.get('trace_event_queue'):
                state.effect_trace.append((evt.kind,evt.owner,evt.source_uid,evt.target_owner,evt.target_uid))
            execute(e,state,evt,cards,rules)
            e._cleanup_board(state,cards,rules)
        if state.phase=='DONE':state.pending_effects.clear()
    finally:
        state.draining_effects=False

ENTRY_KEYS=('royal_soldier_observer','gildaria_observer','on_spawn_named_rush','on_spawn_named_heal',
            'cost5_entry_evolve','sc_on_other_spawn','sc_golem_spawn_damage','on_other_abyss_spawn_rush',
            'on_dead_spawn_storm','on_dead_spawn_macmillan','af_entry_heal','af_entry_rush',
            'af_entry_random_damage','af_entry_random_destroy','puppet_spawn_enemy_damage','snowman_entry_buff','p11_snow_spawn_draw')

def queue_entry(e,state,pid,f,cards,rules):
    """Capture source eligibility at entry. Per-source events are ordered by UID;
    entering card's own entry precedes other field observers. Native entry vs
    specific crest ordering remains a migration audit item."""
    p,opp=state.players[pid],state.players[1-pid]
    own=f.field_effects(cards)
    target_def=cards[f.card_id]
    meta={'id':f.card_id,'cost':target_def.cost,'dead':f.dead_trait,'class':own.get('class_name'),
          'tribes':own.get('official_tribes',()),'artifact':own.get('artifact_type',False),
          'puppet':own.get('puppet',False),'snowman':own.get('snowman',False)}
    # Official Experiment Q&A: if four preceded Sephi's two summons,
    # the first is 2/2 and the second 5/5. The condition is evaluated when
    # each distinct entry occurs, not after the complete summoning effect.
    entry_ops=[]
    for op in own.get('exact_ops',{}).get('entry',[]):
        if op[0]=='sc_experiment_entry':
            if p.sc_experiment_count>=6:entry_ops.append(['self_buff',3,3])
        else:entry_ops.append(op)
    if own.get('entry_heal_leader') or entry_ops:
        push(state,'native_entry',pid,f.uid,'follower',pid,f.uid,
             {'heal':own.get('entry_heal_leader',0),'ops':entry_ops})
    peer_traps=[]
    # Field observers use source ownership and creation order, snapshot the
    # effect flags now, and only test source survival at resolution.
    sources=sorted([(pid,x,'follower') for x in p.board]+[(pid,x,'amulet') for x in p.amulets]+[(1-pid,x,'amulet') for x in opp.amulets],
                   key=lambda v:(v[0]!=state.current_player,v[1].uid))
    for owner,source,zone in sources:
        if zone=='follower':
            if source.hp<=0:continue
            eff=source.field_effects(cards)
            payload={k:eff[k] for k in ENTRY_KEYS if k in eff}
            if not payload:continue
            push(state,'field_entry',owner,source.uid,zone,pid,f.uid,{'effects':payload,'meta':meta})
        else:
            eff=cards[source.card_id].effects
            if owner==pid:
                if eff.get('on_follower_spawn_buff') or (eff.get('on_fairy_spawn_damage') and '妖精' in meta['tribes']):
                    push(state,'amulet_entry',owner,source.uid,zone,pid,f.uid,{'buff':eff.get('on_follower_spawn_buff'),'damage':eff.get('on_fairy_spawn_damage') if '妖精' in meta['tribes'] else 0})
            elif eff.get('on_enemy_spawn_destroy'):
                if rules.get('user_rulings_v26'):peer_traps.append((owner,source.uid,zone))
                else:push(state,'trap',owner,source.uid,zone,pid,f.uid)
    for cid in tuple(p.crests):
        data=cards[cid].effects['crest_definition']
        ping=data.get('own_spawn_ping',0) if state.current_player==pid else 0
        spec=data.get('spawn_tribe')
        buff=spec[1:] if spec and spec[0] in meta['tribes'] else None
        storm=bool(data.get('experimental_named_storm')==f.card_id and state.current_player==pid and cid not in p.crest_play_used)
        if storm:p.crest_play_used.add(cid)
        snow_count=data.get('p11_snow_spawn_count',0) if meta['snowman'] or 'スノーマン' in meta['tribes'] else 0
        if ping or buff or storm or snow_count:push(state,'crest_entry',pid,target_owner=pid,target_uid=f.uid,payload={'cid':cid,'ping':ping,'buff':buff,'storm':storm,'p11_snow_count':snow_count})
    if f.card_id=='10631110':
        # Existing faith/hand observer remains a bundled migration checkpoint.
        push(state,'faith_entry',pid,target_owner=pid,target_uid=f.uid,payload=f.card_id)
    for owner,uid,zone in peer_traps:
        push(state,'trap',owner,uid,zone,pid,f.uid)

def order_peer_play_observers(state,uid):
    # The new card's native entry precedes play observers; the field and
    # opposing trap observers of this same entry follow them.
    evt=state.pending_effects.pop()
    for j,prior in enumerate(state.pending_effects):
        if prior.target_uid==uid and prior.kind in ('field_entry','amulet_entry','crest_entry','faith_entry','trap'):
            state.pending_effects.insert(j,evt)
            return
    state.pending_effects.append(evt)

def queue_deaths(e,state,dead,removed_amulets,cards):
    combined=[(pid,f,None) for pid,f in dead]+list(removed_amulets)
    for pid,source,observers in sorted(combined,key=lambda v:(v[0]!=state.current_player,v[1].uid if v[1] is not None else 10**9)):
        if observers is not None:
            if source is not None:
                ops=cards[source.card_id].effects.get('exact_ops',{}).get('death',[])
                if ops:push(state,'amulet_last_words',pid,payload={'ops':ops})
            for f in sorted(observers,key=lambda o:o.uid):
                push(state,'olmerio_destroy',pid,f.uid,'follower')
            continue
        eff=source.field_effects(cards) if not source.no_last_words else {}
        payload={k:eff[k] for k in ('death_damage','death_add_hand','death_draw','death_self_damage','death_summon') if k in eff}
        payload['ops']=eff.get('exact_ops',{}).get('death',[])
        payload['respawn']=source.granted_respawn
        payload['cid']=source.card_id
        if payload['ops'] or payload['respawn'] or len(payload)>3:
            push(state,'follower_last_words',pid,payload=payload)

def execute(e,state,evt,cards,rules):
    pid=evt.owner;p=state.players[pid];opp=state.players[1-pid]
    source=live(state,pid,evt.source_uid,evt.source_zone) if evt.source_zone else None
    if evt.source_zone and source is None:return
    target=live(state,evt.target_owner,evt.target_uid)
    d=evt.payload or {};kind=evt.kind
    if kind=='trap':
        # Resolve the selected occurrence only; source destruction independent
        # of target present/immunity. Both removals precede Last Words queue.
        if target is None and rules.get('user_rulings_v26'):return
        if target is not None:e._destroy_follower(state,target)
        removed=e.am.remove_destroyed(e,state,pid,source,cards,rules)
        e._cleanup_board(state,cards,rules,destroyed_amulets=(() if removed is None else (removed,)))
    elif kind=='p11_bz_grant_snowman':
        if target is not None:target.bz_granted_snowman=True
    elif kind=='native_entry':
        if d['heal']:e._heal(state,pid,d['heal'],cards,rules)
        e._exact_ops(state,pid,d['ops'],cards,rules,f=source)
    elif kind=='amulet_entry':
        if target is not None and d['buff']:e._grow(state,pid,target,*d['buff'],cards,rules)
        if d['damage']:
            t=e._effect_random(state,[f for f in opp.board if f.hp>0])
            if t is not None:e._damage_follower(t,d['damage'],state=state)
    elif kind=='field_entry':
        eff,meta=d['effects'],d['meta']
        same=source.uid==evt.target_uid
        if eff.get('royal_soldier_observer') and '兵士' in meta['tribes']:
            if target is not None:e._grow(state,pid,target,2,0,cards,rules);e._grant(target,'rush')
            e._grow(state,pid,source,1,0,cards,rules)
        if not same and eff.get('gildaria_observer') and pid==state.current_player and target is not None:e._grant(target,'rush')
        if eff.get('on_spawn_named_rush')==meta['id'] and target is not None:e._grant(target,'rush')
        if eff.get('on_spawn_named_heal')==meta['id']:e._heal(state,pid,1,cards,rules)
        if not same and eff.get('cost5_entry_evolve') and meta['cost']>=5 and target is not None:e._effect_evolve(state,pid,target,cards,rules)
        if not same and eff.get('sc_on_other_spawn'):
            if target is not None:e._grant(target,'rush')
            e._boost_hand(p,1,cards)
        if meta['id'] in ('90031110','90031120') and (n:=eff.get('sc_golem_spawn_damage')):
            t=e._effect_random(state,[f for f in opp.board if f.hp>0])
            if t is not None:e._damage_follower(t,n,source,state=state)
        if not same and eff.get('on_other_abyss_spawn_rush') and meta['class']=='ナイトメア' and target is not None:e._grant(target,'rush')
        if meta['dead'] and eff.get('on_dead_spawn_storm') and target is not None:e._grant(target,'storm')
        if meta['dead'] and eff.get('on_dead_spawn_macmillan') and pid==state.current_player:
            if target is not None:e._grow(state,pid,target,1,0,cards,rules);e._grant(target,'rush');e._grant(target,'ward')
            e._leader_damage(state,{1-pid:1},cards,rules,source)
        if meta['puppet'] and (n:=eff.get('puppet_spawn_enemy_damage')):e._leader_damage(state,{1-pid:n},cards,rules,source)
        if meta['snowman'] and not same and (n:=eff.get('snowman_entry_buff')) and target is not None:e._grow(state,pid,target,n,0,cards,rules);e._grant(target,'rush')
        if (meta['snowman'] or 'スノーマン' in meta['tribes']) and eff.get('p11_snow_spawn_draw'):
            e._draw_cards(state,pid,eff['p11_snow_spawn_draw'],rules)
        if meta['artifact']:
            if eff.get('af_entry_heal'):e._heal(state,pid,eff['af_entry_heal'],cards,rules)
            if eff.get('af_entry_rush') and target is not None:e._grant(target,'rush')
            if eff.get('af_entry_random_damage'):
                t=e._effect_random(state,[f for f in opp.board if f.hp>0])
                if t is not None:e._damage_follower(t,eff['af_entry_random_damage'],source,state=state)
            if eff.get('af_entry_random_destroy'):
                t=e._effect_random(state,[f for f in opp.board if f.hp>0])
                if t is not None:e._destroy_follower(state,t)
    elif kind=='crest_entry':
        if d['cid'] not in p.crests:return
        if d['ping']:e._leader_damage(state,{1-pid:d['ping']},cards,rules)
        if d['buff'] and target is not None:e._grow(state,pid,target,*d['buff'],cards,rules)
        if d.get('storm') and target is not None:e._grant(target,'storm')
        if d.get('p11_snow_count') and p.crests[d['cid']] is not None:p.crests[d['cid']]+=d['p11_snow_count']
    elif kind=='faith_entry':
        # Faith increments for actual entry even if entrant leaves before
        # resolve; hand occurrence identity is not yet individually captured.
        from types import SimpleNamespace
        e.fe.spawn(e,state,pid,cards,rules,SimpleNamespace(card_id=evt.payload))
    elif kind=='amulet_last_words':
        e._exact_ops(state,pid,d['ops'],cards,rules)
    elif kind=='follower_last_words':
        if d.get('death_damage'):e._leader_damage(state,{1-pid:d['death_damage']},cards,rules)
        if d.get('death_add_hand') and len(p.hand)<rules['max_hand']:p.hand.append(d['death_add_hand'])
        if d.get('death_draw'):e._draw_cards(state,pid,d['death_draw'],rules)
        if d.get('death_self_damage') and state.phase!='DONE':e._leader_damage(state,{pid:d['death_self_damage']},cards,rules)
        if d.get('death_summon'):e._spawn_follower(state,pid,d['death_summon'],cards,rules)
        e._exact_ops(state,pid,d['ops'],cards,rules)
        for _ in range(d['respawn']):
            if state.phase!='DONE':e._spawn_follower(state,pid,d['cid'],cards,rules)
    elif kind=='olmerio_destroy':
        source.olmerio_step=(source.olmerio_step+1)%3
        if source.olmerio_step==1:
            available=[f for f in opp.board if f.hp>0]
            for _ in range(min(2,len(available))):
                t=e._effect_random(state,available);available.remove(t);e._damage_follower(t,3,source,state=state)
        elif source.olmerio_step==2:e._heal(state,pid,2,cards,rules)
        else:e._spawn_follower(state,pid,'90061110',cards,rules)
    elif kind=='heal_crest':
        if evt.payload in p.crests:e._leader_damage(state,{pid:1},cards,rules)
    elif kind=='heal_prayer':
        # Individual prayer UID migration outstanding.
        if evt.payload<p.prayers:
            for t in tuple(p.board):
                if t.hp>0:e._grow(state,pid,t,1,1,cards,rules)
    elif kind=='heal_field':
        if d['evolve'] and not source.evolved:e._effect_evolve(state,pid,source,cards,rules)
        if d.get('ping'):
            t=e._effect_random(state,[f for f in opp.board if f.hp>0])
            if t is not None:e._damage_follower(t,d['ping'],source,state=state)
        if d['destroy']:
            t=e._effect_random(state,[f for f in opp.board if f.hp>0])
            if t is not None:e._destroy_follower(state,t)
    elif kind=='buff_heal':e._heal(state,pid,1,cards,rules)
    elif kind=='buff_ops':e._exact_ops(state,pid,d['ops'],cards,rules,f=source)
    elif kind=='evolved_self':e._exact_ops(state,pid,d['ops'],cards,rules,f=source)
    elif kind=='evolved_heal':e._heal(state,pid,d['n'],cards,rules)
    elif kind=='evolved_faith':e.fe.evolution(e,state,pid,cards,rules)
    elif kind=='banish_field':
        if d.get('own_banish_heal'):e._heal(state,pid,d['own_banish_heal'],cards,rules)
        if d.get('own_banish_dead_buff'):
            t=e._effect_random(state,[f for f in p.board if f.hp>0 and f.dead_trait])
            if t is not None:e._grow(state,pid,t,2,2,cards,rules);e._grant(t,'rush')
        if d.get('own_banish_skeleton'):
            t=e._spawn_follower(state,pid,'90051110',cards,rules)
            if t is not None:e._grow(state,pid,t,2,4,cards,rules);e._grant(t,'ward')
    elif kind=='banish_copy':
        f=e.Follower(**d);e._spawn_follower(state,pid,f.card_id,cards,rules,copy_from=f)
    elif kind=='amulet_banish_heal':e._heal(state,pid,d['n'],cards,rules)
    elif kind=='legacy_vampy':
        if p.vampy_crest_count:
            f=e._spawn_follower(state,pid,'90051120',cards,rules)
            if f is not None:e._grant(f,'rush')
    elif kind=='attack_honey':
        if target is not None:e._grant(source,'barrier');target.crest_attack_lock=True;target.crest_banish_own_end=True
    elif kind=='attack_crest':
        if d['cid'] not in p.crests:return
        e.bz11.attack(e,state,pid,cards[d['cid']].effects['crest_definition'],cards,rules,source)
        if d['named']:e._grow(state,pid,source,1,0,cards,rules)
        if d['twice'] and target is not None:source.crest_temp_attack_limit=max(source.crest_temp_attack_limit,2)
        if d.get('heal'):e._heal(state,pid,d['heal'],cards,rules)
    elif kind=='attack_native':
        e.adv11.attack_aoe(e,state,pid,source,cards,rules,attack_target=target)
        if d.get('p11_follower_twice') and target is not None:source.crest_temp_attack_limit=max(source.crest_temp_attack_limit,2)
        if d['barrier']:
            e._grant(source,'barrier')
            if target is not None:source.crest_temp_attack_limit=max(2,source.crest_temp_attack_limit)
        if target is not None:
            for _ in range(d['reps']):
                if target.hp<=0:break
                e._damage_follower(target,d['repeat_damage'],source,state=state)
            if d['strike'] and target.hp>0:e._damage_follower(target,source.atk,source,state=state)
        e._exact_ops(state,pid,d['ops'],cards,rules,f=source)
    elif kind=='clash':
        if target is not None:
            if d['destroy']:e._destroy_follower(state,target)
            if d['damage']:e._damage_follower(target,d['damage'],source,state=state)
    elif kind=='discarded_hand':
        e._exact_ops(state,pid,d['ops'],cards,rules)
        if d['cost'] is not None and state.phase!='DONE':
            if len(p.hand)<rules['max_hand']:p.hand.append(e._HandCost(d['cid'],d['cost']))
            else:p.grave+=1
    elif kind=='act_field':e._exact_ops(state,pid,d['ops'],cards,rules,f=source)
    elif kind=='experimental_ep_act':e.experimental_recovery.on_act(e,state,pid,cards,rules,d['prior'])
    elif kind=='experimental_fusion_observer':
        if d['observer']=='asset':e._exact_ops(state,pid,[['all_enemy_damage',1]],cards,rules,f=source)
        elif d['observer']=='gentleman':e._exact_ops(state,pid,[['random_destroy'],['heal',2]],cards,rules,f=source)
    elif kind=='act_crest':e.wp.act(e,state,pid,cards,rules,[evt.payload])
    elif kind=='amulet_spell_count':e.am.shift_count(e,state,pid,source,evt.payload,cards,rules)
    elif kind=='end_crest':
        if d['cid'] in p.crests:e._exact_ops(state,pid,d['ops'],cards,rules)
    elif kind=='direct_end':e.ds.run(e,e.am,state,pid,cards,rules,'end')
    elif kind=='direct_start':e.ds.run(e,e.am,state,pid,cards,rules,'start')
    elif kind=='crest_start':
        if d['expired'] or d['cid'] in p.crests:e._exact_ops(state,pid,d['ops'],cards,rules)
    elif kind=='end_amulet':e.am.end_amulet(e,state,pid,source,cards,rules,d['count'])
    elif kind=='end_follower':
        if d['evolve'] and not source.evolved:e._effect_evolve(state,pid,source,cards,rules)
        if d['heal']:e._heal(state,pid,d['heal'][1 if source.evolved else 0],cards,rules)
        e._exact_ops(state,pid,d['ops'],cards,rules,f=source)
        if d['banish'] and source in p.board:e._banish_follower(state,pid,source,cards,rules)
    elif kind=='p11_alice_neutral_evolve':e.aj11.resolve_neutral_evolve(e,state,pid,cards,rules)
    elif kind=='play_observers':
        # This event is inserted before Fanfare's nested entries.
        cdef=cards[d['id']]
        if d.get('virtual_spell'):cdef=e.CardDef(cdef.id,cdef.name,d['cost'],'spell',0,0,(),{})
        if d['enhanced']:e.fe.enhance(e,state,pid,cards,rules)
        e.ce.play(e,state,pid,cards,rules,tuple(cid for cid in d['crests'] if cid in p.crests),d['enhanced'],cdef,target)
        e.adv11.resolve_play(e,state,pid,cards,rules,[(f,kind) for uid,kind in d.get('adv',[]) if (f:=live(state,pid,uid)) is not None],target)
        for uid,what in d['spell']:
            observer=live(state,pid,uid)
            if observer is not None:e.rc.resolve_spell(e,state,pid,[(observer,what)],cards,rules)
    else:raise ValueError('unknown queued event '+kind)

def queue_heal(e,state,pid,n,cards,rules):
    """Mutate leader HP now; observers are queued. Legacy prayer instances
    still require stable individual identity before production activation."""
    # Recovering +0 is still an attempted heal and queues applicable observers.
    if n<0:raise ValueError('negative leader heal')
    if state.phase=='DONE':return
    p=state.players[pid];p.hp=min(p.hp_cap if p.hp_cap is not None else rules['max_hp'],p.hp+n)
    if pid!=state.current_player:return
    if not p.crest_heal_ping:
        cid=next((cid for cid in p.crests if cards[cid].effects['crest_definition'].get('heal_ping')),None)
        if cid is not None:
            p.crest_heal_ping=True
            push(state,'heal_crest',pid,payload=cid)
    for i in range(p.prayers):push(state,'heal_prayer',pid,payload=i)
    for source in sorted(p.board,key=lambda f:f.uid):
        if source.hp<=0:continue
        eff=source.field_effects(cards)
        evo=eff.get('on_own_heal_evolve') and not source.evolved
        destroy=eff.get('on_own_heal_destroy')
        ping=eff.get('p11_own_heal_ping',0)
        if evo or destroy or ping:push(state,'heal_field',pid,source.uid,'follower',payload={'evolve':bool(evo),'destroy':bool(destroy),'ping':ping})

def queue_banish(e,state,pid,f,cards,rules):
    active=state.current_player
    for source in sorted(state.players[active].board,key=lambda f:f.uid):
        if source.hp<=0 or state.phase=='DONE':continue
        eff=source.field_effects(cards)
        if active==pid:
            data={k:eff[k] for k in ('own_banish_heal','own_banish_dead_buff','own_banish_skeleton') if k in eff}
            if data:push(state,'banish_field',active,source.uid,'follower',payload=data)
        elif f is not None and eff.get('enemy_banish_copy'):
            push(state,'banish_copy',active,source.uid,'follower',payload=vars(f.clone()))

def queue_end_turn(e,state,pid,cards,rules):
    """Snapshot active end-turn effects before execution. Relative source
    priority mirrors the existing engine and needs official cross-check."""
    p,opp=state.players[pid],state.players[1-pid]
    for cid in tuple(p.crests):
        d=cards[cid].effects['crest_definition'];n=d.get('end_board_cost')
        if n is None or any(cards[f.card_id].cost>=n and f.hp>0 for f in p.board) or any(cards[a.card_id].cost>=n for a in p.amulets):
            sequence=d.get('experimental_end_sequence')
            if sequence:
                j=p.crest_sequence.get(cid,0)
                if d['experimental_wrap']:j%=len(sequence)
                if j<len(sequence):
                    push(state,'end_crest',pid,payload={'cid':cid,'ops':sequence[j]});p.crest_sequence[cid]=j+1
            elif (ops:=d.get('end')):push(state,'end_crest',pid,payload={'cid':cid,'ops':ops})
    for cid in tuple(opp.crests):
        if (ops:=cards[cid].effects['crest_definition'].get('wp_enemy_end')):
            push(state,'end_crest',1-pid,payload={'cid':cid,'ops':ops})
    push(state,'direct_end',pid)
    amulet_count=len(p.amulets)+p.prayers
    for f in sorted(p.board+p.amulets,key=lambda x:x.uid):
        if isinstance(f,e.am.Amulet):
            eff=cards[f.card_id].effects
            if any(eff.get(k) for k in ('sequential_city_end','destroy_on_cost_history','end_amulet_count_damage')) or eff.get('exact_ops',{}).get('end'):
                push(state,'end_amulet',pid,f.uid,'amulet',payload={'count':amulet_count})
        elif f.hp>0:
            eff=f.field_effects(cards)
            data={'evolve':bool(eff.get('end_evolve') and not f.evolved),
                  'heal':eff.get('end_heal'), 'ops':e._active_ops(eff.get('exact_ops',{}).get('end',[]),p.combo),
                  'banish':bool(eff.get('banish_own_end') or f.crest_banish_own_end)}
            if any(data.values()):push(state,'end_follower',pid,f.uid,'follower',payload=data)
