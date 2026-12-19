"""Daily time-aware greetings, wishes, and offline Bible verses for Rabbuni CLI."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class BibleVerse:
    reference: str
    text: str


# 31 uplifting, classic verses (one fresh verse for every day of the month, 100% offline).
DAILY_VERSES: List[BibleVerse] = [
    BibleVerse("Proverbs 3:5-6", "Trust in the Lord with all your heart and lean not on your own understanding; in all your ways submit to him, and he will make your paths straight."),
    BibleVerse("Psalm 118:24", "This is the day that the Lord has made; let us rejoice and be glad in it."),
    BibleVerse("Philippians 4:13", "I can do all this through him who gives me strength."),
    BibleVerse("Joshua 1:9", "Be strong and courageous. Do not be afraid; do not be discouraged, for the Lord your God will be with you wherever you go."),
    BibleVerse("Jeremiah 29:11", "For I know the plans I have for you, declares the Lord, plans to prosper you and not to harm you, plans to give you hope and a future."),
    BibleVerse("Psalm 23:1-3", "The Lord is my shepherd, I lack nothing. He makes me lie down in green pastures, he leads me beside quiet waters, he refreshes my soul."),
    BibleVerse("Isaiah 41:10", "So do not fear, for I am with you; do not be dismayed, for I am your God. I will strengthen you and help you."),
    BibleVerse("Lamentations 3:22-23", "Because of the Lord's great love we are not consumed, for his compassions never fail. They are new every morning; great is your faithfulness."),
    BibleVerse("Matthew 6:33", "But seek first his kingdom and his righteousness, and all these things will be given to you as well."),
    BibleVerse("Romans 8:28", "And we know that in all things God works for the good of those who love him, who have been called according to his purpose."),
    BibleVerse("Psalm 46:1", "God is our refuge and strength, an ever-present help in trouble."),
    BibleVerse("Colossians 3:23", "Whatever you do, work at it with all your heart, as working for the Lord, not for human masters."),
    BibleVerse("Psalm 121:1-2", "I lift up my eyes to the mountains—where does my help come from? My help comes from the Lord, the Maker of heaven and earth."),
    BibleVerse("Isaiah 40:31", "But those who hope in the Lord will renew their strength. They will soar on wings like eagles; they will run and not grow weary."),
    BibleVerse("Psalm 119:105", "Your word is a lamp for my feet, a light on my path."),
    BibleVerse("Matthew 11:28", "Come to me, all you who are weary and burdened, and I will give you rest."),
    BibleVerse("Proverbs 16:3", "Commit to the Lord whatever you do, and he will establish your plans."),
    BibleVerse("Psalm 37:4", "Take delight in the Lord, and he will give you the desires of your heart."),
    BibleVerse("John 14:27", "Peace I leave with you; my peace I give you. Do not let your hearts be troubled and do not be afraid."),
    BibleVerse("Galatians 6:9", "Let us not become weary in doing good, for at the proper time we will reap a harvest if we do not give up."),
    BibleVerse("Psalm 90:17", "May the favor of the Lord our God rest on us; establish the work of our hands for us—yes, establish the work of our hands."),
    BibleVerse("2 Timothy 1:7", "For the Spirit God gave us does not make us timid, but gives us power, love and self-discipline."),
    BibleVerse("1 Peter 5:7", "Cast all your anxiety on him because he cares for you."),
    BibleVerse("Psalm 16:11", "You make known to me the path of life; you will fill me with joy in your presence."),
    BibleVerse("Micah 6:8", "Act justly and love mercy and walk humbly with your God."),
    BibleVerse("James 1:5", "If any of you lacks wisdom, you should ask God, who gives generously to all without finding fault, and it will be given to you."),
    BibleVerse("Psalm 4:8", "In peace I will lie down and sleep, for you alone, Lord, make me dwell in safety."),
    BibleVerse("Numbers 6:24-25", "The Lord bless you and keep you; the Lord make his face shine on you and be gracious to you."),
    BibleVerse("Ephesians 2:10", "For we are God's handiwork, created in Christ Jesus to do good works, which God prepared in advance for us to do."),
    BibleVerse("Psalm 27:1", "The Lord is my light and my salvation—whom shall I fear? The Lord is the stronghold of my life—of whom shall I be afraid?"),
    BibleVerse("1 Corinthians 16:14", "Do everything in love."),
]


def get_time_greeting(user_name: str, now: Optional[datetime] = None) -> Tuple[str, str]:
    """Return (greeting_headline, warm_wish) matched to the current local time of day."""
    ts = now or datetime.now()
    hour = ts.hour
    first_name = (user_name or "Friend").strip().split()[0]

    if 4 <= hour < 12:
        return (
            f"Good Morning, {first_name}!",
            "Wishing you a bright, focused, and blessed morning ahead. Start strong!",
        )
    if 12 <= hour < 17:
        return (
            f"Good Afternoon, {first_name}!",
            "Hope your day is going wonderfully. Keep building with calm and clarity!",
        )
    if 17 <= hour < 21:
        return (
            f"Good Evening, {first_name}!",
            "Well done on today's progress. Wishing you a peaceful and joyful evening!",
        )
    return (
        f"Good Night, {first_name}!",
        "You've done enough for today — take a breath, rest well, and wake up renewed!",
    )


def get_daily_verse(now: Optional[datetime] = None, *, randomize: bool = False) -> BibleVerse:
    """Return today's rotating verse (deterministic by day of year) or a random verse."""
    if randomize:
        return random.choice(DAILY_VERSES)
    ts = now or datetime.now()
    idx = (ts.timetuple().tm_yday - 1) % len(DAILY_VERSES)
    return DAILY_VERSES[idx]


def format_datetime_line(now: Optional[datetime] = None) -> str:
    """Format local date and time in a clean, readable style."""
    ts = now or datetime.now()
    return ts.strftime("%A, %B %d, %Y  ·  %I:%M %p").replace(" 0", " ")
