<div align="center">

**English** · [Русский](README.ru.md)

# STORY NEXUS · RENDER ENGINE
#
</div>

---

## V8.1 · Cloud Rendering Engine

**FFmpeg production backend for Story Nexus Studio.**

[![Renderer](https://img.shields.io/badge/Renderer-V8.1-D4A64E?style=for-the-badge)](#)
[![Studio](https://img.shields.io/badge/Studio-V9.0-9747FF?style=for-the-badge)](https://github.com/ZermeXX/aethercombine-studio)
[![Regression](https://github.com/ZermeXX/aetherflow-render/actions/workflows/renderer-regression.yml/badge.svg)](https://github.com/ZermeXX/aetherflow-render/actions/workflows/renderer-regression.yml)

## Rendering contract

Renderer V8.1 remains independent of Studio V9 development. It supports narrative 4K rendering, multi-hour ambient loops, vertical teasers and release metadata. CI is not a substitute for production or editorial acceptance.

## Architecture

```mermaid
flowchart LR
 S[Studio manifest] --> W[GitHub Actions]
 W --> L[Loop engine]
 W --> N[Narrative engine]
 D[(Google Drive)] --> L
 D --> N
 L --> Q[FFmpeg QC]
 N --> Q
 Q --> D
 Q --> T[Telegram]
```

## Components

| File | Role |
|---|---|
| build_timeline.py | Loop baking, act bridges, inserts, chapters and stream upload |
| assemble_scenes.py | Narrative scenes, hybrid sync, audio and CTA |
| lower_third_overlay.py | Animated lower thirds |
| shorts_factory.py | 1080×1920 teasers |
| assemble_pipeline.py | Single-pass loop alternative |
| tests/ | Timing and FFmpeg regression |

## Workflows

- render_scenes.yml: schema and asset preflight, preview or master, QC and Drive.
- render_loop.yml: loop rendering, Shorts, metadata and upload.
- renderer-regression.yml and ci.yml: automated regression.
- ai-fix.yml: optional Gemini agent.

Narrative modes: preflight_only, preview (720p), master. Preview is separate from master. Use manifest_gdrive_file or manifest_payload as appropriate.

## Technical contract

[Schema V8.0](schemas/histoviva-manifest-v8.schema.json) · [Schema V8.1](schemas/histoviva-manifest-v81.schema.json) · [Presets](presets/).

Loop duration uses slot_duration_sec. Missing file_name blocks preflight. Loop baking uses source duration minus seam duration; act bridges are counted once. Narrative loudness target: −14 LUFS, −1.5 dBTP, LRA 11. Ambient default: −16 LUFS, −3 dBTP, LRA 11. Hybrid Hold is not frame interpolation.

## Local validation

```bash
python -m compileall -q .
python -m unittest discover -s tests -p "test_*.py" -v
```

Requires Python, FFmpeg, Pillow and rclone for relevant production operations. See the Russian reference for installation commands, manifest example, loop calculations and output artifacts.

## Security

Configure RCLONE_CONFIG or RCLONE_CONFIG_BASE64 and GDRIVE_FOLDER_ID in runner secrets. Optional credentials include Google OAuth, Telegram and GEMINI_API_KEY for the agent. Never store private keys in manifests, browser storage or Git.

## Compatibility

HISTOVIVA: narrative 4K24. The Whisker Trio: ambient 4K24. Preserve V8.0/V8.1 manifest contracts and test both repositories when changing them. Historical reference Run #41 is documented in the Russian reference; its deleted media has not been reverified.

## License

Apache 2.0.

[Full Russian technical reference](README.ru.md)
