"""Regression tests for the Player.log format used by the revived (0.74.16) servers."""
import os
import tempfile
from queue import Queue

# sbbtracker.paths creates its data folders on import, so keep them out of the real APPDATA
os.environ["APPDATA"] = tempfile.mkdtemp()

from sbbtracker.parsers import log_parser as lp  # noqa: E402

ME = "PlayerOne1<U>=='PlayerOne1234'==00000000000000000000000000000001"
LOG = f"""REQUEST MATCHMAKER FOR 8P_RANKED_Atlantis
[MatchQueue] Matched! || MatchId(SessionId): match-one
[RECV] @0 [ActionConnectionInfo] SessionId:shared-session BuildId:0.74.16|Atlantis ServerIP:1.2.3.4 CardDatabaseVersion:cardFile_x
[RECV] @0 [ActionEnterBrawlPhase] {ME} Health:40 Gold:0 XP:0 NextLevelXP:3 Level:2 Place:1 Wins:0 Treasures:0 TeamAlign:Neutral PhoenixAngel<07db9d26> --> Opponent12<x>==' Opponent1234'==00000000000000000000000000000002 Health:40 Gold:0 XP:0 NextLevelXP:3 Level:2 Place:1 Wins:1 Treasures:0 TeamAlign:Evil TheCursedKing<164da0f6>
[RECV] @0 [ActionCreateCard] TheCursedKing<164da0f6> Opponent12<x>:Hero[0] 0/40 Cost:0
[RECV] @0 [ActionShopkeeperText]
[RECV] @0 [ActionCreateCard] BlackCat<1c707e12> Opponent12<x>:Char[0] 2/2 Cost:2
[RECV] @0 [ActionCreateCard] Crafty<6618383b> PlayerOne1<U>:Char[1] 2/2 Cost:2 Flags:+M
[RECV] @0 [ActionAttack] Crafty<6618383b> --> Melee!0 --> BlackCat<1c707e12>
[RECV] @0 [ActionEnterResultsPhase] {ME} Health:-10 Gold:0 XP:0 NextLevelXP:3 Level:6 Place:3 Wins:0 Treasures:2 TeamAlign:Good KingMidas<3105af65> Placement:5 Dust:50 Rank:0 Crowns:0 WinOfDay:0 {{Copycat<2a1d0904> PlayerOne1<U>:Char[0] 8/30 Cost:4 Flags:+G}}
[MatchQueue] Matched! || MatchId(SessionId): match-two
[RECV] @0 [ActionConnectionInfo] SessionId:shared-session BuildId:0.74.16|Atlantis ServerIP:1.2.3.4 CardDatabaseVersion:cardFile_x
"""


def run_log(tmp_path, monkeypatch):
    log = tmp_path / "Player.log"
    log.write_text(LOG, encoding="utf-8")
    monkeypatch.setattr(lp, "offsetfile", tmp_path / "logfile.offset")

    class Done(Exception):
        pass

    def stop(seconds):
        if seconds < 1:  # the end of a pass over the log; longer sleeps are the reader waiting to retry
            raise Done

    monkeypatch.setattr(lp.time, "sleep", stop)
    queue = Queue()
    try:
        lp.run(queue, log=str(log))
    except Done:
        pass
    updates = []
    while not queue.empty():
        updates.append(queue.get())
    return updates


def test_reader_survives_the_game_swapping_in_a_new_log(tmp_path, monkeypatch):
    # when the game starts, Player.log is briefly missing or locked; the reader must wait for it, not die
    real, calls = lp.SBBPygtail, []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise PermissionError("Player.log is in use")
        return real(*args, **kwargs)

    monkeypatch.setattr(lp, "SBBPygtail", flaky)
    new_games = [u.state.session_id for u in run_log(tmp_path, monkeypatch) if u.job == lp.JOB_NEWGAME]
    assert len(calls) == 2 and new_games == ["match-one", "match-two"]


def test_each_game_gets_its_match_id(tmp_path, monkeypatch):
    new_games = [u.state.session_id for u in run_log(tmp_path, monkeypatch) if u.job == lp.JOB_NEWGAME]
    assert new_games == ["match-one", "match-two"]


def test_shopkeeper_text_does_not_cut_off_the_board(tmp_path, monkeypatch):
    boards = [u.state for u in run_log(tmp_path, monkeypatch) if u.job == lp.JOB_BOARDINFO]
    assert len(boards) == 1
    assert [a.content_id for a in boards[0]["Opponent12"]] == ["TheCursedKing", "BlackCat"]
    assert [a.content_id for a in boards[0]["PlayerOne1"]] == ["Crafty", "PhoenixAngel"]


def test_own_hero_is_filled_in_from_brawl_start(tmp_path, monkeypatch):
    boards = [u.state for u in run_log(tmp_path, monkeypatch) if u.job == lp.JOB_BOARDINFO][0]
    hero = next(a for a in boards["PlayerOne1"] if a.zone == "Hero")
    assert (hero.content_id, hero.cardhealth, hero.slot, hero.level) == ("PhoenixAngel", 40, "0", 2)
    # the opponent's hero was created by the server, so it isn't duplicated, but still gets its level
    opponent_heroes = [a for a in boards["Opponent12"] if a.zone == "Hero"]
    assert [a.level for a in opponent_heroes] == [2]


def test_results_use_placement_not_stale_place(tmp_path, monkeypatch):
    end = [u.state for u in run_log(tmp_path, monkeypatch) if u.job == lp.JOB_ENDGAME]
    assert len(end) == 1
    assert end[0].place == "5"
    assert end[0].heroid == "KingMidas"
    assert end[0].mmr == "0"
