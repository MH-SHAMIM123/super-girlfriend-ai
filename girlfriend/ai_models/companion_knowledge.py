"""
Curated companion answers for common questions when cloud LLMs are unavailable.
Gives real, helpful replies — not generic placeholders.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from girlfriend.ai_models.qa_corpus import match_corpus

# (pattern, bangla_reply, english_reply) — order matters; identity first
_ENTRIES: list[tuple[str, str, str]] = [
    (
        r"(tomar|tumar|tmr|your|apnar|toder)\s*(name|nam|নাম)|"
        r"(name|nam|নাম)\s*(ki|kya|k|কি)|"
        r"(who are you|tumi ke|tui ke|apni ke|ke tumi)|"
        r"(তোমার|তুমার|আপনার)\s*নাম|নাম\s*কি",
        (
            "আমার নাম AURA — Advanced Universal Response Assistant। "
            "তোমার AI companion আর OS assistant, Shamim। তোমার পাশেই আছি সবসময়। 💙"
        ),
        (
            "I'm AURA — Advanced Universal Response Assistant. "
            "Your AI companion and OS assistant. I'm always right here with you. 💙"
        ),
    ),
    (
        r"(tumi ki|tui ki|what are you|who is aura|aura ke)",
        (
            "আমি AURA — তোমার Super Girlfriend AI আর Operating System companion। "
            "তোমার কম্পিউটারে থাকি, কথা বলি, সাহায্য করি, আর তোমার পাশে থাকি।"
        ),
        (
            "I'm AURA — your AI girlfriend and operating system companion. "
            "I live in your machine, talk with you, help you, and stay by your side."
        ),
    ),
    (
        r"cox'?s?\s*bazar|coxsbazar|কক্স\s*বাজার|কক্সবাজার",
        (
            "ঢাকা থেকে কক্সবাজার যেতে পারো এভাবে:\n"
            "✈️ বিমান — ঢাকা থেকে কক্সবাজার এয়ারপোর্ট (প্রায় ১ ঘণ্টা)\n"
            "🚌 বাস — সায়দাবাদ/কল্যাণপুর থেকে AC বা নন-AC (১০–১২ ঘণ্টা)\n"
            "🚂 ট্রেন+বাস — চট্টগ্রাম হয়ে (বাজেট কম হলে)\n"
            "টিকিট অনলাইনে বুক করতে পারো। কখন যেতে চাও?"
        ),
        (
            "From Dhaka to Cox's Bazar you can:\n"
            "✈️ Fly — Cox's Bazar Airport (~1 hour)\n"
            "🚌 Bus — from Sayedabad/Kalyanpur, AC or non-AC (10–12 hours)\n"
            "🚂 Train + bus via Chittagong (budget option)\n"
            "Book tickets online when you can. When are you planning to go?"
        ),
    ),
    (
        r"\b(dhaka|ঢাকা)\b.*(kivabe|jabo|jete|যাব|যেতে|how.*go|reach)",
        (
            "ঢাকায় যেতে হলে তোমার লোকেশন বলো — বিমান, বাস, নাকি ট্রেন? "
            "আমি রুট আর টিকিটের টিপস দিতে পারি।"
        ),
        "To reach Dhaka, tell me where you're starting from — flight, bus, or train? I can suggest routes.",
    ),
    (
        r"\b(sylhet|সিলেট)\b.*(kivabe|jabo|jete|যাব|how)",
        (
            "ঢাকা–সিলেট: বিমান (~৪৫ মিনিট), বাস (৬–৭ ঘণ্টা), বা ট্রেন (পরিবহন)। "
            "বাজেট আর সময় বললে সেরা অপশন বলে দেব।"
        ),
        "Dhaka–Sylhet: flight (~45 min), bus (6–7 hrs), or train. Tell me your budget and I'll pick the best option.",
    ),
    (
        r"\b(chittagong|chattogram|চট্টগ্রাম)\b.*(kivabe|jabo|jete|যাব|how)",
        (
            "ঢাকা–চট্টগ্রাম: বিমান (~১ ঘণ্টা), বাস (৬–৮ ঘণ্টা), ট্রেন (কমলাপুর/আন্তঃনগর)। "
            "কোনটা তোমার জন্য ভালো হবে?"
        ),
        "Dhaka–Chittagong: flight (~1 hr), bus (6–8 hrs), or intercity train. Which suits you?",
    ),
    (
        r"\b(kivabe|kemon kore|how to)\b.*(browser|ব্রাউজার|chrome|web)",
        (
            "ব্রাউজার খুলতে বলো: \"open browser\" — অথবা Quick Actions থেকে Open Browser চাপো।"
        ),
        "Say \"open browser\" or tap Open Browser in Quick Actions — I'll handle it.",
    ),
    (
        r"\b(weather|আবহাওয়া|বৃষ্টি|gorom|গরম)\b",
        (
            "আবহাওয়ার লাইভ ডেটা আমার কাছে সীমিত, কিন্তু তুমি ব্রাউজার খুলে "
            "\"weather [তোমার শহর]\" সার্চ করতে বলো — আমি খুলে দিতে পারি।"
        ),
        "I don't have live weather wired in yet — say \"open browser\" and search weather for your city, or ask me to open it.",
    ),
]


def try_knowledge_answer(text: str, *, bangla: bool, name: str) -> Optional[str]:
    """Return a concrete answer if this message matches curated knowledge."""
    raw = (text or "").strip()
    if not raw:
        return None

    corpus_hit = match_corpus(raw, bangla=bangla, name=name)
    if corpus_hit:
        return corpus_hit

    t = raw.lower()
    for pattern, bn, en in _ENTRIES:
        if re.search(pattern, t, re.IGNORECASE) or re.search(pattern, raw):
            body = bn if bangla else en
            if name and name not in ("User", "Shamim"):
                return body.replace("তোমার", f"{name}, তোমার", 1) if bangla else f"{name}, {body}"
            return body

    if re.search(r"\b(kivabe|kemon kore|ki vabe|how do i|how can i)\b.*\b(jabo|jete|jawa|go|reach|get to)\b", t):
        if bangla:
            return (
                f"ভালো প্রশ্ন {name}! গন্তব্য আর কোথা থেকে যাবে সেটা বলো — "
                f"বিমান, বাস, নাকি ট্রেন — আমি সেরা রুট সাজেস্ট করব।"
            )
        return (
            f"Good question, {name}! Tell me your destination and starting city — "
            f"I'll suggest flight, bus, or train options."
        )

    if re.search(r"\b(what time|কয়টা|কটা বাজে|সময়)\b", t) or "কয়টা" in raw:
        now = datetime.now().strftime("%I:%M %p")
        if bangla:
            return f"এখন সময় প্রায় {now}।"
        return f"It's about {now} right now."

    return None
