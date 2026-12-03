# Community stats service

Replaces the old sbbtracker.com upload API and stats page.

- `worker/`: a Cloudflare Worker with a D1 database. The tracker POSTs each finished match to
  `/api/v1/game` (only if the player opted in). Matches only stay there until the stats job collects them.
- `stats/`: an hourly job on a private machine. It downloads new matches with the `EXPORT_TOKEN`
  secret, keeps them locally, deletes them from the Worker, and publishes per-hero totals
  (no names or ids) as `stats.json` on the `gh-pages` branch.
- `site/`: the GitHub Pages stats page that reads `stats.json`. The overlay's data button links here.

## Setup

Worker (needs a Cloudflare API token with Workers and D1 edit rights):

    cd server/worker
    wrangler d1 create sbb-stats            # put the id in wrangler.jsonc
    wrangler d1 execute sbb-stats --remote --file schema.sql
    wrangler secret put EXPORT_TOKEN        # any long random string
    wrangler deploy

Stats job (Linux, Python 3, git with push access to the repo's gh-pages branch):

    ~/sbb-stats/sbb_stats.py, CardFile.txt (from assets/), config.json:
      {"worker_url": "https://...workers.dev", "export_token": "...", "site_repo": "/home/<user>/sbb-stats/site"}
    ~/sbb-stats/site                        # a clone of the gh-pages branch
    cp stats/sbb-stats.service stats/sbb-stats.timer ~/.config/systemd/user/
    systemctl --user enable --now sbb-stats.timer
