---
description: Open the local application tracker page
---

Start the tracker in the background: `.venv\Scripts\python tools/tracker.py` (or `.venv/bin/python`). Tell the
user the URL it prints (port from `config.yaml → tracker.port`, default 8765), then summarize `jobs/applications.csv` in two lines: totals by status and
anything Ready but not yet applied.
