"""Transparent, rule-based filter. Every rejection has a named reason that is published on the /how/ page."""
import re

# name, url, kind. "good" = an outlet that exists to report good news; "general" = needs positive signals too.
SOURCES = [
    ("Good News Network", "https://www.goodnewsnetwork.org/feed/", "good", "https://www.goodnewsnetwork.org/"),
    ("Good Good Good", "https://www.goodgoodgood.co/articles/rss.xml", "good", "https://www.goodgoodgood.co/"),
    ("Reasons to be Cheerful", "https://reasonstobecheerful.world/feed/", "good", "https://reasonstobecheerful.world/"),
    ("The Optimist Daily", "https://www.optimistdaily.com/feed/", "good", "https://www.optimistdaily.com/"),
    ("Nice News", "https://nicenews.com/feed/", "general", "https://nicenews.com/"),
    ("Squirrel News", "https://squirrel-news.net/feed/", "good", "https://squirrel-news.net/"),
    ("Upworthy", "https://www.upworthy.com/feeds/feed.rss", "general", "https://www.upworthy.com/"),
    ("The Better India", "https://thebetterindia.com/feed/", "general", "https://thebetterindia.com/"),
    ("ScienceDaily", "https://www.sciencedaily.com/rss/top.xml", "general", "https://www.sciencedaily.com/"),
    ("NASA", "https://www.nasa.gov/news-release/feed/", "general", "https://www.nasa.gov/"),
    ("YES! Magazine", "https://www.yesmagazine.org/feed", "general", "https://www.yesmagazine.org/"),
]

HARM = (r"kill(?:s|ed|ing)?|dead|deaths?|dies|died|dying|war|wars|attack(?:s|ed)?|shooting|shot|murder\w*|abuse\w*|assault\w*|crisis|collapse\w*|"
        r"lawsuit|sues?|sued|scam\w*|fraud\w*|terror\w*|bomb\w*|massacre|outbreak|pandemic|recession|layoffs?|arrest\w*|charged|convicted|"
        r"disasters?|tragedy|tragic|victims?|suicide|rape|genocide|famine|weapons?|missiles?|hostages?|crash\w*|fatal\w*|toxic|threat\w*|"
        r"violence|violent|injur\w*|cancer deaths|overdose\w*|poaching|extinction|devastat\w*|horrif\w*")
# A headline that reports harm going DOWN, or someone being saved from it, is good news.
PROGRESS = re.compile(r"\b(cut(?:s|ting)?|reduc\w+|fall(?:s|ing)?|fell|drop(?:s|ped)?|halv\w+|prevent\w*|end(?:s|ed|ing)?|eliminat\w+|save[sd]?|saving|"
                      r"rescu\w+|free[sd]?|beat(?:s|ing)?|surviv\w+|recover\w*|overcom\w+|reviv\w+|return\w*|restor\w+|without|free of|cure\w*|protect\w*|"
                      r"reclaim\w*|help\w*|lived|lives|alive|again|thanks|inspir\w+|build\w*|wins?|won|award\w*|hope\w*|heal\w*)\b", re.I)
HARM_RE = re.compile(r"\b(" + HARM + r")\b", re.I)
RESCUE_PHRASE = re.compile(r"\b(heart attack|shark attack survivor|death[- ]defying|after near[- ]death)\b", re.I)

# Words that carry good news. Deliberately without "discover" or "record": both are common in neutral or bad headlines.
POSITIVE = re.compile(r"\b(save[sd]?|saving|rescu\w+|reunit\w+|volunteer\w*|donat\w+|kindness|breakthrough|cure[sd]?|restor\w+|recover\w*|comeback|"
                      r"first[- ]ever|record[- ](?:low|high)|protect\w*|return\w*|rewild\w*|thriv\w+|wins?|won|celebrat\w+|help\w*|gift\w*|hero\w*|"
                      r"community|together|heal\w*|clean|solar|renewable|rebound\w*|joy\w*|hope\w*|inspir\w+|generos\w+|improv\w+|success\w*|achiev\w+|"
                      r"empower\w*|adopt\w*|reviv\w+|solution\w*|conserv\w+|free|easier|affordable)\b", re.I)

JUNK = [
    ("horoscope, quiz or daily filler", re.compile(r"\b(horoscope|quiz|quote of the day|inspiring quote|this day in history|today in history|good news in history|crossword|apod|wordle)\b", re.I)),
    ("advertising, shopping or sponsored", re.compile(r"\b(sponsored|advertorial|gift guide|black friday|cyber monday|deals?\b|discount|coupon|best \w+ to buy|shop now)\b", re.I)),
    ("listicle or engagement bait", re.compile(r"(^\s*\d{1,3}\+? (?:[\w'’-]+ ){0,3}(things|ways|tips|reasons|times|photos|pictures|movies|films|books|shows|songs|gifts|recipes|quotes|ideas|products|places|of the)\b|"
                                              r"\bhere are \d+\b|you won'?t believe|what happened next|jaw[- ]dropping|shocking|goes viral|viral video|!!)", re.I)),
    ("reading list, series teaser or gift guide", re.compile(r"(what we'?re reading|^\s*introducing\b|\bgifts to\b)", re.I)),
    ("promotion, podcast or newsletter", re.compile(r"\b(webinar|podcast|newsletter|subscribe|announces? (a )?partnership|unveils|raises \$\d|series [a-d] (funding|round))\b", re.I)),
    ("politics", re.compile(r"\b(election|ballot|voters?|trump|biden|democrats?|republicans?|congress|senate|parliament|partisan|progressive|conservative|campaign trail|president[- ]elect|white house|mayoral)\b", re.I)),
]

CATEGORIES = [
    ("Animals", re.compile(r"\b(dog|puppy|cat|kitten|horse|whale|dolphin|turtle|bird|owl|elephant|tiger|lion|panda|bear|wolf|otter|seal|animal\w*|wildlife|species|pet)\b", re.I)),
    ("Nature", re.compile(r"\b(forest|ocean|river|reef|coral|tree\w*|climate|solar|wind|renewable|emissions?|rewild\w*|conserv\w+|nature|environment\w*|plants?|garden\w*|water|soil|energy)\b", re.I)),
    ("Health", re.compile(r"\b(health\w*|cancer|disease|vaccin\w+|treatment|therapy|patient\w*|doctor\w*|hospital|medical|mental|sleep|brain|heart|diabetes|alzheimer\w*)\b", re.I)),
    ("Science", re.compile(r"\b(scien\w+|research\w*|study|discover\w*|physicists?|astronom\w+|space|nasa|telescope|moon|mars|quantum|fossil|engineer\w*|technology|ai)\b", re.I)),
    ("Kindness", re.compile(r"\b(kind\w*|donat\w+|volunteer\w*|strangers?|gift\w*|help\w*|rescu\w+|hero\w*|generos\w+|reunit\w+|fundrais\w+|neighbo\w+)\b", re.I)),
]


def reason_to_reject(title, excerpt, kind):
    """None if the story passes; otherwise a short human reason."""
    head = title or ""
    for reason, rx in JUNK:
        if rx.search(head) or (reason == "politics" and rx.search(excerpt or "")):
            return reason
    letters = [c for c in head if c.isalpha()]
    if len(letters) > 12 and sum(c.isupper() for c in letters) / len(letters) > 0.6:
        return "shouting headline"
    cleaned = RESCUE_PHRASE.sub("", head)
    if HARM_RE.search(cleaned) and not PROGRESS.search(cleaned):
        return "harm in the headline with no sign of progress or rescue"
    if len(HARM_RE.findall(excerpt or "")) >= 3 and not PROGRESS.search(head):
        return "the summary is mostly about harm"
    if kind == "general" and not POSITIVE.search(head):
        return "general outlet and the headline shows no good-news signal"
    return None


def strength(title, excerpt):
    """How clearly a story is good news: distinct positive words, headline counted twice."""
    return 2 * len({m.lower() for m in POSITIVE.findall(title or "")}) + len({m.lower() for m in POSITIVE.findall(excerpt or "")})


def signals(title, excerpt):
    found = []
    for m in POSITIVE.finditer((title or "") + " " + (excerpt or "")):
        w = m.group(0).lower()
        if w not in found:
            found.append(w)
    return found[:5]


def category(title, excerpt):
    for name, rx in CATEGORIES:
        if rx.search(title or ""):
            return name
    for name, rx in CATEGORIES:
        if rx.search(excerpt or ""):
            return name
    return "People"


# Country named in a headline or summary. Ambiguous words (Turkey the bird, Jordan and Chad the names) are left out on purpose.
PLACES = {
    "United States": r"U\.S\.|US|USA|America[ns]*|Alabama|Alaska|Arizona|Arkansas|California\w*|Colorado|Connecticut|Florida|Georgia|Hawaii\w*|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York\w*|North Carolina|Ohio|Oklahoma|Oregon|Pennsylvania|Tennessee|Texas|Texan|Utah|Vermont|Virginia|Washington|Wisconsin|Wyoming|Boston|Chicago|Seattle|Orlando",
    "United Kingdom": r"UK|U\.K\.|Britain|British|England|Englishman|Scotland|Scottish|Wales|Welsh|London",
    "India": r"India[ns]*|Mumbai|Delhi|Kerala|Goan?|Rajasthan\w*|Maharashtra|Hyderabad|Nagaland|Kashmir|Assam|Bihar|Gujarat|Bengaluru|Himalayan?",
    "Brazil": r"Brazil\w*|Rio", "Colombia": r"Colombia\w*|Bogot\w+", "Mexico": r"Mexic\w+|Baja", "Canada": r"Canad\w+|Toronto",
    "Peru": r"Peru\w*", "Venezuela": r"Venezuela\w*|Orinoco", "Argentina": r"Argentin\w+", "Chile": r"Chile\w*", "Ecuador": r"Ecuador\w*",
    "France": r"France|French|Paris", "Germany": r"German\w*|Berlin", "Italy": r"Ital(?:y|ian)\w*|Rome", "Spain": r"Spain|Spanish|Madrid",
    "Netherlands": r"Netherlands|Dutch|Amsterdam", "Czechia": r"Czech\w*|Prague", "Poland": r"Poland|Warsaw", "Denmark": r"Denmark|Danish|Copenhagen",
    "Norway": r"Norw\w+", "Sweden": r"Swed\w+", "Finland": r"Finland|Finnish", "Ireland": r"Ireland", "Portugal": r"Portug\w+",
    "Greece": r"Gree(?:ce|k)", "Ukraine": r"Ukrain\w+", "Switzerland": r"Swi(?:ss|tzerland)", "Austria": r"Austria\w*|Vienna",
    "China": r"Chin(?:a|ese)", "Japan": r"Japan\w*|Tokyo", "South Korea": r"South Korea\w*|Seoul", "Bangladesh": r"Bangladesh\w*", "Pakistan": r"Pakistan\w*|Islamabad",
    "Sri Lanka": r"Sri Lanka\w*", "Nepal": r"Nepal\w*", "Thailand": r"Thai(?:land)?", "Vietnam": r"Vietnam\w*", "Indonesia": r"Indonesia\w*|Bali", "Philippines": r"Philippin\w+|Filipino",
    "Australia": r"Australia\w*|Brisbane|Sydney|Melbourne", "New Zealand": r"New Zealand\w*|Maori",
    "Kenya": r"Kenya\w*", "Nigeria": r"Nigeria\w*", "South Africa": r"South Africa\w*", "Ghana": r"Ghana\w*", "Ethiopia": r"Ethiopia\w*", "Tanzania": r"Tanzania\w*",
    "Uganda": r"Uganda\w*", "Rwanda": r"Rwanda\w*", "Sierra Leone": r"Sierra Leone\w*", "Senegal": r"Senegal\w*", "Morocco": r"Morocc\w+", "Egypt": r"Egypt\w*",
    "Lebanon": r"Leban\w+", "Syria": r"Syria\w*", "Palestine": r"Palestin\w+|Gaza", "Israel": r"Israel\w*", "Iran": r"Iran(?:ian)?", "Saudi Arabia": r"Saudi",
}
PLACE_RE = [(name, re.compile(r"(?<![\w-])(?:" + rx + r")(?![\w-])")) for name, rx in PLACES.items()]


def places(title, excerpt):
    """Countries named in the headline first, otherwise in the summary (at most two)."""
    for text in (title or "", excerpt or ""):
        found = [(m.start(), name) for name, rx in PLACE_RE for m in [rx.search(text)] if m]
        if found:
            return [name for _, name in sorted(found)][:2]
    return []
