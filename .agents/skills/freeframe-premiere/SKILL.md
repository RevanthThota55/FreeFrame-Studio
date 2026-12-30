---
name: freeframe-premiere
description: Research, plan, apply and verify Adobe Premiere Pro edits through the local Premiere MCP bridge in FreeFrame Studio. Use for Premiere tool discovery, shot selection and timing, cuts, VFX, masks, motion, transitions, color grading, sound design, captions, templates, timeline inspection, export checks and bridge limitations. Pair with freeframe-director for personal films.
---

# Direct and verify Premiere edits

Run examples from the project root. If available, read the matching private notes in `work/local-guides/.agents/skills/freeframe-premiere/SKILL.md` for local examples and constraints.

Start with `.\AGENTS.md`. Keep private footage local. Distinguish a request for advice or research from authorization to change a film. Before a large new build follow the user's planning and approval preference. Compare current first-party tools and maintained alternatives before implementing a new phase. Preserve existing work and use a fresh project, bin, sequence and destination for a new cut.

## Decide what will improve the picture

1. Establish the subject, action, emotional change, aspect, duration, soundtrack, locked moments and delivery. Identify the weakest specific cut before choosing an effect. Check the current edit and the source in motion. Use `$freeframe-director` and the private library for personal footage, identity exclusions and timing decisions.
2. Read [direction and editing choices](references/direction.md) for shot selection, cut type, pacing, compositing, sound, or a worked travel example. Plan exact frames, available handles, intended image or sound change, proof and simpler fallback. Preserve requested every-beat changes. A phrase-based alternative needs its own approval.
3. Read [bridge evidence and recipes](references/bridge.md) before native editing, an automation claim or an unfamiliar effect. Confirm which steps the bridge can do, what needs a rendered asset and what remains manual. Prefer editable native controls after a verified test.
4. Use only authorized media and music. Keep recognizable people in their real footage. Never synthesize the owner or partner. Compare a short before/after at viewing speed, then inspect the critical frames and audio. Leave out an effect that distracts or breaks continuity.

## Search locally before calling Premiere

Use project Python in PowerShell. The saved inventory works offline. Query narrowly to avoid loading several thousand lines into context.

```powershell
$root = (Get-Location).Path
$py = "$root\envs\main\Scripts\python.exe"
$skill = "$root\.agents\skills\freeframe-premiere"
$catalog = "$skill\scripts\catalog.py"
& $py $catalog
& $py $catalog --guide 'foreground'
& $py $catalog --guide --exact 'J-cut'
& $py $catalog --guide 'speed ramp'
& $py $catalog --guide --exact 'slip_edit'
& $py $catalog --group video_fx 'blur'
& $py $catalog --group audio_cut
& $py $catalog --exact 'Transform'
& $py $catalog --hints --exact 'set_effect_property'
```

- `references/catalog.json` preserves all reported names, duplicates, category, argument names and required fields. A trailing `?` in search results means optional in the schema. Empty parentheses can mean a generic schema. Always request the full live schema before a call.
- `references/workflows.json` maps each tool to an editing task and checks. `references/families.json` maps each distinct effect or transition within its medium to a purpose and an inspection step. `--guide` searches both. Names, grouping and suitability can change by build.
- `--hints` points into the locally installed expanded handler when the package version matches. Shared branches can list unrelated keys. Read that branch before relying on a clue. Never send all hints as arguments.

## Work safely through MCP

1. Call `verify_premiere_connection` before editing. For inspection use `launchIfNeeded:false`. If readiness fails, relay the returned next step and stop. If any call returns `retry:false` with `userActionRequired:true` give the user `nextStep` verbatim and stop editing calls. No retries or alternate editing channels.
2. Use `list_sequences`, then `search_tools`, `get_tool_schema` and `invoke_tool` by exact name. Confirm full project path, writable state for changes, intended sequence ID, affected tracks, source item IDs, timeline instance IDs, in/out, selection, locks, targeting and existing effect stack. Read the current build's effect or transition list for the correct medium.
3. Compare against an approved plan. Use integer frames with exclusive ends for FreeFrame. Convert at the boundary to the requested time domain and units. Verify actual frame rate. Do not guess a property, preset, template, menu ID or path. A Studio worker and the connected MCP expose different sets of operations.
4. Isolate one reversible test. Capture before state, change one thing, read it back and inspect a rendered sample. Re-resolve IDs after structural changes. Stop writes on a path or sequence mismatch, unexpected partial result, unsupported action, unverified change or missing field. Inspect before retrying. Never run destructive cleanup, global undo, untrusted code, or start unrelated queue jobs as a convenience.
5. Use the proven FreeFrame assembly and grading paths for Director deliveries. Save a new checkpoint. Compare track timings, markers and grade values. Independently check the exported file for timing, audible mix, waveform drift, crop, transitions, missing layers and last frame. Distinguish native edits, prepared layers, manual steps and unverified work in the handoff.

## Check a revised delivery

On `blood` follow [the revision checks](../freeframe-performance/SKILL.md) for aligned before/after movies. Keep the original allowed frame range and inspect neighbouring pictures, overlays and audio. Premiere can recompress unchanged material. Check the decoded picture, waveform offset and drift as well as any packet differences. Time Adobe exports separately from Studio preparation. Verify the saved sequence, media links, editable controls and its own export.

## Recheck the workstation and preserve new findings

With Premiere already open, use `& $py $catalog --audit` for a read-only comparison. Exit 2 on a completed audit indicates drift. Reconcile version, schema, removed tools, new items and duplicate labels before relying on old recipes. `--snapshot` takes a **new** absolute JSON path inside this project and refuses to replace existing files. Review changes, update all three reference files together, retest and date the evidence. Never include real project IDs, paths to private camera files or personal metadata in catalog snapshots.

For an existing Director delivery only, set `$receipt` to its actual absolute `premiere.json` receipt under `.\work\director\studio`. Run `& $py "$skill\scripts\check_director.py" $receipt` while that exact project is open. It compares the saved 30 fps portrait plan, track contents, marker labels and times and expected Basic Correction values. It does not render or save. For a different format or intentional new changes use an updated plan and appropriate checker.

Run `& $py -m unittest discover -s "$root\pipeline" -p "test_premiere_skill.py"` after changes. Record material findings with the host build, operation, preconditions, real evidence, failure mode and fallback in the relevant reference. Preserve durable project decisions using the project's memory instructions. Keep proposed edits separate from approved preferences.

## Automated Studio handoff | Phases 14–16

Use the Director skill to plan first. For an executed film locate production.json under .\work\director\studio\<project>. Match its export key to the frozen request and verification. Stop on failed or incomplete evidence. Inspect review notes, guide timing discrepancies and native colour targets before delivery. Keep scoped vote evidence separate from edit decisions. The Studio master carries the base image. Apply and read back the native Lumetri values through the existing authorized Send workflow, check overlays and markers, then verify the native export separately. The film command never opens Adobe or creates a native project. No new host capability was tested in these phases.
