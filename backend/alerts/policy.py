"""Layer 5A - rule-based intervention engine. Thresholds are configurable prototype
demonstration values, NOT medically validated boundaries."""
from backend.config import Thresholds

RELAXED, MODERATE, STRESS = "relaxed", "moderate", "stress"

LABELS = {
    RELAXED: "Relaxed",
    MODERATE: "Moderate concern",
    STRESS: "Stress mitigation required",
}


def classify(epi, th: Thresholds):
    if epi is None:
        return None
    if epi > th.relaxed:
        return RELAXED
    if epi >= th.moderate:
        return MODERATE
    return STRESS


def recommendations_for(state, emotion=None, stress=None, hr=None):
    """Return list of (category, text) suggestions for the recommendation feed."""
    recs = []
    if state == RELAXED:
        recs.append(("Maintenance", "Indicators look calm. Keep your routine - hydration, exercise and a regular sleep cycle."))
        recs.append(("Motivation", "Good steadiness. Consider logging a short note about what is working today."))
    elif state == MODERATE:
        recs.append(("Stress reduction", "Try 4-4-6 paced breathing for two minutes (inhale 4s, hold 4s, exhale 6s)."))
        recs.append(("Recovery", "Take a short break from the current task and look at a distant point or Earth view for a minute."))
    elif state == STRESS:
        recs.append(("Stress reduction", "Pause the task. Start the guided breathing exercise and slow your exhale."))
        recs.append(("Grounding", "Use 5-4-3-2-1 grounding: name 5 things you see, 4 you feel, 3 you hear, 2 you smell, 1 you taste."))
        recs.append(("Support", "Consider a scheduled call with a crewmate or ground support when ready."))
    if emotion in ("Sad", "Fear") and state != RELAXED:
        recs.append(("Recovery", "Connecting with family or crew, or listening to familiar music, can help lift mood."))
    if emotion == "Angry" and state != RELAXED:
        recs.append(("Stress reduction", "Step away briefly and do slow shoulder rolls before returning to the task."))
    if hr is not None and hr > 100:
        recs.append(("Physical", "Heart-rate estimate is elevated. Rest and breathe slowly; this is an estimate, not a medical reading."))
    return recs
