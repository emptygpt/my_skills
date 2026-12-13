# Astra video review: reel-v2-captions.mp4

Verdict: SHIP

## Checklist
| Check | Result | Evidence | Fix |
|---|---|---|---|
| hook | PASS | 00:00.500-00:03.000: "Done ✅" badge, oversized "done." and caption "Your AI agent just said: done." set up a relatable agent-trust premise; 00:00.000 is a bare green loader bar. | Optional: trim the 0.5s loader so the premise lands on frame one. |
| pacing | PASS | New beat at every ~5.24s sample (08.242 folder, 13.483/18.725 0→1 of 8, 23.967 agent→check→done, 29.208 git diff, 34.450 stop hook, 39.692 retry loop, 44.933 promise vs proof, 50.175 diff line, 55.417 end card); audio metrics show a single 0.79s silence only at the tail (54.136-54.928). | None. |
| subtitles | PASS | Bottom captions are large white bold on near-black, max two lines (e.g., 18.725: "In our test, just one of / eight runs wrote a file."), no overlap with central graphics in any sample; top badge is legible. Caption text judged from frames because the supplied ASR transcript is noisy ("down" for "done"). | See 00:13.483 counter note. |
| leakage | PASS | Only generic content in samples: `~/project $ git diff` (29.208), `def run(): load(data) return data` (08.242), `+ fix parser` (50.175); no secrets, tokens, emails, or private paths. | None. |
| promise | PASS | Opening "done." claim (00:00.500) is answered beat by beat: empty folder (08.242), 1/8 wrote a file (18.725), check the diff (29.208), stop hook (34.450), retry loop (39.692), proof not promise (44.933), closing "CHECK THE DIFF." (55.417). | None. |

## Timestamped issues
| Timecode | Severity | Check | Evidence | Fix |
|---|---|---|---|---|
| 00:00.000-00:00.500 | low | hook | The first half-second is only a green loading bar on black, with no text. | Start on the "Done ✅" badge; optional given the short duration. |
| 00:13.483 | low | subtitles | Beat opens at "0/8" while the caption already says "just one of eight runs wrote a file"; 18.725 shows "1/8". Duration of the 0 state between samples is unknown. | If the count-up runs longer than ~0.5s, start at 1/8 or delay the caption until it lands. |
| 00:01.000-00:03.000 | low | pacing | The "done." card is identical at 01.000, 01.500, 02.000, 02.500 and 03.000 (only the check circle color pulses); next sampled beat is 08.242, so the hold is roughly 7s. | If the narration runs long there, add one small visual change mid-hold. |
