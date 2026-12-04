"""
Runs the battle simulator like sbbbattlesim.simulate, and also works out how often each card on the starting boards
slays and how often it finishes its quest. The simulator only reports totals, so this runs its fights directly and
looks at the players afterwards. Kept free of Qt and of sbbtracker's settings, since the worker processes import it.
"""
import concurrent.futures
import hashlib
import time
from collections import defaultdict
from copy import deepcopy

from sbbbattlesim.combat import fight
from sbbbattlesim.player import Player
from sbbbattlesim.simulate import SimulationStats, from_state
from sbbbattlesim.stats import finalize_adv_stats


def watched_cards(player: Player):
    """ {board position: (can slay, has an unfinished quest)} for the starting characters worth reporting """
    watched = {}
    for position, char in player.starting_board.items():
        if char is None:
            continue
        can_slay = any(getattr(evt, 'slay', False) for evts in char._events.values() for evt in evts)
        # quests that only progress in the shop (e.g. Princess Night's) have no counter in the simulator
        has_quest = char.quest_counter > 0 and type(char)._quest_counter > 0
        if can_slay or has_quest:
            watched[position] = (can_slay, has_quest)
    return watched


def card_events(player: Player, watched):
    """ {board position: {'slay': slayed this fight, 'quest': finished its quest this fight}} """
    slayers = {id(record.event.manager) for record in player.combat_records
               if record.event is not None and getattr(record.event, 'slay', False)}
    finished = {id(char) for char in player.completed_quests}
    events = {}
    for position, (can_slay, has_quest) in watched.items():
        char = player.starting_board[position]
        events[position] = {}
        if can_slay:
            events[position]['slay'] = id(char) in slayers
        if has_quest:
            events[position]['quest'] = id(char) in finished
    return events


def simulate_brawl(data: dict, k: int):
    """ k fights, each as (CombatStats, {player id: card_events}) """
    fights = []
    for _ in range(k):
        players = [Player(id=i, **d) for i, d in deepcopy(data).items()]
        watched = {player.id: watched_cards(player) for player in players}
        result = fight(*players)
        fights.append((result, {player.id: card_events(player, watched[player.id]) for player in players}))
    return fights


def card_chances(fights):
    """ {player id: {board slot (0-6): {'slay': %, 'quest': %}}}, the share of fights where each event happened """
    counts = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for _, events in fights:
        for player_id, cards in events.items():
            for position, happened in cards.items():
                for event, did in happened.items():
                    counts[player_id][position][event] += did
    return {player_id: {position - 1: {event: round(n / len(fights) * 100) for event, n in card.items()}
                        for position, card in cards.items()}
            for player_id, cards in counts.items()}


def simulate(state: dict, t: int = 1, k: int = 1, timeout: int = 30):
    """ sbbbattlesim.simulate, plus card_chances """
    data = from_state(state)
    start = time.perf_counter()
    fights = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=t) as executor:
        futures = [executor.submit(simulate_brawl, data, k) for _ in range(t)]
        for future in concurrent.futures.as_completed(futures, timeout=timeout):
            fights.extend(future.result())

    results = [result for result, _ in fights]
    stats = SimulationStats(
        _id=hashlib.sha256(str(data).encode('utf-8')),
        run_time=time.perf_counter() - start,
        results=results,
        adv_stats=finalize_adv_stats(results),
        raw=data
    )
    return stats, card_chances(fights)
