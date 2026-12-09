"""Predefined supportive scripts (CBT-inspired, non-clinical)."""

BREATHING = {
    "title": "Guided breathing - 4-4-6",
    "steps": [
        {"phase": "Inhale", "seconds": 4, "text": "Breathe in slowly through your nose..."},
        {"phase": "Hold", "seconds": 4, "text": "Hold gently..."},
        {"phase": "Exhale", "seconds": 6, "text": "Breathe out slowly through your mouth..."},
    ],
    "cycles": 5,
    "intro": "Let's slow things down together. Follow the circle: inhale 4, hold 4, exhale 6. We'll do 5 rounds.",
}

GROUNDING = (
    "Let's try 5-4-3-2-1 grounding. Take a breath, then notice:\n"
    "5 things you can see\n4 things you can feel\n3 things you can hear\n2 things you can smell\n1 thing you can taste.\n"
    "Go at your own pace. Tell me what you noticed when you're ready."
)

MOTIVATION = [
    "You are part of something larger than any single day. Every small task you finish keeps the mission - and the crew - moving.",
    "Long missions are built from ordinary days. Showing up for today's routine is already a strong contribution.",
    "Distance makes connection precious. The people who care about you are rooting for you, and so is this whole team.",
    "Feeling the weight of isolation is human. Naming it, as you just did, is a skill - and skills can be practised.",
    "Look at how far the mission has already come. One step, one checklist, one breath at a time.",
]

# Short CBT-style reframing prompts keyed by the dominant emotion
REFRAMES = {
    "Sad": "It sounds heavy right now. What's one thought running through your mind? Sometimes it helps to ask: is this thought a fact, or a feeling in disguise?",
    "Angry": "That frustration makes sense. What happened just before it started? Naming the trigger can take a little of its power away.",
    "Fear": "Feeling uneasy is understandable. What is the worst-case thought here, and what would you tell a crewmate who had it?",
    "Disgust": "Something seems to be bothering you. What would make the next hour a little more comfortable?",
    "Surprise": "Something unexpected? Take a breath, there's no rush to react.",
    "Happy": "It's good to see some lightness. What's contributing to it? Noticing positives helps them last.",
    "Neutral": "I'm here if you want to talk about anything - the mission, your day, or just to think out loud.",
}

DISCLAIMER = "(MAITRI offers supportive guidance only - it is not a medical or clinical service.)"
