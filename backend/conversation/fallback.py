"""Local rule-based conversational engine (works with no internet and no LLM)."""
import random
import re

from backend.conversation import scripts_library as S

CRISIS = re.compile(r"\b(kill myself|suicide|end my life|hurt myself|self[- ]harm|want to die)\b", re.I)

INTENTS = [
    ("breathing", re.compile(r"\b(breath\w*|calm(ing)? down|panic\w*|anxi\w*)\b", re.I)),
    ("grounding", re.compile(r"\b(ground\w*|overwhelm\w*|dizz\w*|racing thoughts)\b", re.I)),
    ("motivation", re.compile(r"\b(motivat\w*|encourag\w*|inspir\w*|cheer\w*)\b", re.I)),
    ("status", re.compile(r"\b(how am i|how (do|am) i (look|doing)|my status|my epi|my score)\b", re.I)),
    ("lonely", re.compile(r"\b(lonel\w*|alone|miss(ing)? (home|family|my)|homesick\w*|isolat\w*)\b", re.I)),
    ("tired", re.compile(r"\b(tired|exhaust\w*|sleep\w*|fatigue\w*|insomnia)\b", re.I)),
    ("stress", re.compile(r"\b(stress\w*|pressur\w*|worr\w*|nervous\w*|tense)\b", re.I)),
    ("thanks", re.compile(r"\b(thanks|thank you|helped|feel better)\b", re.I)),
    ("greet", re.compile(r"^\s*(hi|hello|hey|good (morning|evening|afternoon))\b", re.I)),
]


def status_text(ctx):
    epi = ctx.get("epi")
    if epi is None:
        return "I don't have enough sensor data yet to estimate how you're doing. Turn on the camera or microphone, or start demo mode."
    state = {"relaxed": "relaxed", "moderate": "under moderate strain", "stress": "showing elevated stress"}.get(ctx.get("state"), "mixed")
    bits = [f"Your Emotional-Physiological Index is {epi:.2f} (0-1), which suggests you're {state}."]
    if ctx.get("emotion"):
        bits.append(f"Dominant facial emotion: {ctx['emotion']}.")
    if ctx.get("stress") is not None:
        bits.append(f"Vocal stress estimate: {ctx['stress']:.2f}.")
    if ctx.get("hr"):
        bits.append(f"Estimated heart rate: {ctx['hr']:.0f} BPM.")
    bits.append("These are estimates from a prototype, not a medical reading.")
    return " ".join(bits)


def detect_intent(text):
    for name, rx in INTENTS:
        if rx.search(text):
            return name
    return "general"


def respond(text, ctx):
    """Returns dict(text, action) where action is None or 'breathing'."""
    if CRISIS.search(text):
        return dict(text=("I'm really glad you told me. This sounds serious, and you deserve real human support right now. "
                          "Please contact your flight surgeon or a crewmate immediately - I'm flagging this for ground support. "
                          "I'm here with you in the meantime. " + S.DISCLAIMER), action=None, crisis=True)
    intent = detect_intent(text)
    emotion = ctx.get("emotion") or "Neutral"
    state = ctx.get("state")
    if intent == "breathing":
        return dict(text=S.BREATHING["intro"], action="breathing")
    if intent == "grounding":
        return dict(text=S.GROUNDING, action=None)
    if intent == "motivation":
        return dict(text=random.choice(S.MOTIVATION), action=None)
    if intent == "status":
        return dict(text=status_text(ctx), action=None)
    if intent == "lonely":
        return dict(text=("Feeling far from home is one of the hardest parts of a long mission, and it's very human. "
                          "Would a message to family, a favourite playlist, or a call with a crewmate help today? "
                          "What do you miss most right now?"), action=None)
    if intent == "tired":
        return dict(text=("Fatigue can colour everything. If you can, take a short rest or stretch break. "
                          "A few slow breaths can help too - want me to guide you through them?"), action=None)
    if intent == "stress":
        reply = "That sounds stressful. " + S.REFRAMES.get(emotion, S.REFRAMES["Neutral"])
        if state == "stress":
            reply += " Your indicators also suggest strain - shall we do a breathing exercise first?"
        return dict(text=reply, action=None)
    if intent == "thanks":
        return dict(text="I'm glad. I'm here whenever you need me.", action=None)
    if intent == "greet":
        return dict(text="Hello. I'm MAITRI. How are you feeling right now?", action=None)
    reply = S.REFRAMES.get(emotion, S.REFRAMES["Neutral"])
    if state == "stress":
        reply += " I also notice your stress indicators are up. A breathing exercise might help - just say the word."
    return dict(text=reply, action=None)
