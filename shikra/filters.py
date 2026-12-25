"""What kind of job is this: the role, the level, where it is, and what it insists on.

Rules, not a model, so every answer can quote the words it came from.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .textutil import big_first, plain

# ------------------------------------------------------------------ role
ROLES: dict[str, re.Pattern[str]] = {
    name: re.compile("|".join(patterns), re.I)
    for name, patterns in {
        "Security": [
            r"\bcyber", r"\bsecurity\b", r"\bsoc\b", r"\binfosec\b", r"\bappsec\b", r"penetration test", r"\bpentest", r"vulnerabilit", r"\bthreat\b", r"malware",
            r"forensic", r"incident response", r"red team", r"blue team", r"detection engineer", r"\bsiem\b", r"cryptograph", r"\bgrc\b", r"\bvapt\b", r"\bdevsecops\b",
        ],
        "AI / ML": [
            r"\bai\b", r"\bai/ml\b", r"artificial intelligence", r"machine learning", r"\bml\b", r"\bmle\b", r"\bllm", r"\bgen ?ai\b", r"generative", r"deep learning", r"\bnlp\b",
            r"computer vision", r"applied scientist", r"research (?:engineer|scientist|intern)", r"prompt engineer", r"\bmlops\b", r"\bagentic\b", r"perception engineer",
        ],
        "Data": [r"\bdata\b", r"\banalytics\b", r"business intelligence", r"\bbi\b", r"\betl\b", r"product analyst", r"decision scien"],
        "DevOps / Cloud": [
            r"\bdev ?ops\b", r"\bsre\b", r"site reliability", r"\bcloud\b", r"platform engineer", r"infrastructure", r"release engineer", r"build engineer", r"systems? engineer\b",
            r"kubernetes", r"\baws\b", r"\bazure\b", r"\bgcp\b", r"linux", r"production engineer",
        ],
        "QA / Testing": [r"\bqa\b", r"quality (?:assurance|engineer)", r"\btest(?:er|ing)?\b", r"\bsdet\b", r"automation engineer"],
        "Software": [
            r"software", r"developer", r"\bdev\b", r"programmer", r"\bsde\b", r"\bswe\b", r"\bmts\b", r"member of (?:the )?technical staff", r"back[\s-]?end", r"front[\s-]?end",
            r"full[\s-]?stack", r"\bweb\b", r"\bmobile\b", r"android", r"\bios\b", r"\bpython\b", r"\bjava\b", r"\breact", r"\bnode", r"golang", r"\.net\b", r"flutter",
            r"product engineer", r"forward deployed", r"\bapi engineer", r"integration engineer", r"engineer(?:ing)? intern", r"technology intern", r"\bcoding\b", r"graduate engineer",
            r"associate engineer", r"engineer trainee", r"technical (?:intern|trainee)", r"\bgame (?:dev|engineer|programmer)", r"\bui/?ux\b", r"computer science", r"application engineer",
            r"\bit (?:intern|trainee|analyst)", r"technology analyst", r"firmware", r"embedded",
        ],
    }.items()
}

NOT_THIS = re.compile(
    r"\bsales\b|account (?:executive|manager|director)|business develop|\bbdr?\b|\bbde\b|recruit|talent acq|human resources|\bhr\b|marketing|copywrit|content writ|"
    r"accountant|accounting|\baudit(?!.*(?:security|\bit\b))|\btax\b|\blegal\b|counsel|paralegal|procurement|logistics|warehouse|\bdriver\b|nurs(?:e|ing)|clinical|physician|dental|"
    r"pharmac|teacher|tutor|lecturer|faculty|mechanical|\bcivil\b|electrical|electronics engineer|hvac|structural|chemical|piping|instrumentation|mining|petroleum|"
    r"field (?:service|engineer|technician)|site engineer|maintenance|production (?:operator|supervisor|technician|support)|quality (?:inspector|control)|manufactur|weld|\bcad\b|"
    r"facilit(?:y|ies)|receptionist|customer (?:service|support|success|care)|support (?:agent|associate|specialist|executive|engineer|analyst|technician)|technical support|help ?desk|service desk|"
    r"desktop support|\bit support|data entry|annotat|transcri|\brater\b|translat|linguist|product manag|program manag|project manag|product owner|scrum master|business analyst|"
    r"(?:security|loss prevention) (?:guard|supervisor|manager|escort|officer)|physical security|social security|\bvlsi\b|\brtl\b|\basic\b|physical design|analog|\bpcb\b|\brf\b|design verification|hardware|"
    r"silicon|semiconductor|data cent(?:er|re) (?:technician|operations|facilit)|graphic design|interior|fashion|video edit|voice|telecall|insurance|underwrit|claims|actuar|loan|credit|collections|"
    r"administrative|office admin|executive assistant|supply chain(?! security)|geolog|agricultur|architectur(?:e|al) (?:intern|design)|\bbim\b|automotive technician|trainer\b|instructor|evangelist|"
    r"consultant.*(?:sap|oracle hcm)|treasury|payroll|compensation|content (?:creator|moderat)|social media|public relations|event",
    re.I,
)


def sentence(text: str, found: re.Match[str], most: int = 240) -> str:
    """The sentence a match stands in, for quoting."""
    stop = text.rfind(". ", 0, found.start())
    start = max(text.rfind("\n", 0, found.start()) + 1, stop + 2 if stop >= 0 else 0)
    if start < found.start() - most:
        start = text.find(" ", found.start() - most) + 1  # a long one is cut between two words
    ends = [at for at in (text.find("\n", found.end()), text.find(". ", found.end())) if at >= 0]
    return text[max(0, start) : min(ends) if ends else len(text)].strip(" •-*\t")[:most]


def clean_title(title: str) -> str:
    return big_first(re.sub(r"\s+", " ", re.sub(r"[_|]+", " ", title or "")).strip())


def roles(title: str) -> list[str]:
    """The kinds of tech job this title is; empty when it is none of them."""
    title = clean_title(title)
    if not title or NOT_THIS.search(title):
        return []
    found = [name for name, rule in ROLES.items() if rule.search(title)]
    if len(found) > 1 and "Software" in found:
        found.remove("Software")  # "Machine Learning Software Engineer" is an AI job first
    return found


# ------------------------------------------------------------------ level
SENIOR = re.compile(
    r"\bsenior\b|\bsr\b\.?|\blead\b|\bprincipal\b|\bstaff\b|\bmanager\b|\bmgr\b|\bdirector\b|\bhead\b|\bvp\b|vice president|\barchitect\b|\bchief\b|\bcto\b|\bexpert\b|\bmid[\s-]?(?:level|senior)\b|"
    r"\b(?:ii|iii|iv|v)\b|\b(?:engineer|developer|sde|swe|scientist|analyst|consultant|mts)\s*-?\s*[2-6]\b|\b(?:l|level\s*|grade\s*|e)[4-9]\b|\bexperienced\b|\bfounding\b|\bdeputy\b|\bspecialist\b(?!.*(?:intern|trainee))",
    re.I,
)
INTERN = re.compile(r"\bintern(?:ship)?s?\b|\bapprentice(?:ship)?\b|\bco-?op\b|\bworking student\b|\bsummer analyst\b", re.I)
FRESHER = re.compile(
    r"\bfreshers?\b|\bgraduate\b|\bnew grads?\b|\bnew graduate\b|\bentry[\s-]?level\b|\bjunior\b|\bjr\b\.?|\bcampus\b|\bearly careers?\b|\btrainee\b|\buniversity\b|\bGET\b|"
    r"\b(?:sde|swe|engineer|developer|analyst|scientist|mts)\s*-?\s*(?:1|i)\b|\bassociate (?:software|engineer|developer|data|security|cloud|devops|analyst|consultant|system|application|ai|ml|technical|product engineer|quality|test|programmer|technology)",
    re.I,
)

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
YEARS = re.compile(
    r"(?<![\d.$₹])(?P<a>\d{1,2}|" + "|".join(NUM) + r")(?:\.\d+)?\s*(?:\(\d+\)\s*)?(?P<plus>\+|plus)?\s*(?:(?:-|–|—|to)\s*(?P<b>\d{1,2})(?:\.\d+)?\s*\+?)?\s*(?:years?|yrs?)\b\.?'?",
    re.I,
)
ABOUT_COMPANY = re.compile(
    r"\bour (?:company|team|clients?|history|journey)\b|\bwe(?:'ve| have| are| were)\b|founded|established|anniversary|for (?:over|more than|nearly)|over the (?:last|past|next)|in business|heritage|legacy|"
    r"bond|agreement|contract|duration|tenure of|stipend|per year|years? old|18 years|vesting|warranty|track record of (?:our|the)|(?:last|past|next) \w+ years",
    re.I,
)
EXPERIENCE = re.compile(r"experien|\bexp\b|hands[- ]on|professional|industry|working (?:with|in|on|as)|background|\bin (?:software|development|a|an|the|java|python|data|security|cyber|cloud|web)|as an? ", re.I)
OPTIONAL = re.compile(r"\b(?:preferred|nice to have|good to have|a plus|bonus|desirable|desired|ideally|advantage)\b", re.I)


@dataclass
class Level:
    name: str  # Intern | Fresher | Junior | Not stated | Senior
    min_years: int | None = None
    quote: str = ""


def years_needed(text: str) -> tuple[int | None, str]:
    """The most years any requirement asks for, and its own words. Lines on the company's age, bonds and stipends are not requirements."""
    best, quote = None, ""
    for line in (text or "").split("\n"):
        if len(line) > 900:
            pieces = re.split(r"(?<=[.;])\s+", line)
        else:
            pieces = [line]
        for piece in pieces:
            if ABOUT_COMPANY.search(piece) or OPTIONAL.search(piece):
                continue
            for match in YEARS.finditer(piece):
                around = piece[max(0, match.start() - 60) : match.end() + 90]
                if not EXPERIENCE.search(around):
                    continue
                raw = match.group("a").lower()
                low = NUM.get(raw) or (int(raw) if raw.isdigit() else 0)
                if low > 20:
                    continue
                if best is None or low > best:
                    best, quote = low, piece.strip(" •-*")[:220]
    return best, quote


def level(title: str, text: str) -> Level:
    title = clean_title(title)
    in_title = YEARS.search(title)
    years, quote = years_needed(text)
    if in_title:
        raw = in_title.group("a").lower()
        years, quote = NUM.get(raw) or int(raw), title
    if INTERN.search(title):
        return Level("Intern", years if in_title else None, quote if in_title else "")
    if SENIOR.search(title):
        return Level("Senior", years, quote or title)
    if FRESHER.search(title):
        return Level("Fresher", years, quote)
    if years is None:
        # Some posts say it only in the text.
        said = re.search(r"\b(?:freshers?|recent graduates?|new graduates?|entry[- ]level|no (?:prior )?experience (?:is )?(?:required|needed))\b", text or "", re.I)
        return Level("Fresher", 0, sentence(text, said)) if said else Level("Not stated")
    if years == 0:
        return Level("Fresher", 0, quote)
    return Level("Junior" if years <= 2 else "Senior", years, quote)


# ------------------------------------------------------------------ graduation batch
_YEARS_LIST = r"(20[2-3]\d(?:\s*(?:,|/|&|and|or|-|–|to|\s)\s*(?:20)?[2-3]\d\b)*)"
BATCH = [
    re.compile(r"(?:batch(?:es)?|class|cohort)\s*(?:of|:|-|–)?\s*" + _YEARS_LIST, re.I),
    re.compile(r"(?:graduat(?:ing|ion|ed|e)|pass(?:ed|ing)?[\s-]?outs?|passouts?|completing|complete your degree)[^.\n\d]{0,60}?" + _YEARS_LIST, re.I),
    re.compile(_YEARS_LIST + r"\s*(?:batch|pass(?:ed|ing)?[\s-]?outs?|passouts?|graduates?\b|grads?\b|graduating)", re.I),
]


def batches(text: str) -> tuple[list[int], str]:
    """The graduation years a post asks for: '2025/26 batch', 'graduating between Dec 2026 and June 2027'."""
    found: set[int] = set()
    quote = ""
    for line in re.split(r"\n|(?<=[.;])\s+", text or ""):
        hit = False
        for rule in BATCH:
            for match in rule.finditer(line):
                spelled = [int(y) if len(y) == 4 else 2000 + int(y) for y in re.findall(r"20[2-3]\d|\b[2-3]\d\b", match.group(1))]
                span = re.search(r"(20[2-3]\d)\s*(?:-|–|to)\s*((?:20)?[2-3]\d)\b", match.group(1))
                if span:
                    end = int(span.group(2)) if len(span.group(2)) == 4 else 2000 + int(span.group(2))
                    if 0 <= end - int(span.group(1)) <= 6:
                        spelled += range(int(span.group(1)), end + 1)
                found.update(spelled)
                hit = hit or bool(spelled)
        # "graduating between December 2026 and June 2027": both ends count, and every year between.
        if hit:
            every = [int(y) for y in re.findall(r"\b20[2-3]\d\b", line)]
            if len(every) >= 2 and re.search(r"between|from|through|and|to\b|–|-", line) and max(every) - min(every) <= 4 and re.search(r"graduat|batch|pass", line, re.I):
                found.update(range(min(every), max(every) + 1))
            quote = quote or line.strip(" •-*")[:220]
    return sorted(found), quote


# ------------------------------------------------------------------ things a post insists on
@dataclass
class Demand:
    kind: str
    quote: str
    hard: bool = False


DEMANDS: list[tuple[str, bool, re.Pattern[str]]] = [
    ("clearance", True, re.compile(r"\b(?:active|current|existing|obtain|hold|require[sd]?)\b[^.\n]{0,40}\b(?:security clearance|TS/SCI|top secret|secret clearance)\b", re.I)),
    ("citizen", True, re.compile(r"\b(?:must be (?:a |an )?(?:u\.?s\.?|united states|eu|uk|british|canadian|australian) (?:citizen|person|national)|(?:u\.?s\.?|united states) citizenship (?:is )?(?:required|needed|necessary))\b", re.I)),
    ("sponsorship", False, re.compile(r"\b(?:not (?:able to |currently )?(?:provide|offer|sponsor)|unable to (?:provide|offer|sponsor)|no|without)\b[^.\n]{0,40}\b(?:visa )?sponsorship\b", re.I)),
    ("phd", True, re.compile(r"\b(?:only open to|open only to|currently enrolled in a|must be a)\b[^.\n]{0,40}\bph\.?d\.?\b(?![^.\n]{0,30}\b(?:or|bachelor|master)\b)", re.I)),
    ("phd", True, re.compile(r"\b(?:ph\.?d\.?|doctorate)\b(?![^.\n]*\b(?:or|preferred|plus|bachelor|master|b\.?tech|bs|ms)\b)[^.\n]{0,60}\b(?:required|candidate|student|degree|in)\b", re.I)),
    ("bond", False, re.compile(r"\b(?:service|employment|training|sign an?)\s+(?:bond|agreement of \d)\b|\bbond\b[^.\n]{0,40}(?:years?|months?|lakhs?|₹|rs\.?)", re.I)),
    ("unpaid", False, re.compile(r"\b(?:unpaid|no stipend|without (?:pay|stipend)|non-paid)\b", re.I)),
    ("immediate", False, re.compile(r"\bimmediate(?:ly)? (?:join|available|start)\w*\b", re.I)),
    ("women_only", False, re.compile(r"\b(?:women(?:'s)? only|only (?:for )?(?:women|female)|female candidates only|returnship)\b", re.I)),
]


def demands(text: str) -> list[Demand]:
    out: list[Demand] = []
    for kind, hard, rule in DEMANDS:
        found = rule.search(text or "")
        if found and not any(d.kind == kind for d in out):
            out.append(Demand(kind, sentence(text, found), hard))
    return out


# ------------------------------------------------------------------ place
PLACES: dict[str, dict[str, object]] = {
    "India": {
        "codes": ("IN", "IND", "INDIA"),
        "names": (
            r"\bindia\b|bengaluru|bangalore|hyderabad|\bpune\b|chennai|\bmumbai\b|\bdelhi\b|\bncr\b|gurgaon|gurugram|\bnoida\b|kolkata|ahmedabad|kochi|cochin|jaipur|chandigarh|mohali|indore|"
            r"coimbatore|trivandrum|thiruvananthapuram|mysore|mysuru|vadodara|nagpur|bhubaneswar|visakhapatnam|vizag|lucknow|mangalore|mangaluru|\bsurat\b|karnataka|maharashtra|telangana|"
            r"tamil nadu|haryana|uttar pradesh|kerala|gujarat|rajasthan|west bengal|andhra pradesh|faridabad|ghaziabad|bhopal|dehradun|\bthane\b|\bhosur\b|tirupati"
        ),
    }
}
REMOTE = re.compile(r"\bremote\b|anywhere|work from home|\bwfh\b|distributed|virtual", re.I)
OPEN_TO_ALL = re.compile(r"worldwide|\bworld\b|global(?:ly)?|\bapac\b|\basia\b|asia[- ]pacific|any ?where|international", re.I)
FILLER = re.compile(r"\b(?:only|in|the|based|first|friendly|position|job|ok|of|and|or|fully|hybrid|office|flexible|location|locations|work|from|home|wfh|full|time|any)\b|[^a-z]+", re.I)


def country_rule(country: str) -> tuple[tuple[str, ...], re.Pattern[str]]:
    known = PLACES.get(country)
    if known:
        return known["codes"], re.compile(str(known["names"]), re.I)  # type: ignore[return-value]
    return (country.upper(),), re.compile(r"\b" + re.escape(country) + r"\b", re.I)


def region(location: str, code: str | None, remote: bool | None, extra: str = "", country: str = "India") -> str | None:
    """'India', 'Remote', or None when someone in India cannot take it.

    Remote counts only when it is open to the world or to Asia, or names no place at all: "Remote - US" is not open to you.
    """
    codes, names = country_rule(country)
    if (code or "").strip().upper() in codes or names.search(location or "") or names.search(extra or ""):
        return country
    if (code or "").strip():
        return "Remote" if OPEN_TO_ALL.search(location or "") else None
    if not (remote or REMOTE.search(location or "") or OPEN_TO_ALL.search(location or "")):
        return None
    for scope in (location, extra):
        rest = FILLER.sub(" ", REMOTE.sub(" ", scope or "")).strip()
        if rest:
            return "Remote" if OPEN_TO_ALL.search(scope) else None
    return "Remote"


# Where a remote job really is. "Remote" with nothing after it is most often "remote inside the employer's country".
_PLACE = (
    r"(?P<place>North America|South America|Latin America|LATAM|United States(?: of America)?|U\.\s?S\.(?:\s?A\.?)?|USA|US|United Kingdom|U\.K\.|UK|England|Scotland|Ireland|Canada|Mexico|Brazil|Argentina|Colombia|"
    r"European Union|Europe|EU|EEA|EMEA|Germany|France|Spain|Portugal|Italy|Netherlands|Belgium|Switzerland|Austria|Poland|Romania|Bulgaria|Hungary|Czech(?:ia| Republic)|Ukraine|Serbia|Greece|Sweden|Norway|"
    r"Denmark|Finland|Estonia|Lithuania|Latvia|Turkey|Israel|UAE|Dubai|Saudi Arabia|Egypt|Nigeria|Kenya|South Africa|Australia|New Zealand|Singapore|Malaysia|Philippines|Indonesia|Vietnam|Thailand|Japan|"
    r"South Korea|Taiwan|China|Hong Kong|Pakistan|Bangladesh|Sri Lanka|California|Texas|New York|Florida|London|Berlin|Paris|Toronto|San Francisco|Bay Area|Seattle|Boston|Chicago|Austin)"
)
ELSEWHERE = [
    re.compile(r"\b(?:candidates?|applicants?|you|employees|position|role|job|work|intern(?:ship)?s?)\b[^.\n]{0,80}\b(?:resid(?:e|ing)|located|based|liv(?:e|ing)|perform(?:ed)?)\b[^.\n]{0,50}?\b(?:in|within|from)\s+(?:the\s+|either\s+)?" + _PLACE + r"\b", re.I),
    re.compile(r"\bremote(?:ly)?\b\s*(?:only\s*)?(?:,\s*)?(?:in|within|from|\(|-|–|—|/)\s*(?:the\s+)?" + _PLACE + r"\b", re.I),
    re.compile(r"\b(?:authori[sz]ed|eligible|eligibility|right|permitted|authori[sz]ation|entitled)\s+to\s+work\s+(?:\w+\s+){0,4}?(?:in|for any employer in)\s+(?:the\s+)?" + _PLACE + r"\b", re.I),
    re.compile(r"\b" + _PLACE + r"\s+(?:citizenship|citizens?\s+only|residents?\s+only|work\s+authori[sz]ation|(?:-\s*)?based\s+(?:candidates|applicants|only|work location))\b", re.I),
    re.compile(r"\b(?:open|available)\s+(?:only\s+)?to\s+(?:[\w-]+\s+){0,3}?(?:in|from)\s+(?:the\s+)?" + _PLACE + r"\b", re.I),
    re.compile(r"\bresidents\s+of\s+(?:the\s+)?" + _PLACE + r"\b[^.\n]{0,25}\bonly\b", re.I),
    re.compile(r"\bwithout\s+(?:visa\s+)?sponsorship\s+in\s+(?:the\s+)?" + _PLACE + r"\b", re.I),
]
HEADQUARTERS = re.compile(r"^\s*Headquarters:\s*(.*\bremote\b.*|.*\bUS\b.*)$", re.I | re.M)
OFFICE_DAYS = re.compile(r"\b(?:\d\+?|two|three|four|five)\s+(?:or more\s+)?days\s+(?:a|per|each)\s+week\s+(?:\w+\s+){0,3}?(?:in|at|from)\s+(?:the|our|an?)\s+(?:[\w-]+\s+){0,2}office", re.I)
OPEN_WIDE = re.compile(
    r"\b(?:(?:every|any|all)\s+time\s?zones?|(?:work|hire|based|located|live|remote(?:ly)?)\s+(?:from\s+)?(?:anywhere|worldwide|globally|(?:in|from)\s+any\s+country)|anywhere in the world|remote,? worldwide|worldwide remote)\b", re.I)
AMERICAN = re.compile(r"(?:\b401\s?\(?k\)?|\bE-Verify\b|\bW-?2\b|\bFLSA\b|\bOFCCP\b|Pay Transparency|\bUS[- ]based employees\b|\bprotected veteran)", re.I)
SEASONED = re.compile(
    r"\b(?:(?:extensive|deep|significant|substantial|proven|solid|considerable|strong)\s+(?:professional\s+|hands-on\s+|production\s+|industry\s+|practical\s+|relevant\s+|prior\s+|work\s+)*experience|"
    r"(?:proven|strong|demonstrated)\s+track\s+record|seasoned|you(?:'ve| have)\s+(?:built|run|operated|scaled|shipped|owned)\b[^.\n]{0,60}\b(?:production|scale))\b", re.I)


def remote_from(text: str, country: str = "India") -> tuple[str, str]:
    """Whether a remote job is open to you: ('open' | 'elsewhere' | 'unsure' | 'unsaid', the words that say so)."""
    names = country_rule(country)[1]
    here = [line.strip() for line in re.split(r"\n|(?<=[.;])\s+", text or "") if names.search(line) or re.search(r"\b(?:APAC|Asia[- ]Pacific)\b", line)]
    said_here = next((x for x in here if re.search(r"remote|based|located|location|hire|hiring|office|role|position|candidates?|time ?zone|open|work from", x, re.I)), "")
    if said_here:
        return "open", said_here[:240]
    top = HEADQUARTERS.search(text or "")
    if top and FILLER.sub(" ", REMOTE.sub(" ", OPEN_TO_ALL.sub(" ", top.group(1)))).strip():
        return "elsewhere", top.group(0).strip()[:240]
    office = OFFICE_DAYS.search(text or "")
    if office:
        return "elsewhere", sentence(text, office)
    for rule in ELSEWHERE:
        for found in rule.finditer(text or ""):
            line = text[text.rfind("\n", 0, found.start()) + 1 : (text.find("\n", found.end()) + 1 or len(text) + 1) - 1]
            said = next((s for s in re.split(r"(?<=[.;])\s+", line) if found.group(0)[:40] in s), line).strip(" •-*")
            if re.search(r"\b(?:we are|we're|our (?:company|team|offices?|clients?|headquarters)|company|headquartered|founded)\b[^.]{0,30}\b(?:based|located)\b", said, re.I):
                continue  # where the employer is, not where you must be
            return "elsewhere", said[:240]
    wide = OPEN_WIDE.search(text or "")
    if wide:
        return "open", sentence(text, wide)
    american = AMERICAN.search(text or "")
    if american:
        return "unsure", sentence(text, american)
    return "unsaid", ""


# ------------------------------------------------------------------ the parts of a description
HEADINGS: list[tuple[str, re.Pattern[str]]] = [
    ("nice", re.compile(r"nice[ -]to[ -]have|good[ -]to[ -]have|preferred|bonus|desirable|desired|additional (?:skills|qualifications)|brownie|extra credit|would be (?:a )?plus|\bplus(?:es)?\b|even better|stand out|added advantage", re.I)),
    ("about", re.compile(r"about (?:us|the company|the team|our)|who we are|our (?:mission|culture|values|story|benefits)|benefits|perks|what we offer|we offer|why (?:join|work|us|you)|equal (?:opportunity|employment)|compensation|"
                         r"diversity|life at|disclaimer|privacy|how to apply|hiring process|interview process|recruitment fraud|accommodation|what'?s in it for you|salary|stipend", re.I)),
    ("must", re.compile(r"requirement|qualification|must[ -]have|what (?:you(?:'ll| will)? (?:need|bring|have)|we(?:'re| are)? look|we need|we expect)|who you are|you (?:have|bring|are|should|must)|skills|eligib|"
                        r"what makes you|ideal candidate|your (?:profile|background|experience|skills)|experience|education|tech(?:nology|nical)? stack|looking for|tools|to be successful|about you|competenc", re.I)),
    ("duty", re.compile(r"responsibilit|what you(?:'ll| will)? (?:do|be doing|work on|own|learn)|the role|about the (?:role|job|position|opportunity|internship)|role (?:overview|summary|description)|job (?:description|summary|purpose|overview)|"
                        r"your (?:role|mission|impact|day)|day[- ]to[- ]day|duties|key (?:tasks|areas|activities)|you will|in this role|position (?:summary|overview)|overview|scope of work", re.I)),
]


@dataclass
class Parts:
    must: str = ""
    nice: str = ""
    duty: str = ""
    about: str = ""
    lead: str = ""  # what comes before the first heading
    found: bool = field(default=False)


def is_heading(line: str) -> str | None:
    bare = line.strip(" •*#:-–—\t")
    if not bare or len(bare) > 80 or line.strip().startswith("•") or bare.endswith((".", ",", ";")):
        return None
    if len(bare.split()) > 9:
        return None
    for name, rule in HEADINGS:
        if rule.search(bare):
            return name
    # A short line of its own ending in a colon opens a part we do not know: it still ends the one before.
    return "duty" if line.strip().endswith(":") else None


def split(text: str) -> Parts:
    """A description cut at its headings, so that a must is told from a nice-to-have and from talk about the company."""
    out: dict[str, list[str]] = {"must": [], "nice": [], "duty": [], "about": [], "lead": []}
    now, found = "lead", False
    for line in (text or "").split("\n"):
        heading = is_heading(line)
        if heading:
            now, found = heading, True
            continue
        # "Preferred: AWS" inside the must list is a nice-to-have on its own.
        inline = now == "must" and OPTIONAL.search(line)
        out["nice" if inline else now].append(line)
    return Parts(**{k: "\n".join(v).strip() for k, v in out.items()}, found=found)


def this_year() -> int:
    return date.today().year


def same_words(a: str, b: str) -> bool:
    return plain(a).split() == plain(b).split()
