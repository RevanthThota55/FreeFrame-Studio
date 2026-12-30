---
name: studio
description: "Start the FreeFrame Studio dashboard"
---

Use only when explicitly requested. Treat $ARGUMENTS as the user-provided arguments. Follow current Codex permissions and project instructions.

Start the dashboard in the background with `.\vw.cmd studio` (it serves http://127.0.0.1:7878 and opens the browser).
If port 7878 is busy, use `--port 7879`. Tell me the URL.

If asked which processing is active, verify the running checkout and the job. On `blood`, Director uses OpenCV for aligned picture checks and eligible fresh 4K portrait shots. Existing tracking pictures can be reused. The [GPU and partial rendering experiments](../freeframe-performance/SKILL.md) are separate commands. Starting the dashboard does not run them. Transcript edits already have their own NVIDIA encoding path.
