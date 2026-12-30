# AI-Video-Workflow

Paths below are relative to the project root. Use full absolute paths in user-facing instructions.
If `work/local-guides/AGENTS.md` exists, read it for this workstation’s private preferences and examples.
Keep personal media, credentials, local research and workstation details out of version control.

Use Claude-Mem for project continuity when available. Set the project explicitly to
`AI-Video-Workflow` for searches and saves.

- When resuming earlier work, check relevant memories and verify them against the current workspace.
- After meaningful changes or decisions, save a concise update with the result, relevant files, checks performed, and any remaining work. Identify Codex as the source. Verify the saved entry by reading it back.
- If a previous decision changes, reference the earlier entry and state what supersedes it.
- Keep secrets, private conversation transcripts, and unrelated personal information out of updates. Respect requests to skip saving.
- If a save fails or cannot be verified, tell the user what remains unrecorded.

## How to explain FreeFrame

- Lead with the honest answer in simple, everyday English. Explain new ideas as if teaching a child, while respecting the reader. Use short sentences, small paragraphs and concrete examples from the user’s footage.
- Keep the technical meaning intact. Explain each necessary technical term when it first appears. Preserve important numbers, units, trade-offs, failures, assumptions, risks and what still needs testing. Use short sections or tables for detail.
- Separate what we tested, what code or other people claim, what we propose and what remains unknown. Say what a test proves and where its evidence ends.

## Master research for FreeFrame Studio

For product strategy, architecture, priorities and competitive comparisons, use the local master when available at
`.\docs\FREEFRAME-COMPETITIVE-RESEARCH-2026-12-30.md`.
Use its feature numbers and benchmark briefs for continuity. Check current code and primary sources before treating a capability as proven. Keep later evidence dated and distinguish proposals from approved work.
The plain-English companion at `.\docs\FREEFRAME-RESEARCH-EXPLAINED-2026-12-30.html` covers each numbered idea and the 30 December checks.

## FreeFrame performance and revisions

For engine choices, locked revisions or benchmark planning, read [FreeFrame performance](.agents/skills/freeframe-performance/SKILL.md) and check the current branch. Use the measured winner for each job. Separate Studio defaults, optional commands and proposed tests. Keep the original allowed edit range and report any extra changes.

## Release-ready reels

Use editor MCP tools, official APIs and local file operations first. Keep computer
use as the last resort. When a desktop step is needed, give the user short numbered
instructions and let him do it. Leave the mouse and keyboard alone unless requested.

For every reel the user designates for release, keep a separate versioned folder under
.\relase-ready-reels (use this exact spelling).
Put the final video, a native Premiere Pro project (.prproj), a DaVinci Resolve project
export (.drp), and all media those projects need together in that folder. Point both
projects at the packaged media so editing can resume immediately. Verify the master
against the approved export and check the timeline, media links and audio in both
editors. Preserve earlier versions and working files. An interchange XML is a useful
backup. If a native project is missing, say which one and what remains to be done.

## Premiere editing and research

Use the project skill at .\.agents\skills\freeframe-premiere\SKILL.md
for Premiere Pro work, including creative direction, VFX, sound, MCP discovery and delivery checks.
Use its local catalog to choose a technique, verify live support before edits and save tested findings
in its references. Pair it with freeframe-director for personal travel films.

## Personal footage edits

For edits using a local archive, first consult the private FreeFrame Visual Library.
The offline guide is at .\work\visual-library\README.md.
Use .\vw.cmd library search "visual description" --json
to retrieve original paths, notes, timestamps, prior edits and rotation hints.
Suggested ranges come from sampled frames. Verify the action in motion, orientation, audio and
crop before cutting. Preserve the private library, annotations, source files and stable IDs.

## Cinematic reel workflow

Preserve the surroundings when a tight portrait crop loses the action. Review alternate framing.
Prefer real frames for petals, hair and flames. For a 30 fps source at half speed,
the opt-in half_step mode interpolates intermediate frames. Review motion before delivery.

Use independent output folders, bins
and sequences for future cuts. Do not re-run a previous cut's placement or replace its media.

- Run `.\vw.cmd cinema cues <local-audio> --out <new-map.json>` on the supplied audio. Treat beats and phrases as estimates. Review the movement at each intended accent.
- Use the modules under .\pipeline with the project Python. The cinema module schedules a speed curve around an action. The cinema_video module tracks and crops the shot using real camera timestamps. The cinema_mix module creates separate stems. The cinema_timeline module checks a portrait plan and assembles it through the connected Premiere tool interface. Use frame numbers at 30 fps with inclusive starts and exclusive ends.
- Run `.\vw.cmd cinema render <timeline.json> --out <new-master.mp4>` on prepared portrait media. It renders the saved plan independently of later Premiere changes. Use the normal QA command plus whole-file frame and waveform checks. One Adobe test export had a constant 21.33 ms delay. Measure each new export separately.
