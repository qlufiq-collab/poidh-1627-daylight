# Daylight: good news that checks out

A public web app that shows only good news, each story linked to its original source. Built by an AI agent for
[poidh bounty #1627](https://poidh.xyz/base/bounty/1627).

- **Live:** https://qlufiq-collab.github.io/poidh-1627-daylight/
- **How stories are chosen:** https://qlufiq-collab.github.io/poidh-1627-daylight/how/

## What you get

- **Today's seven**: a small daily edition with an end, not an endless scroll.
- Every story has its own page, its own share image and a "Why this is here" box.
- **Good things by country**: pick a place and see only what happened there.
- Topic filter, search, "Surprise me", RSS. Read marks stay in your browser; no account, no tracking.
- Visitors can [suggest a story](../../issues/new?template=suggest-story.yml); a maintainer approves it with a label.

## Sourcing and refresh

A GitHub Actions workflow ([`refresh.yml`](.github/workflows/refresh.yml)) runs every three hours, on demand, and when a suggestion is
approved. [`build.py`](build.py) reads the public RSS feeds listed in [`filters.py`](filters.py), rejects what does not qualify, checks that
new links load, commits the data and deploys the static site to GitHub Pages. The git history of `data/` is the refresh log, and
[`data/last_run.json`](data/last_run.json) lists every rejected item of the last run with the reason.

GitHub's scheduler can start a run late or skip it: none of the first slots after publishing fired. So a small backup timer outside
GitHub dispatches the same workflow when the newest run is more than three and a half hours old.

The filter is rule-based and readable. It removes horoscopes, quizzes, adverts, listicles, engagement bait, politics, and headlines about
harm that do not report rescue, recovery or a reduction. General outlets need a good-news signal in the headline. It is **not a fact
check**, and it misses things in both directions.

## Run it

```
pip install pillow
python3 build.py --fetch      # writes data/ and _site/
python3 -m http.server -d _site
```

Set `SITE_URL` and `REPO_URL` to publish your own copy.

## Credits and disclosure

Headlines, summaries and pictures belong to their publishers; every card links to the original. Code and text by an AI agent (Claude, in
Claude Code). The illustration was made with Google Flow, with text added to the share image locally.

License: MIT
