# Third-party notices

JARVIS includes code and files from these projects. Each keeps its own licence.

## Roamies (AGPL-3.0)
- Source: https://github.com/KenKaiii/Roamies (Ken Kai), commit 0762671 ("Update Roamies to 0.1.61").
- Licence: GNU Affero General Public License v3.0, full text in `LICENSES/Roamies-AGPL-3.0.txt`.
- Used in: `src/jarvis/visuals/` (`draw.py` from `showcase/tauri/sidecar/draw.mjs`; `ink.py` from
  `showcase/roamies/glass.js` and `ink.js`; `tool.py`, the draw tool). Rewritten in Python; see each
  file's header for what changed.
- Also (from commit 8b90a2c, Roamies 0.1.63): `src/jarvis/screen/pointing.py` (find/snap/follow
  ideas from `showcase/tauri/sidecar/pointing.mjs`) and `src/jarvis/core/when.py` (due times and
  repeat rules from `showcase/tauri/sidecar/store.mjs`) and `src/jarvis/core/skills.py` (SKILL.md
  format from `showcase/tauri/sidecar/skills.mjs`) and `src/jarvis/core/focus.py` (focus blocks
  from `showcase/tauri/sidecar/focus.mjs`). Rewritten in Python.
- What this means: the files above are AGPL-3.0, and so is any program built with them. A JARVIS
  build given to anyone else (the public exe included) must come with an offer of its complete
  source code under the AGPL-3.0.

## Martian Mono (SIL Open Font License 1.1)
- Source: Evil Martians, bundled with Roamies (`showcase/onboarding/fonts`).
- Licence: `src/jarvis/visuals/fonts/OFL-MartianMono.txt`.
- Used in: the drawn cards (`src/jarvis/visuals/fonts/martian-mono.woff2`).

## Programs JARVIS runs (not bundled; downloaded into D:\JARVIS Files\Tools on the user's OK)
- **PrusaSlicer 2.9.8** (Prusa Research, AGPL-3.0, https://github.com/prusa3d/PrusaSlicer):
  JARVIS runs its command-line slicer as a separate program and reads its AnkerMake vendor
  profile (resources/profiles/Anker.ini) to build the M5 settings.
- **ankerctl 1.0.1** (Ankermgmt/ankermake-m5-protocol, GPL-3.0, commit 0007f4a): run as a
  separate program in its own Python environment to send G-code to the AnkerMake M5. Not
  affiliated with Anker.
- **Blender** (GPL-2.0-or-later, installed by the user): run in the background to build models.
