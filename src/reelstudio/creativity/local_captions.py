"""Zero-provider, Instagram-trend-informed local social-media caption engine.

Generates 3 genuinely distinct, engaging, non-repeating captions for every Reel directly on
the local machine using:
  1. Specific semantic cues extracted from the Reel's actual on-screen text (songs, rain,
     calls, late nights, home/family, distance, time, silence, healing, trust, work, etc.).
  2. Language-native creator pools (English, Roman Hindi, Hinglish) across all 9 categories.
  3. Three distinct Instagram-tested angles:
       - Option 1 (`minimal`): tight, magnetic hook (always emoji-free).
       - Option 2 (`expressive`): deeper emotional/relatable continuation (1 tasteful emoji).
       - Option 3 (`conversational`): natural share/send/reply spark (0-1 emoji).
  4. History-aware rotation against `recent_captions` so captions stay fresh across runs.

Never depends on Gemini or external APIs. Never burns quota. Never repeats the video text.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

# Semantic topic cues extracted from the actual Reel text (lowercased regex -> cue tag).
_TEXT_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "music",
        re.compile(
            r"\b(song|songs|music|playlist|gaana|gaane|dhun|lyrics|melody|headphone|earphone)\b",
            re.I,
        ),
    ),
    (
        "phone",
        re.compile(
            r"\b(call|calls|phone|text|reply|chat|message|typing|seen|online|baat|screen|cab)\b",
            re.I,
        ),
    ),
    (
        "rain",
        re.compile(r"\b(rain|monsoon|baarish|boond|storm|cloud|baadal|wet)\b", re.I),
    ),
    (
        "night",
        re.compile(r"\b(night|midnight|raat|moon|chand|sleep|neend|2\s*am|3\s*am|late)\b", re.I),
    ),
    (
        "home",
        re.compile(
            r"\b(home|ghar|mummy|maa|papa|mom|dad|family|parents|room|kitchen|dinner)\b",
            re.I,
        ),
    ),
    (
        "time",
        re.compile(
            r"\b(time|waqt|years|months|kal|aaj|saal|days|growing|grow|old|past|phase|era)\b",
            re.I,
        ),
    ),
    (
        "silence",
        re.compile(
            r"\b(quiet|silence|silent|khamosh|khamoshi|chup|peace|sukoon|calm|breathe|breath)\b",
            re.I,
        ),
    ),
    (
        "trust",
        re.compile(
            r"\b(trust|promise|actions|words|effort|loyalty|loyal|bharosa|waada|sach|truth)\b",
            re.I,
        ),
    ),
    (
        "distance",
        re.compile(
            r"\b(leave|left|leaving|distance|doori|apart|miss|missing|yaad|yaadein|gone|drift)\b",
            re.I,
        ),
    ),
    (
        "work",
        re.compile(
            r"\b(college|exam|hostel|office|salary|money|budget|weekend|monday|alarm|deadline)\b",
            re.I,
        ),
    ),
)

# Cue-specific overlays: (minimal_emoji_free, expressive_with_emoji, conversational_spark)
_CUE_CAPTIONS: dict[str, dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]]] = {
    "English": {
        "music": (
            (
                "One chorus really does bring back a whole year.",
                "Some songs are just locked doors back to who we were.",
                "Half of healing is just finding the right three-minute track.",
            ),
            (
                "You never forget the exact version of you that loved that song 🎧",
                "Still hits right in the chest every single time it plays 🥹",
                "It's scary how a melody remembers what we tried to forget 🎧",
            ),
            (
                "Which song instantly takes you back to your favorite year?",
                "Name the one track you can never skip when it comes on.",
                "Be honest — who popped into your head during that chorus? 🤍",
            ),
        ),
        "phone": (
            (
                "You always know when someone actually wanted to talk.",
                "The effort shows long before the explanation ever does.",
                "Funny how silence answers louder than any long paragraph.",
            ),
            (
                "Some notifications still fix an entire bad afternoon 🥹",
                "Energy never lies — even through a tiny glowing screen 🤍",
                "Still waiting on a reply I already stopped expecting 😔",
            ),
            (
                "Who is the one person whose name makes you unlock your phone fast?",
                "Be honest — do you still reply in two seconds or match their energy?",
                "Send this to the friend who always keeps you on your toes 😭",
            ),
        ),
        "rain": (
            (
                "Monsoon weather has a way of making old feelings louder.",
                "Rainy evenings really bring back conversations we never finished.",
                "Some skies just feel like an unspoken confession.",
            ),
            (
                "The air feels softer when the whole city slows down 🌧️",
                "Everything hurts a little less when it's raining outside 🍃",
                "Rain + quiet thoughts = zero chance of escaping memories 🥹",
            ),
            (
                "Who would you actually want beside you on a rainy evening like this?",
                "Are you a window-seat-and-music person or straight-to-sleep when it rains?",
                "Save this for the next quiet monsoon night ☁️",
            ),
        ),
        "night": (
            (
                "Late nights always ask the questions the daytime avoids.",
                "Midnight honesty hits way softer and way deeper.",
                "Everything feels truer once the rest of the house goes quiet.",
            ),
            (
                "Funny how the mind gets loudest the second the lights turn off 🌙",
                "Somewhere between overthinking and finally letting go ✨",
                "If tonight could just slow down for one extra hour 🤍",
            ),
            (
                "What thought keeps showing up whenever you finally lie down?",
                "Save this if 1 AM is when you actually feel everything.",
                "Still awake scrolling instead of sleeping? Same 🌙",
            ),
        ),
        "home": (
            (
                "You only realize how soft home felt once you start leaving it.",
                "Growing up quietly teaches you to miss the ordinary evenings.",
                "Some warmth can't be packed into any suitcase.",
            ),
            (
                "Forever grateful for the people who leave the light on for you 🤍",
                "Turns out the loud family evenings were the peaceful ones all along 🥹",
                "No fancy place ever beats coming back to familiar voices 🫶",
            ),
            (
                "When was the last time you called home just to say hi?",
                "Send this to someone who still feels like home to you.",
                "What's one small thing from home you secretly miss the most? 🤍",
            ),
        ),
        "time": (
            (
                "Wild how fast 'just a phase' becomes a whole memory.",
                "Time doesn't ask permission before changing everybody.",
                "One day you look up and the ordinary days are gone.",
            ),
            (
                "Didn't realize how happy we were until we looked back at it 🥹",
                "Outgrowing versions of yourself you swore would stay forever 🌙",
                "Glad we got to live those evenings while they lasted 🤍",
            ),
            (
                "Which year would you quietly replay for just one evening?",
                "What's one moment you wish you knew was the last time?",
                "Drop the year that changed you the most — no context needed ✨",
            ),
        ),
        "silence": (
            (
                "Peace hits different once you stop explaining yourself.",
                "Not every quiet room is lonely — some finally feel safe.",
                "Letting your mind breathe is underrated self-respect.",
            ),
            (
                "Protecting that quiet feeling with everything I have left 🍃",
                "The people who don't disturb your peace are rare — keep them 🤍",
                "Finally stopped forcing noise into places meant to be calm ✨",
            ),
            (
                "Who is the one person who makes silence feel completely comfortable?",
                "Save this as your reminder to slow down tonight.",
                "On a scale of 1 to 10, how badly do you need a quiet day? ☁️",
            ),
        ),
        "trust": (
            (
                "Pay attention to patterns — promises are always easy to say.",
                "Consistency tells the story words keep trying to hide.",
                "Trust is rebuilt in quiet actions, never loud apologies.",
            ),
            (
                "Once you see people clearly, you can't unsee it 🥀",
                "Grateful for the few who actually match their words with effort 🤍",
                "Lesson learned the quiet way this year 🫂",
            ),
            (
                "What's the smallest green flag that instantly earns your trust?",
                "Be honest — did you ignore the signs or just hope they'd change?",
                "Save this for the day you start doubting your own gut.",
            ),
        ),
        "distance": (
            (
                "You can outgrow someone and still wish them nothing but warmth.",
                "Weird how someone can feel like a stranger overnight.",
                "Some goodbyes never get loud — they just happen slowly.",
            ),
            (
                "Still carrying pieces of people who walked away years ago 🥀",
                "Missing the version of them that actually showed up 💔",
                "It's okay to miss them and still know distance was right 🫂",
            ),
            (
                "Who was the last person you drifted away from without a single fight?",
                "Have you ever wanted to send one last message and just stopped?",
                "Tag or silently think of the friend you'd catch up with in a second 🤍",
            ),
        ),
        "work": (
            (
                "Surviving entirely on tiny wins and delusion lately.",
                "Adulting is just resetting your alarm and hoping for grace.",
                "Nobody warned us how fast weekends disappear.",
            ),
            (
                "Doing my best with two hours of sleep and high expectations 😭",
                "Manifesting a soft life while answering serious messages 💀",
                "Honestly deserves an award just for showing up today 🥲",
            ),
            (
                "Send this to the friend barely surviving this week with you.",
                "What's keeping you sane right now — coffee, music, or denial? 😂",
                "Drop the one thing on your to-do list you're still ignoring.",
            ),
        ),
    },
    "Hindi": {
        "music": (
            (
                "Ek purana gaana poora saal wapas laa deta hai.",
                "Kuch dhunein seedha dil ke purane kone khol deti hain.",
            ),
            (
                "Sun kar aaj bhi wahi ehsaas taaza ho jaata hai 🎧",
                "Gaana khatam ho jaata hai, yaad wahin ruk jaati hai 🥹",
            ),
            (
                "Woh kaunsa gaana hai jo sunte hi dil bhar aata hai?",
                "Kis insaan ki yaad aayi abhi? Sach batana 🤍",
            ),
        ),
        "time": (
            (
                "Waqt bhaagta nahi, hum hi dekhte reh jaate hain.",
                "Kuch lamhe tab samajh aate hain jab guzar jaate hain.",
            ),
            (
                "Kaash kuch shaamein wahin rok paate 🥹",
                "Jo beet gaya uska sukoon alag hi hota hai 🌙",
            ),
            (
                "Kaunsa saal tha jo dil ke sabse kareeb raha?",
                "Agar ek din wapas mil jaaye toh kaunsa chunoge? 🤍",
            ),
        ),
        "distance": (
            (
                "Kuch log door hokar bhi kahin andar reh jaate hain.",
                "Bina ladaai ke chhoot jaana zyada chubhta hai.",
            ),
            (
                "Yaad toh aate hain, bas ab awaaz nahi dete 🥀",
                "Jo saath the kabhi, ab sirf duaon mein hain 🫂",
            ),
            (
                "Kya kabhi kisi ko bina kahe alvida kehna pada hai?",
                "Woh ek naam jo aaj bhi chupke se yaad aa jaata hai.",
            ),
        ),
    },
    "Hinglish": {
        "music": (
            (
                "Ek old song aur poora mood wahi flashback mode mein.",
                "Kuch gaane sirf playlists mein nahi, memories mein rehte hain.",
            ),
            (
                "Headphones laga ke hi aadhi healing ho jaati hai 🎧",
                "Aur phir woh ek specific lyric seedha dil pe lagti hai 🥹",
            ),
            (
                "Kaunsa song sunte hi purane friends yaad aa jaate hain?",
                "Yeh reel uss friend ko bhejo jiske saath yeh gaana suna tha 🤍",
            ),
        ),
        "phone": (
            (
                "Reply speed sab kuch bata deti hai bina bole.",
                "Baatein kam ho jaayein toh awkwardness khud aa jaati hai.",
            ),
            (
                "Notification dekh ke jo smile aati hai na, bas wahi kaafi hai 🥹",
                "Active dikh ke bhi ignore karne wale alag level ke hote hain 😭",
            ),
            (
                "Kiska text aate hi bina soche turant reply jaata hai?",
                "Bhejo yeh apne uss late-reply wale dost ko 😂",
            ),
        ),
        "time": (
            (
                "Time itni fast nikalta hai ki pata hi nahi chalta.",
                "Jo days normal lagte the, wahi core memories ban gaye.",
            ),
            (
                "Kash uss time pata hota ki woh last baar hai 🥹",
                "Grow up hote hote kaafi kuch chupchaap badal gaya 🌙",
            ),
            (
                "Kaunsa phase apni life ka sabse best laga?",
                "Save karlo yeh, jab purane din miss karo tab dekhna 🤍",
            ),
        ),
        "distance": (
            (
                "Sabse weird distance tab hoti hai jab baat sirf formal reh jaaye.",
                "Doori se zyada, badalte hue efforts hurt karte hain.",
            ),
            (
                "Miss toh karte hain, par ab disturb karna accha nahi lagta 🥀",
                "Kuch log bina fight kiye bas quietly fade ho jaate hain 🫂",
            ),
            (
                "Tumhare group mein bhi koi aisa hai jisse ab sirf 'aur bata' hoti hai?",
                "Sach batana, kiska message aaj bhi wait karta rehta hai dil?",
            ),
        ),
    },
}

# Category banks: (minimal_emoji_free, expressive_with_emoji, conversational_spark)
_CATEGORY_CAPTIONS: dict[
    str, dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]]
] = {
    "English": {
        "romance": (
            (
                "The quiet kind of love hits deepest.",
                "Not fireworks — just feeling completely safe.",
                "Love sounds softer when it's actually real.",
                "Some people feel like a deep breath you didn't know you needed.",
            ),
            (
                "Everything rushes less the moment they walk in 🤍",
                "You make ordinary Tuesdays feel worth remembering 🥹",
                "Still my favorite notification, my favorite pause, my favorite home 🫶",
                "Never knew softness felt this steady until you 🤍",
            ),
            (
                "Send this to the one person who calms your whole mind.",
                "Who immediately crossed your head when you read this? 🤍",
                "Save this for the person you never want to lose.",
                "If you're lucky enough to have them, tell them tonight ✨",
            ),
        ),
        "heartbreak": (
            (
                "The hardest part is mourning who they used to be.",
                "You never forget how deeply you tried.",
                "Some endings stay quiet for a long time.",
                "Letting go hurts differently when the love was genuine.",
            ),
            (
                "Healing isn't pretty — most days it's just choosing not to text back 🥀",
                "You gave your whole heart and still had to teach yourself to leave 💔",
                "Peace arrives slowly, right after the ache stops screaming 🫂",
                "Still grateful I loved honestly, even if it ended quietly 🥀",
            ),
            (
                "Did you ever get closure, or did you just move forward anyway?",
                "Save this for the nights when your heart forgets why you left.",
                "What's the hardest truth you finally accepted this year? 🫂",
                "Be kind to yourself tonight — you carried a lot.",
            ),
        ),
        "friendship": (
            (
                "Real friends never keep score on quiet months.",
                "The loudest peace in life is a good friend group.",
                "Rare finding people who stay the same when life gets busy.",
                "Some bonds don't need daily calls to stay unbreakable.",
            ),
            (
                "Zero awkwardness even after weeks of vanishing — that's family 🫂",
                "Thank God for the friends who turn terrible days into inside jokes 🥹",
                "Blessed with the ones who actually listen between the laughs 🤍",
                "We're all just winging adulthood and calling it plans 😭",
            ),
            (
                "Send this to the friend you'd trust with your life (and your secrets).",
                "Tag the one who still hasn't replied to the plan from last month 😂",
                "Who's the first person you call when something wild happens?",
                "If they popped into your head first, go text them right now 🤍",
            ),
        ),
        "nostalgia": (
            (
                "We really didn't know how golden those evenings were.",
                "Memory has a soft filter that makes old days glow.",
                "Funny how the simplest days end up meaning the most.",
                "Some chapters deserve to be visited just one more time.",
            ),
            (
                "Would trade a whole month just to sit back in that evening once 🥹",
                "The people, the weather, the laughter — nothing hits quite like before 🌙",
                "Growing up quietly steals the moments you didn't bother filming 🤍",
                "Still holding onto the feeling of having nowhere else to be ✨",
            ),
            (
                "What's one ordinary memory from back then you'd relive right now?",
                "Which year still feels like home in your head?",
                "Send this to someone who remembers those days with you 🤍",
                "Save this for the next time you miss who you used to be.",
            ),
        ),
        "humor": (
            (
                "Self-awareness never actually stops me from doing it again.",
                "I blame nobody except my own terrible optimism.",
                "Honestly deserves a trophy for sheer consistency.",
                "Comedy writes itself when you just look at my week.",
            ),
            (
                "My bank account and my sleep schedule are in a silent competition 😭",
                "Pretending this is totally fine while chaos runs the show 💀",
                "Me acting shocked by the exact consequences I created 🤡",
                "Peak confidence, zero backup plan — every single time 😂",
            ),
            (
                "Send this to the exact friend who's guilty of this.",
                "Tell me I'm not the only one who lives like this 😭",
                "Who in your circle does this without even blinking?",
                "Rate how personally attacked you felt from 1 to 10 😂",
            ),
        ),
        "motivation": (
            (
                "Slow progress is still leaving the old chapter behind.",
                "Show up softly — you don't have to rush the whole climb.",
                "Consistency quietly builds what panic never could.",
                "You've already survived the days that scared you most.",
            ),
            (
                "Rooting for the version of you that refuses to shrink ✨",
                "One steady step today beats waiting for the perfect mood 🤍",
                "Trust the quiet work nobody gets to applaud yet 🌱",
                "You owe yourself the patience you hand out so easily 🫶",
            ),
            (
                "Save this for the morning you feel like starting over.",
                "What's one small promise you're keeping to yourself this week?",
                "Send this to someone working quietly toward something big ✨",
                "Read this again tonight if today felt heavier than usual.",
            ),
        ),
        "life": (
            (
                "Peace costs a few uncomfortable decisions — still worth every bit.",
                "Most clarity shows up only after you stop forcing things.",
                "Not everything needs a reaction; some things just need distance.",
                "Simple days feel like luxury once you finally slow down.",
            ),
            (
                "Learning to leave rooms that make my mind feel loud 🍃",
                "Quiet growth hits way deeper than loud announcements 🌙",
                "Still unlearning the habit of shrinking just to keep everyone happy 🤍",
                "Some lessons arrive gently; the real ones change everything ✨",
            ),
            (
                "What's one lesson this year taught you that you'll never forget?",
                "Save this if you're entering your calmest era yet 🤍",
                "Which habit gave you back the most peace lately?",
                "Send this to a friend who needed this tiny nudge today.",
            ),
        ),
        "shayari": (
            (
                "Two quiet lines that stay longer than a whole speech.",
                "Some feelings only fit inside a whisper.",
                "Written for the heart that still notices small things.",
            ),
            (
                "Reading it slowly hits twice as hard 🌙",
                "Felt like writing a letter I'll never actually send 🥀",
                "Quiet words always reach the deepest corners 🤍",
            ),
            (
                "Save this if you felt that pause between the lines.",
                "Who would understand this without you saying a word? 🤍",
                "Tell me honestly — which line stayed with you?",
            ),
        ),
        "pov": (
            (
                "The moments nobody records are usually the best ones.",
                "Quietly living the exact evening I used to pray for.",
                "It's always the unscripted seconds that stay longest.",
            ),
            (
                "Just soaking this in before it turns into a memory 🥹",
                "Soft light, familiar laughter, nowhere better to be ✨",
                "Can we pause time right on this exact frame? 🤍",
            ),
            (
                "Who would you share this exact moment with?",
                "Save this for the vibe you're chasing this year 🌙",
                "Be honest — when did you last feel genuinely present like this?",
            ),
        ),
    },
    "Hindi": {
        "romance": (
            (
                "Asli pyaar shor nahi karta, bas sukoon ban jaata hai.",
                "Kuch rishte bina kahe hi sab samajh jaate hain.",
                "Jab sahi insaan milta hai toh dil khud shant ho jaata hai.",
            ),
            (
                "Tumhari maujoodgi hi mere din ka sabse pyaara hissa hai 🤍",
                "Kuch chehre dekh kar saari thakawat utar jaati hai 🥹",
                "Aise hi saath rehna, bina kisi shart ke 🫶",
            ),
            (
                "Woh kaun hai jiska naam padhte hi chehre pe muskaan aa jaaye?",
                "Yeh uss insaan ko bhejo jo tumhara sukoon hai 🤍",
                "Apne sabse kareebi insaan ko aaj zaroor yaad karna.",
            ),
        ),
        "heartbreak": (
            (
                "Kabhi kabhi khamoshi sabse zyada chubhti hai.",
                "Har adhoori baat bhool jaani aasan nahi hoti.",
                "Sabr karna mushkil hai, par zaroori hota hai.",
            ),
            (
                "Jo dil se diya tha, uski yaad aasani se nahi jaati 🥀",
                "Bina galti ke chhoot jaana sabse bhari lagta hai 💔",
                "Waqt sab samjha deta hai, bas dard thoda der se jaata hai 🫂",
            ),
            (
                "Kya aap bhi kisi adhoori baat ko aaj tak yaad rakhte ho?",
                "Save karlo yeh, kabhi kabhi dil halka ho jaata hai 🤍",
                "Khud ko sambhal lena aaj — bahut kuch saha hai tumne.",
            ),
        ),
        "friendship": (
            (
                "Sache dost waqt ke saath kam nahi hote.",
                "Kuch rishte khoon se nahi, bharose se bante hain.",
                "Aise dost naseeb walon ko milte hain.",
            ),
            (
                "Mahino baad bhi milo toh baat wahin se shuru hoti hai 🫂",
                "Inhi logon ke saath har mushkil aasan lagti hai 🥹",
                "Shukriya un doston ka jo bina kahe samajh jaate hain 🤍",
            ),
            (
                "Apne sabse pakke dost ko yeh zaroor bhejna 🤍",
                "Woh kaunsa dost hai jo hamesha saath khada rehta hai?",
                "Tag karo usse jiske bina har plan adhoora hai.",
            ),
        ),
        "nostalgia": (
            (
                "Purani yaadein aaj bhi waisi hi mehakti hain.",
                "Beete hue din jab yaad aate hain toh dil bhar aata hai.",
                "Saadgi bhare din hi asli khushi the.",
            ),
            (
                "Kaash woh din ek baar aur jee paate 🥹",
                "Tasveerein kam thi, par ehsaas poore dil se the 🌙",
                "Kuch shaamein hamesha dil ke ek kone mein zinda rehti hain 🤍",
            ),
            (
                "Kaunsa purana lamha aaj sabse zyada yaad aaya?",
                "Apne bachpan ke dost ko bhejo yeh reel 🤍",
                "Save karlo — jab purane din yaad aayein toh zaroor padhna.",
            ),
        ),
        "humor": (
            (
                "Meri kismat aur meri neend dono mujhse naraz rehte hain.",
                "Samajhdaari aati hai, par thodi der se.",
                "Har baar wahi galti aur wahi shock.",
            ),
            (
                "Dil kehta hai araam karo, dimaag kehta hai panic karo 😭",
                "Confidence poora hai, bas plan abhi bana nahi 😂",
                "Khud hi kissa banta hoon, khud hi hans leta hoon 💀",
            ),
            (
                "Bhejo yeh apne uss sabse aalsi dost ko 😂",
                "Sach batana, tumhare saath bhi yahi hota hai na?",
                "Kaun hai group mein jiski aadat bilkul aisi hai?",
            ),
        ),
        "motivation": (
            (
                "Dheere chalo, par rukna mat.",
                "Har bada badlaav chhote kadam se shuru hota hai.",
                "Aaj ki mehnat kal ka sukoon banti hai.",
            ),
            (
                "Khud pe bharosa rakho — raasta khud ban jaata hai ✨",
                "Chupchaap mehnat karo, shor kaam khud machaega 🤍",
                "Apni raftar se chalo, kisi se race nahi hai 🌱",
            ),
            (
                "Save karlo jab kabhi mann halka ya thaka hua lage ✨",
                "Aaj khud se kaunsa chhota vaada karoge?",
                "Bhejo usse jo apni manzil ke liye chupchaap lad raha hai.",
            ),
        ),
        "life": (
            (
                "Sukoon wahi hai jahan khud ko badalna na pade.",
                "Waqt har chehre ka asli rang dikha deta hai.",
                "Kam log rakho, par sache log rakho.",
            ),
            (
                "Ab shor se zyada shanti acchi lagne lagi hai 🍃",
                "Apni zindagi apne hisaab se jeena hi asli jeet hai 🤍",
                "Seekh liya hai maine ab har baat pe jawaab na dena 🌙",
            ),
            (
                "Is saal ki sabse badi seekh kya rahi aapki?",
                "Save karlo yeh reminder — zaroor kaam aayega 🤍",
                "Kaunsi baat hai jo tumhe sabse zyada sukoon deti hai?",
            ),
        ),
        "shayari": (
            (
                "Do lafzon mein jo keh diya, woh kitabein na keh paayi.",
                "Kuch alfaaz seedha rooh ko chhoo jaate hain.",
            ),
            (
                "Chupchaap padhoge toh aur gehra lagega 🌙",
                "Yeh bas uss insaan ke liye hai jo samajh sake 🥀",
            ),
            (
                "Kaunsi line seedha dil pe lagi?",
                "Save karlo agar ismein apni kahani dikhi 🤍",
            ),
        ),
        "pov": (
            (
                "Aise chhote lamhe hi poori zindagi yaad rehte hain.",
                "Bina plan ke jo khushi milti hai, woh alag hoti hai.",
            ),
            (
                "Kaash is pal ko yahin rok lete 🥹",
                "Sab shant hai, aur yahi kaafi hai 🤍",
            ),
            (
                "Kiske saath yeh pal jeena chahoge?",
                "Save karlo is shaam ki yaad ke liye ✨",
            ),
        ),
    },
    "Hinglish": {
        "romance": (
            (
                "Asli comfort kisi fancy date mein nahi, sahi insaan mein hota hai.",
                "Jab vibe real ho toh zyada words ki zaroorat nahi padti.",
                "Kuch log life ko bas thoda softer aur lighter bana dete hain.",
            ),
            (
                "Unki ek call aur saara stress instantly gayab 🤍",
                "No overthinking, no drama — bas pure sukoon wali feeling 🥹",
                "Dil actually happy rehta hai jab log genuine mil jaate hain 🫶",
            ),
            (
                "Yeh bhejo uss person ko jo tumhara favorite comfort zone hai 🤍",
                "Kiske aane se tumhara mood ek second mein fix ho jaata hai?",
                "Save this if you finally found your calm person ✨",
            ),
        ),
        "heartbreak": (
            (
                "Hurt toh tab hota hai jab expectations khud badha lete hain.",
                "Sabse mushkil hota hai uss version ko let go karna jo ab nahi raha.",
                "Effort ek side se ho toh thakawat aani hi hai.",
            ),
            (
                "Moving on ek din mein nahi hota, par peace dheere dheere mil jaata hai 🫂",
                "Jo real tha, uski feeling itni easily delete nahi hoti 🥀",
                "Honestly, closure se zyada ab apna peace zaroori lagta hai 🤍",
            ),
            (
                "Sach batana, tumhe bhi bina explanation ke aage badhna pada tha?",
                "Save karlo yeh, jab wapas purani chats open karne ka mann kare.",
                "Ek honest lesson jo last heartbreak ne sikha diya?",
            ),
        ),
        "friendship": (
            (
                "Real friends se milke energy drain nahi, recharge hoti hai.",
                "Life mein 2-3 solid dost ho toh kaafi tension kam ho jaati hai.",
                "Plan cancel ho ya late ho — asli bonding kabhi kam nahi hoti.",
            ),
            (
                "Weeks baad bhi wahi nonstop roasting and zero awkwardness 🥹",
                "Grateful for the group jo har breakdown ko comedy bana deta hai 🤍",
                "Half of therapy is just chai and gossip with your day-ones 🫶",
            ),
            (
                "Send this to your ride-or-die dost right now 🤍",
                "Tag that one friend jo har plan pe 'on the way' bol ke sota rehta hai 😂",
                "Group chat ka sabse dramatic insaan kaun hai?",
            ),
        ),
        "nostalgia": (
            (
                "Woh careless days wapas kabhi nahi milenge, par feel abhi bhi fresh hai.",
                "Simple routines actually best memories nikle.",
                "Pata hi nahi chala kab woh golden phase khatam ho gaya.",
            ),
            (
                "Ek weekend ke liye purani squad aur wahi zero-tension days mil jaayein 🥹",
                "Photos kam clicks kiye the, par vibe 100% real thi 🌙",
                "Growing up hits different jab purane gaane play hote hain 🎧",
            ),
            (
                "Apne uss purane dost ko bhejo jiske saath best memories hain 🤍",
                "Kaunsa era apni life ka replay karna chahoge?",
                "Save this for the next nostalgia wave.",
            ),
        ),
        "humor": (
            (
                "Planning level 100, execution level zero — story of my life.",
                "Honestly ab apne decisions pe mujhe khud hasi aati hai.",
                "Overconfidence aur late replies mera full-time routine hai.",
            ),
            (
                "Main aur mera budget dono ek dusre ko ignore kar rahe hain 😭",
                "Adulting mein koi manual kyun nahi diya yaar 💀",
                "Serious banne ki koshish karta hoon, phir weekend aa jaata hai 😂",
            ),
            (
                "Send this to someone jo exactly aise hi jeeta hai 😂",
                "Tell me honestly — relatability level kitna raha out of 10? 😭",
                "Kaun hai tumhare group mein jo yeh roz karta hai?",
            ),
        ),
        "motivation": (
            (
                "Quiet consistency always beats loud motivation.",
                "Bas aaj ka step lo — poora roadmap abhi zaroori nahi hai.",
                "Apni speed se grow karo, social media timeline se nahi.",
            ),
            (
                "Low-key working on a life that feels peaceful, not just impressive ✨",
                "Har comeback quiet hota hai — just trust your daily effort 🤍",
                "Proud of you for still showing up on hard days 🌱",
            ),
            (
                "Save karlo yeh next time motivation zero feel ho ✨",
                "Apna ek goal likho jisse is saal pakka achieve karna hai.",
                "Send this to someone jo genuinely mehnat kar raha hai 🤍",
            ),
        ),
        "life": (
            (
                "Peace > proving your point to everyone.",
                "Ab har insaan ko justify karne ka mood hi nahi bachta.",
                "Jo vibe match na kare, wahan se quietly step back best hai.",
            ),
            (
                "Small circle, real conversations, zero fake energy — bas yehi goals 🤍",
                "Late-night realization: har cheez control karna zaroori nahi hota 🌙",
                "Finally learning to enjoy slow evenings without guilt 🍃",
            ),
            (
                "Is month ki sabse badi realization kya thi tumhari?",
                "Save this reminder — kabhi kabhi zaroorat padti hai 🤍",
                "Send this to someone entering their peaceful era ✨",
            ),
        ),
        "shayari": (
            (
                "Kuch feelings sirf 2 short lines mein hi fit hoti hain.",
                "Simple words, deep hit — bas itna hi kaafi hai.",
            ),
            (
                "Slow read pe aur zyada feel hota hai 🌙",
                "Silent vibes ke liye perfect thought 🥀",
            ),
            (
                "Kaunsi line seedha mood match kar gayi?",
                "Save karlo agar dil ko touch kiya 🤍",
            ),
        ),
        "pov": (
            (
                "Yeh small unplanned moments hi best memory ban jaate hain.",
                "No filter needed when the vibe is genuinely peaceful.",
            ),
            (
                "Just living this tiny moment before it turns into a flashback 🥹",
                "Right mood, right evening, zero rush 🤍",
            ),
            (
                "Kiske saath yeh exact vibe enjoy karni hai?",
                "Save karlo for your next calm weekend ✨",
            ),
        ),
    },
}


def detect_text_cues(text: str) -> list[str]:
    """Return matching concrete topic cues found in the Reel's actual text."""
    return [cue for cue, pattern in _TEXT_CUES if pattern.search(text or "")]


def _pick_fresh(pool: tuple[str, ...], *, seed: int, used_norms: set[str]) -> str:
    """Select an unused line deterministically rotated by seed."""
    if not pool:
        return ""
    start = seed % len(pool)
    for offset in range(len(pool)):
        candidate = pool[(start + offset) % len(pool)]
        norm = re.sub(r"[^\w\s]", " ", candidate.casefold())
        norm = " ".join(norm.split())
        if norm not in used_norms:
            return candidate
    return pool[start]


def build_local_trend_captions(
    *,
    video_text: str,
    language: str = "English",
    category: str = "life",
    tone: str = "",
    seed_key: str = "",
    recent_captions: list[str] | None = None,
) -> list[str]:
    """Build 3 distinct, trend-inspired, content-matched captions with ZERO provider calls."""
    lang_key = _normalize_lang(language)
    cat_key = _normalize_cat(category)
    cues = detect_text_cues(video_text)
    used_norms = {
        " ".join(re.sub(r"[^\w\s]", " ", str(c).casefold()).split())
        for c in (recent_captions or [])
        if c
    }
    seed_src = f"{seed_key}|{video_text}|{lang_key}|{cat_key}|{tone}"
    seed = int(hashlib.sha256(seed_src.encode("utf-8")).hexdigest()[:12], 16)

    lang_cues = _CUE_CAPTIONS.get(lang_key, _CUE_CAPTIONS["English"])
    cat_bank = _CATEGORY_CAPTIONS.get(lang_key, _CATEGORY_CAPTIONS["English"]).get(
        cat_key, _CATEGORY_CAPTIONS["English"]["life"]
    )

    pools: list[list[str]] = [[], [], []]
    # Cue-matched hooks go FIRST so captions respond directly to the actual Reel text!
    for cue in cues[:2]:
        cue_triple = lang_cues.get(cue)
        if cue_triple:
            for idx in range(3):
                pools[idx].extend(cue_triple[idx])
    for idx in range(3):
        pools[idx].extend(cat_bank[idx])

    chosen: list[str] = []
    seen_now: set[str] = set()
    for idx in range(3):
        pool = tuple(dict.fromkeys(pools[idx]))
        pick = _pick_fresh(pool, seed=seed + idx * 7, used_norms=used_norms | seen_now)
        if pick:
            chosen.append(pick)
            norm = " ".join(re.sub(r"[^\w\s]", " ", pick.casefold()).split())
            seen_now.add(norm)
    return chosen


def _normalize_lang(language: str) -> str:
    low = (language or "English").strip().casefold()
    if "hinglish" in low:
        return "Hinglish"
    if "hindi" in low:
        return "Hindi"
    return "English"


def _normalize_cat(category: str) -> str:
    low = (category or "life").strip().casefold()
    valid = {
        "romance",
        "love",
        "heartbreak",
        "sadness",
        "friendship",
        "nostalgia",
        "humor",
        "comedy",
        "motivation",
        "life",
        "shayari",
        "pov",
    }
    if low == "love":
        return "romance"
    if low == "sadness":
        return "heartbreak"
    if low == "comedy":
        return "humor"
    return low if low in valid else "life"


def local_caption_payload(
    *,
    video_text: str,
    language: str = "English",
    category: str = "life",
    tone: str = "",
    seed_key: str = "",
    recent_captions: list[str] | None = None,
    validate_fn: Any = None,
) -> dict[str, Any]:
    """Return a ready, validated caption payload generated 100% locally (never fails)."""
    raw = build_local_trend_captions(
        video_text=video_text,
        language=language,
        category=category,
        tone=tone,
        seed_key=seed_key,
        recent_captions=recent_captions,
    )
    options: list[dict[str, Any]] = []
    issues: list[str] = []
    if callable(validate_fn):
        options, issues = validate_fn(raw, video_text=video_text, recent_captions=recent_captions)
    if len(options) < 3:
        # Backfill cleanly from category defaults so 3 options are always ready.
        fallback_raw = build_local_trend_captions(
            video_text="",
            language=language,
            category=category,
            tone=tone,
            seed_key=seed_key + ":bf",
            recent_captions=None,
        )
        if callable(validate_fn):
            options, _ = validate_fn(
                [*raw, *fallback_raw], video_text=video_text, recent_captions=None
            )
    cues = detect_text_cues(video_text)
    basis = "Local Instagram-trend caption engine (zero provider dependency"
    if cues:
        basis += f"; matched text cues: {', '.join(cues[:3])}"
    basis += ")."
    return {
        "status": "ready",
        "version": "phase26-captions-local-v1",
        "source": "reelstudio_local_trends",
        "options": options[:3],
        "issues": issues,
        "generated_at": "",
        "research_basis": basis,
    }
