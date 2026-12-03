#!/usr/bin/env python3
"""Pull uploaded SBBTracker matches off the upload Worker, keep them here, and publish hero stats.

Runs from a systemd timer. Raw matches (which contain player names and ids) never leave this machine;
only per-hero aggregates are published. Standard library only.

Files, relative to this script's folder:
  config.json   {"worker_url": "...", "export_token": "...", "site_repo": "<gh-pages checkout>"}
  CardFile.txt  copied from the tracker's assets folder, for hero display names
  raw/          one JSON file per uploaded match, by upload date
"""
import csv
import json
import subprocess
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(__file__).resolve().parent
RAW = HOME / "raw"
# Hero skins log under their own name; same mapping as the tracker's asset_utils.skin_mapping
SKINS = {
    "RagnaROCK": "Apocalypse", "SeveredSoul": "FallenAngel", "DragonSculptor": "Geppetto",
    "DragonMotherGwen": "Gwen", "SpectralDragon": "HoardDragon", "MorganOfTheRose": "MorganleFay",
    "SuperPan": "PeterPants", "TrashPanda": "PotionMaster", "CircusPup": "PuptheMagicDragon",
    "Dr.Acula": "SadDracula", "FestiveDracula": "SadDracula", "ThreeLittleWitches": "TheFates",
    "ThreeOldWitches": "TheFates", "FrozenPhoenix": "WonderWaddle",
}


def call(config, path, body=None):
    request = urllib.request.Request(
        config["worker_url"].rstrip("/") + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"authorization": f"Bearer {config['export_token']}", "content-type": "application/json",
                 "user-agent": "sbb-stats-job"},
        method="GET" if body is None else "POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def pull(config):
    """Copy every stored match here, then delete it from the Worker. Returns how many were pulled."""
    pulled = 0
    while page := call(config, "/api/v1/export"):
        for row in page:
            folder = RAW / row["received_at"][:10]
            folder.mkdir(parents=True, exist_ok=True)
            match = row["match"]
            name = f"{match['match-id']}_{match['player-id']}.json".replace("/", "_").replace("\\", "_")
            (folder / name).write_text(json.dumps(match), encoding="utf-8")
        # only delete once the whole page is safely on disk
        call(config, "/api/v1/ack", {"through": page[-1]["id"]})
        pulled += len(page)
    return pulled


def hero_names():
    with open(HOME / "CardFile.txt", encoding="utf-8") as f:
        return {row["Name"].replace(" ", ""): row["Name"] for row in csv.DictReader(f, delimiter="|")
                if row["Type"] == "Hero"}


def starting_hero(match):
    for player in match.get("players", []):
        if player.get("player-id") == match["player-id"] and player.get("heroes"):
            return player["heroes"][0]
    return None


def build_stats():
    names = hero_names()
    placements = defaultdict(list)
    players = set()
    for file in RAW.glob("*/*.json"):
        match = json.loads(file.read_text(encoding="utf-8"))
        hero = starting_hero(match)
        if hero is None:
            continue
        hero = SKINS.get(hero, hero)
        placements[names.get(hero, hero)].append(int(match["placement"]))
        players.add(match["player-id"])

    heroes = []
    for name, places in sorted(placements.items()):
        histogram = [places.count(place) for place in range(1, 9)]
        heroes.append({"name": name, "matches": len(places), "placement": round(sum(places) / len(places), 2),
                       "histogram": histogram, "win-percent": round(histogram[0] / len(places) * 100, 2)})
    return {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "matches": sum(h["matches"] for h in heroes), "players": len(players), "heroes": heroes}


def publish(config, stats):
    site = Path(config["site_repo"])
    git = lambda *args: subprocess.run(["git", "-C", str(site), *args], check=True, capture_output=True, text=True)
    git("pull", "--ff-only")
    (site / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    if git("status", "--porcelain").stdout.strip():
        git("add", "stats.json")
        git("commit", "-m", f"Update stats ({stats['matches']} matches)")
        git("push")


def main():
    config = json.loads((HOME / "config.json").read_text(encoding="utf-8"))
    pulled = pull(config)
    stats = build_stats()
    publish(config, stats)
    print(f"pulled {pulled} new matches; {stats['matches']} matches from {stats['players']} players in total")


if __name__ == "__main__":
    main()
