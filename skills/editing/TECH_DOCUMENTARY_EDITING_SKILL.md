# Tech Documentary Editing Skill

Version: 1.0 — original local editorial specification for YouTube AI Studio v0.8.

## Editorial goal
Build a factual, visually varied, English technology documentary. Footage must illustrate the spoken idea, not merely match a broad keyword. Prefer moving video over still-image slideshows.

## Shot selection
1. Use an establishing shot when a new place, company, lab or event is introduced.
2. Use detail shots for hardware, chips, circuit boards, robots, manufacturing and interfaces.
3. Use people only when they are relevant to the story; do not imply a person is connected to an event without evidence.
4. Do not repeat the same clip/source back-to-back unless the narration deliberately returns to it.
5. Avoid stretching short clips into long static holds. Reuse only when there is no better approved footage and mark reuse in the timeline.
6. Reject visually unrelated footage even if the source license is acceptable.

## Timeline and pacing
- Cut on a sentence, beat or meaningful change of idea; do not use arbitrary fixed-duration cuts as the only editing rule.
- Use clean cuts as the default. Avoid decorative transitions that slow the story or expose encoding problems.
- Change shot scale and visual subject to maintain visual variety.
- Keep the main subject readable on a 16:9 frame and avoid accidental cropping of important details.
- Use restrained, consistent color normalization; do not apply a heavy cinematic LUT that changes the factual appearance of products or scenes.
- Add maps, diagrams or text overlays only when they explain a concept that footage alone cannot communicate.

## Audio
- Narration is the primary audio layer and must remain intelligible.
- Background music should support the emotional arc without competing with speech.
- Use sidechain compression or equivalent ducking while narration is active; normalize final loudness conservatively and prevent clipping.
- Fade music at the beginning/end and inspect every edit for clicks, abrupt cutoffs or unnatural pauses.

## Subtitles
- Burn subtitles into the MP4 when the selected FFmpeg build supports libass, and always keep a separate SRT.
- Keep lines short, high contrast and away from the bottom edge / YouTube UI areas.
- Preserve canonical spelling of technical terms even when TTS uses phonetic pronunciation.
- Estimated timestamps must be reviewed; scene-duration estimates are not word-level forced alignment.

## Final review gates
- Review the English script and claim list before footage search.
- Review each downloaded clip and reject mismatches before rendering.
- Watch the final MP4 end-to-end and verify factual accuracy, rights, credits, audio, subtitle spelling/timing and title-thumbnail honesty.

## Current implementation boundary
v0.8 implements clean cuts, consistent 16:9 framing, mild color normalization, overall fade-in/out, narration-driven music ducking when supported, and subtitle burn-in when libass is available. Advanced motion graphics, animated maps, per-word subtitle alignment, multi-track sound design and fully automatic vertical Shorts exports remain future work.
