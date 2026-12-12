# JARVIS Music Intelligence & Production: the user's full prompt (2026-12-12)

The user re-sent the music request on 2026-12-12 (earlier version: USER_WISHLIST_2026-12-09.md,
"JARVIS MUSIC INTELLIGENCE"). Build it as a module inside JARVIS (src/jarvis/music/), real tools,
in phases:

1. Audit, module structure, tool registration, music project management (JARVIS_MUSIC/Projects/<name>/
   project_info.json, MIDI/, Samples/, Exports/, Analysis/, Notes/, Backups/).
2. Music theory (keys, scales, modes, chords, inversions, progressions), chord/melody/bass/808/drum
   generation with key, scale, BPM, time signature, swing, velocity, humanize; valid MIDI export.
3. Sample library indexing + description search, preview, audio analysis (BPM, key estimate,
   loudness, peak, clipping, dynamic range, stereo width, spectral balance, silence).
4. DAW detection, Ableton connection (AbletonOSC / MIDI / file-based first, UI automation last),
   create tracks, import MIDI, playback, export, save. Never claim success without DAW confirmation.
5. Mixing analysis/assistance, mastering (configurable loudness targets), before/after compare.
   Originals never overwritten; backups.
6. Specialist music agents (Director, Theory, Composer, Beat Producer, Sound Designer, DAW Operator,
   Mixing, Mastering, Researcher, QC), voice commands with active-project context, Music workspace UI.

Suggested tool names: music_create_project, music_get_project_status, music_generate_chords,
music_generate_melody, music_generate_drums, music_generate_bassline, music_generate_midi,
music_search_samples, music_preview_sample, music_analyze_audio, music_connect_daw,
music_open_daw_project, music_create_daw_track, music_import_midi, music_play_project,
music_mix_analyze, music_master_audio, music_export_project, music_save_project.

Rules: no fake demo, no mocked "complete", no copyrighted downloads, never delete/move/overwrite
samples or DAW projects without confirmation, distinguish researched info vs suggestion vs analysis.
Tests listed in the prompt section 20 (chords, melody, drums, MIDI valid + reopened, sample search,
preview, WAV analysis, DAW detection, saving, file protection, errors, tool registration, voice routing).
