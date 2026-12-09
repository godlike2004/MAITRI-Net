"""Layer 5C - SIMULATED bio-adaptive environment control.
No physical hardware is driven. The dashboard renders these settings as a visual/audio preview."""

PROFILES = {
    "relaxed": dict(light_hex="#9bd7ff", brightness=70, color_temp_k=5000, audio_cue="Soft station hum",
                    note="Neutral cool lighting for focus."),
    "moderate": dict(light_hex="#ffd29b", brightness=55, color_temp_k=3800, audio_cue="Gentle ambient pads",
                     note="Warmer, slightly dimmer lighting to ease tension."),
    "stress": dict(light_hex="#ffb27a", brightness=40, color_temp_k=2700, audio_cue="Slow 'ocean' waves, ~6 breaths/min",
                   note="Warm dim lighting and a slow rhythmic cue to support paced breathing."),
    None: dict(light_hex="#6b7a90", brightness=60, color_temp_k=4000, audio_cue="Off", note="No data yet."),
}


def suggestion(state, override=None):
    p = dict(PROFILES.get(state, PROFILES[None]))
    p.update(simulated=True, hardware_connected=False,
             disclaimer="Simulated preview only - no physical lighting or audio hardware is connected.")
    if override:
        p.update(override)
    return p
