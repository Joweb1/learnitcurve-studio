# Sound Design & Audio Mixing Guide — Jovibe Video Studio

Sound in Jovibe Video Studio is **motivated, event-locked, and intelligible**—never random sound effects dropped onto a timeline.

---

## 1. The 9 Sound Categories (`assets/sfx/library.json`)

Running `python3 scripts/check_env.py` populates 23 locally synthesized, royalty-free (`CC0-1.0`) WAV assets covering all 9 studio categories:

| Category | Built-In Asset IDs | Purpose |
|---|---|---|
| **1. Ambient** | `ambient_lagos_traffic`, `ambient_room_tone`, `ambient_soft_wind`, `ambient_morning_birds` | Establishes physical place and prevents sterile digital silence |
| **2. Foley** | `foley_footstep_soft`, `foley_footstep_gravel`, `foley_page_turn`, `foley_coins_clink`, `foley_marker_scribble`, `foley_bag_zip` | Grounds character actions in physical reality |
| **3. Whooshes** | `whoosh_whip_pan`, `whoosh_soft_transition` | Gives kinetic weight to fast camera moves, whip pans, and wipes |
| **4. Risers** | `riser_tension_build` | Builds anticipation before key narrative or educational reveals |
| **5. Impacts** | `impact_cinematic_thump` | Punctuates smash cuts, alarms, and major beats |
| **6. UI Sounds** | `ui_clean_click`, `ui_soft_chime` | Confirms steps, highlights, and correct answers cleanly |
| **7. Vehicle** | `vehicle_engine_approach`, `vehicle_brake_screech`, `vehicle_door_open`, `vehicle_horn_short`, `vehicle_engine_depart` | Syncs directly with Danfo bus / car animations |
| **8. Human** | `human_soft_sigh` | Deepens emotional realism during tired or reflective moments |
| **9. Musical** | `musical_warm_stinger` (+ procedural `generate_warm_music_bed()`) | Supports emotional arc and chapter pacing |

---

## 2. Scene-Mode Audio Discipline & Event Synchronization

To preserve learner attention across hybrid educational videos, audio layers follow strict scene-mode rules enforced in `scripts/produce_video.py`:

- **`teacher` scenes (~4 × 10s Google Flow clips):** **Zero background music** and zero ambient beds. Pure, crisp narration keeps learners focused directly on the teacher.
- **`whiteboard` scenes:** **Zero background music** and **zero writing/marker SFX** (`WhiteboardSceneRenderer.extract_audio_events()` returns `[]` by default). Students read and absorb written concepts cleanly without distracting scratching sounds.
- **`cartoon_2d` animated story scenes ONLY:** Background music (ducked `-12 dB` under voice, fading smoothly in/out at story boundaries), environmental ambience, and physical event-locked SFX are active here:
  - `CharacterRig.extract_footstep_events()` locks footsteps to exact walk/run contact frames.
  - `VehicleActor.extract_audio_events()` locks `vehicle_engine_approach`, `vehicle_brake_screech`, `vehicle_door_open`, and `vehicle_engine_depart` to exact animation timestamps.
  - `produce_video.py` pairs `whip_pan` / `wipe` / `smash_cut` entrances into `cartoon_2d` scenes with subtle transition accents.

---

## 3. Mixing Hierarchy, Ducking & Mastering Standards

- **Intelligibility First:** Dialogue (`0 dB` reference) must never be buried beneath music or ambience.
- **Fast `O(N)` Sidechain Ducking (`jovibe/audio.py`):** `fast_rms_envelope()` ducks music by `-12 dB` and ambient beds by `-6 dB` smoothly whenever speech is active, rising naturally during breathing pauses.
- **Frequency Separation:** `generate_warm_music_bed()` low-passes background music at `2000 Hz` so human speech presence (`2.5–5 kHz`) stays crystal clear on both headphones and tiny phone speakers.
- **Broadcast Mastering:** Final stereo mix passes through soft peak limiting + FFmpeg EBU R128 `loudnorm=I=-14:TP=-1.0:LRA=9`.
- **Phone Speaker Check:** `AudioMixer.render_master()` and `qa.py` verify mono-summed peak (`<= -0.1 dBFS`) and RMS so no phase cancellation or distortion occurs on mono mobile speakers.
