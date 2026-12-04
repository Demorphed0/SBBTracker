"""The card library's card list and filters."""
import os
import tempfile

# sbbtracker.paths creates its data folders on import, so keep them out of the real APPDATA
os.environ["APPDATA"] = tempfile.mkdtemp()

from sbbtracker.windows.card_library import card_html, load_cards, matches  # noqa: E402

CARDS = load_cards()


def by_name(name):
    return next(card for card in CARDS if card["name"] == name)


def test_only_pool_characters_treasures_and_spells():
    types = {card["type"] for card in CARDS}
    assert types == {"Character", "Treasure", "Spell"}
    assert len({card["id"] for card in CARDS}) == len(CARDS)  # no golden copies
    assert all(not card["id"].startswith("GOLDEN_") for card in CARDS)


def test_card_details():
    siren = by_name("Southern Siren")
    assert (siren["type"], siren["tier"], siren["attack"], siren["health"]) == ("Character", 5, 10, 10)
    assert siren["tribes"] == ["Evil", "Monster"] and siren["keywords"] == ["Slay"]
    # spell categories aren't tribes, and LastBreath reads as two words
    assert by_name("Turkish Delight")["tribes"] == []
    assert "Last Breath" in by_name("Black Cat")["keywords"]


def test_filters():
    slay_animals = [card["name"] for card in CARDS if matches(card, tribe="Animal", keyword="Slay")]
    assert "Polywoggle" in slay_animals and "Southern Siren" not in slay_animals
    assert all(card["tier"] == 3 and card["type"] == "Spell" for card in CARDS if matches(card, "Spell", 3))
    assert len([card for card in CARDS if matches(card)]) == len(CARDS)


def test_card_text_gets_a_line_per_part():
    assert card_html("<b>Slay: </b>+2/+2 permanently.<b>Quest:</b> 25 Attack.") == \
        "<b>Slay: </b>+2/+2 permanently.<br><b>Quest:</b> 25 Attack."
    assert card_html("<b>Flying</b>At the start of each brawl") == "<b>Flying</b><br>At the start of each brawl"
    assert card_html("<b>Support</b>: +3 Attack") == "<b>Support</b>: +3 Attack"  # one part, unchanged
