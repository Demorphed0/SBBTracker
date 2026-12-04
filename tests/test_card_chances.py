"""Per-card slay and quest chances from the simulator's fights."""
from sbbtracker import card_chances


def char(id, attack, health, position, quest=0, tribes=()):
    return {'id': id, 'attack': attack, 'health': health, 'golden': False, 'cost': 3, 'position': position,
            'tribes': list(tribes), 'quest_counter': quest}


BOARDS = {
    'me': {'hero': 'SBB_HERO_GWEN', 'level': 4, 'treasures': [], 'spells': [], 'hand': [], 'characters': [
        char('SBB_CHARACTER_LOBO', 10, 10, 1),  # Southern Siren, a slay
        char('SBB_CHARACTER_QUESTINGPRINCESS', 8, 8, 3, quest=1, tribes=['good', 'royal']),  # one slay from done
        char('SBB_CHARACTER_SHEEP', 1, 1, 4)]},
    'them': {'hero': 'SBB_HERO_GWEN', 'level': 4, 'treasures': [], 'spells': [], 'hand': [], 'characters': [
        char('SBB_CHARACTER_SHEEP', 2, 3, 1), char('SBB_CHARACTER_SHEEP', 20, 25, 2)]},
}


def test_chances_per_card():
    fights = card_chances.simulate_brawl(BOARDS, 200)
    chances = card_chances.card_chances(fights)
    assert set(chances) == {'me'}  # nothing on their board can slay or quest
    siren, princess = chances['me'][0], chances['me'][2]  # keyed by 0-based board slot, like the board comps
    assert set(siren) == {'slay'} and 0 < siren['slay'] <= 100
    assert set(princess) == {'slay', 'quest'}
    assert princess['quest'] == princess['slay']  # her quest needs exactly one slay
    assert 3 not in chances['me']  # the sheep


def test_combat_results_are_kept():
    fights = card_chances.simulate_brawl(BOARDS, 5)
    assert len(fights) == 5 and all(result.win_id in ('me', 'them', None) for result, _ in fights)


def test_shop_only_quests_are_left_out():
    # Princess Night's quest is buying Dwarves, which can't happen in a fight
    boards = {**BOARDS, 'them': {**BOARDS['them'], 'characters': [char('SBB_CHARACTER_PRINCESSNIGHT', 5, 5, 1, quest=4)]}}
    chances = card_chances.card_chances(card_chances.simulate_brawl(boards, 20))
    assert 'them' not in chances
