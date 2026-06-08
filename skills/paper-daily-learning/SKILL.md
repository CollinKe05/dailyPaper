---
name: paper-daily-learning
description: Generate a daily beginner-friendly Chinese paper digest from Hugging Face Papers, classify relevant papers by LLM, agents, embodied AI, vision, efficiency, and hardware themes, and save the report as Markdown. Use when Codex needs to fetch recent papers, refresh the daily report, adjust interest keywords, or maintain the local automation for paper recommendation workflows.
---

# Paper Daily Learning

Use [`generator.py`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\generator.py) to fetch the latest Hugging Face Papers entries, score them against the configured interests, and write a Chinese Markdown report into [`recommendations/`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\recommendations).

## Workflow

1. Edit [`config.example.json`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\config.example.json) or copy it to a private `config.json` if custom interests are needed.
2. Run [`script.sh`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\script.sh) for a manual refresh or call it from `launchd`.
3. Read the generated daily note under [`recommendations/`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\recommendations).
4. Inspect [`logs/`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\logs) if the task fails.

## Files

- [`generator.py`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\generator.py): main fetch, classification, and Markdown generation script.
- [`script.sh`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\script.sh): thin shell wrapper for local or scheduled runs.
- [`launchd/com.openclaw.paper-daily-learning.plist.template`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\launchd\com.openclaw.paper-daily-learning.plist.template): macOS LaunchAgent template for the 2:00 AM run.
- [`README.md`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\README.md): user-facing setup and troubleshooting guide.

## Maintenance Notes

- Prefer Python standard library changes unless a dependency clearly improves reliability.
- Keep network handling tolerant: one paper failure must not abort the whole run.
- Preserve beginner-friendly Chinese phrasing in the generated report, while leaving key technical terms in English where useful.
