# stretch-type-portrait (人像前的伸缩大字)

In-app Agent skill: full-bleed 9:16 vertical portrait video with rapid kinetic stretched editorial typography (`720×1280`, 24 fps, default `10.0s` / configurable up to `28.625s` MP4), mixing tall condensed sans, expressive serif, and cursive script accents across top/mid/bottom bands with alternating-frame strobe blinks, auto high-contrast ink adaptation, and right-to-left wipe cuts on exit.

- **Effect ID**: `b5-f057`
- **Output**: MP4 `720×1280` · 24 fps · default `10.0s` (`240` frames, configurable `3.0–28.625s`) · H.264 `yuv420p` `+faststart`
- **Input**: Single video clip (`.mp4/.mov/.mkv/.webm`) or still photo (`.jpg/.png/.webp` with smooth Ken Burns motion)
- **In-App Compliant**: 100% offline deterministic rendering (Python stdlib + Pillow + NumPy + ffmpeg), bundled OFL fonts, zero external APIs or runtime downloads, validated with `creation-skill-creator` 7-gate strict preflight (`0 errors, 0 warnings`).

## Quick Usage

See [SKILL.md](SKILL.md) for the full in-app execution contract and [references/params.md](references/params.md) for all JSON parameters.

```bash
python3 scripts/render.py --out outputs --config-json '{"source": "input.mp4", "duration": 10.0, "words": ["QUIET", "CLOSER", "SHADOW", "STILL", "AGAIN", "PULSE", "midnight", "soft", "gaze", "STAYHERE", "TRUE"]}'
```

## License

MIT (see [LICENSE](LICENSE); bundled fonts licensed under SIL OFL 1.1 in `assets/fonts/OFL.txt`).
