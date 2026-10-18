# Sound and voice standards

Sound is half the motion. A premium-looking video with flat audio reads as cheap.

## Voice (VO)
1. **Script for the ear**: short sentences, one idea each, ≤ 12 words; brand names spelled phonetically for
   TTS only (Rydon → "Ride-on", FiveM → "Five Em"), real spelling on screen and in subtitles.
2. **Takes**: generate 4–6 takes per line (Chatterbox `exaggeration` 0.55–0.7 for ads, 0.4–0.5 for narration;
   `cfg_weight` 0.35–0.45 slows and steadies delivery). Pick by ASR match against the script, then listen to
   the top 2 for stress on the key word.
3. **Edit**: resample with soxr (`voice_polish.resample_48k`), trim to 50 ms before / 160 ms after speech,
   6 ms fade-in, 25 ms squared fade-out (no clicks), place lines on the beat map with 0.35–0.6 s gaps.
4. **Polish**: `pipeline/voice_polish.py raw.wav vo.wav --preset ad|narration|podcast`
   (EQ mud cut / presence / air, de-ess, two-stage compression, small-room IR, −16 LUFS stem).
   `vw voice say` applies the `ad` preset by default (`--polish none` for raw).
5. **Subtitles** use the display script aligned to per-line ASR word timings, never raw ASR text.

## Music
- `pipeline/synth_music.py modern --bpm B --dur D --drops ... --breaks a b --end-hit t` (original, royalty-free).
- BPM per style card. Drops on the biggest reveals; a 1–1.5 s break before the logo; end hit on the end card.
- Music sits ~8–10 dB under the VO, sidechain-ducked (mix.py does this).

## SFX
- One soft sound per visual contact: whoosh on fast moves (start 0.1 s early), pop/click on UI arrivals,
  impact on slams, chime on success states, riser into drops. Volumes 0.2–0.5; never louder than the VO.
- Typing: clicks every 0.12–0.14 s at volume ~0.18, irregular.

## Master
- `motion/mix.py` → −14 LUFS integrated, −1.5 dBTP, measured after AAC (`ffmpeg -af ebur128=peak=true`).
- Check: no clipping, VO intelligible on phone speakers, music not masking consonants.
