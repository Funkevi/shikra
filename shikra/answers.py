"""Answering a form's questions from facts, and saying so when there is no fact.

Every answer has a state:
  fact    from your profile, your CVs or your code: goes in as it is
  saved   you answered this question before
  draft   written for you: goes in only after you have read it
  consent a statement you must agree to yourself
  needs   nobody but you can answer it
  decline a personal question, answered with "prefer not to say"
  skip    optional, left empty
Nothing is ever made up to get past a required field.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from . import bank, config, db, filters, github, match, profile, skills, tex
from .forms import Question
from .textutil import company_id, company_key, now_iso, plain

READY = {"fact", "saved", "decline", "skip"}


@dataclass
class Answer:
    id: str
    label: str
    kind: str
    required: bool
    options: list[str]
    help: str
    part: str
    intent: str
    value: Any = ""
    state: str = "needs"
    source: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ------------------------------------------------------------------ what a question is about
INTENTS: list[tuple[str, re.Pattern[str]]] = [
    (name, re.compile(rule, re.I))
    for name, rule in [
        # follow-ups first: "If yes, ..." is about the question before it
        ("follow_up", r"^\W*(?:\(optional\)\s*)?(?:if (?:\W*(?:other|yes|no)\b|selected (?:[\x22']|other|yes|no\b)|you (?:are|were|have) (?:presently|currently|previously|a former|been convicted|related)|yes|no\b|so\b|other|applicable|you (?:answered|selected|responded|said|chose|were referred|are a (?:dual|current)|have been convicted)|referred|the above|any of the above|your (?:answer|response))|- (?:name|relationship|working)|please (?:provide|explain|describe|specify)[^.?]{0,60}(?:above|previous (?:question|answer))|please provide (?:further|additional|applicable) details|(?:esop|other) details)"),
        ("nda", r"(?:agree|sign|acknowledge|understand|accept|certify|bound)[^?]{0,200}(?:non-?disclosure|\bnda\b|confidential)|^(?:non-?disclosure|nda\b|confidentiality)"),
        ("arbitration", r"arbitration|waive[rs]?\b"),
        ("marketing", r"\b(?:sms|text messages?|texting|whatsapp|newsletter|promotional)\b|marketing (?:messages?|communications?|e-?mails?|updates?|consent)|recruit(?:ment|ing) notifications|(?:future|other) (?:job )?(?:opportunities|openings|roles)[^?]{0,60}(?:contact|consent|keep|retain)|(?:contact|keep|retain)[^?]{0,80}(?:future|other) (?:job )?(?:opportunities|openings|roles)|talent (?:pool|community|network)"),
        ("ai_recording", r"(?:notetaker|note-?taker|record(?:ed|ing)s?|transcri(?:be|pt|ption)s?|artificial intelligence|\bai\b[^?]{0,30}(?:tools?|powered))[^?]{0,200}(?:interview|hiring|consent|evaluat)|interview[^?]{0,80}(?:record|transcri)"),
        ("background_check", r"background (?:check|verification|investigation|screening)|reference checks?|drug (?:test|screen)"),
        ("truth", r"\bsignature\b|\be-?sign|sign (?:here|below)|(?:certify|attest|declare|affirm|confirm)\b[^?]{0,120}\b(?:true|accurate|complete|correct)|falsif|false (?:or misleading )?(?:information|statements?)|read the certification"),
        ("privacy", r"privacy|gdpr|personal (?:data|information)|data (?:protection|processing|consent|retention)|process(?:ing)? (?:of )?my|consent to (?:the )?(?:collection|processing)|document policy|for more information\]?$|^acknowledge?ment$|by (?:checking|ticking|submitting|clicking)"),
        ("english", r"\benglish\b"), ("write_in", r"^(?:your )?(?:preferred|communication|correspondence) language$|^preferred language (?:for|of) (?:communication|correspondence)"), ("spoken_languages", r"languages? (?:do you|can you) (?:speak|know)|spoken languages?|language skills|languages?\b[^?]{0,50}\b(?:spoken|speak)\b"),
        ("skill_rating", r"^(?:how would you|please|kindly)? ?(?:rate|describe) your\b[^?]{0,80}\b(?:ability|experience|knowledge|proficien\w+|expertise|skills?)\b|(?:rate|rating)\b[^?]{0,60}(?:out of|1 ?(?:to|-) ?(?:5|10))"),
        # who you are
        ("work_links", r"(?:links?|urls?) to (?:your |any |past |previous |relevant )*(?:work|projects?|portfolio|code)|(?:share|provide)[^?.]{0,60}(?:portfolio|github|project)[^?.]{0,60}(?:links?|examples?|url)|website or profile"),
        ("resume", r"^(?:upload |attach |your )*(?:resume|r[ée]sum[ée]|cv|curriculum)\b|resume/cv|\bupload (?:your )?(?:resume|cv)"),
        ("cover_letter", r"cover(?:ing)? letter|letter of (?:interest|motivation)"),
        ("photo", r"^(?:photo|profile (?:photo|picture)|passport size photo)"),
        ("transcript", r"transcript|mark ?sheets?|certificates?\b.*(?:upload|attach)"),
        ("other_company_name", r"(?:name used|maiden name|other names?|former name|alias)"),
        ("say_name", r"pronounce|pronunciation"), ("legal_name", r"aadhaar|aadhar|as per (?:your )?(?:pan|passport|id)\b|as on (?:your )?(?:pan|passport|id)\b"), ("preferred_name", r"preferred (?:first |last |full )?(?:name|first and last)|name you (?:go by|prefer)|nick ?name|what should we call you"),
        ("middle_name", r"middle name"), ("name_part", r"^(?:prefix|suffix|title|salutation)$"),
        ("first_name", r"^(?:legal |your |candidate )*(?:first|given) name"), ("last_name", r"^(?:legal |your |candidate )*(?:last|family|sur)\s?name|^surname"),
        ("full_name", r"^(?:your |legal |full |candidate(?:'s)? |applicant |complete )*(?:full )?name(?:\s*\(.*\))?$|type your (?:full )?name|full legal name"),
        ("email", r"^(?:your |personal |primary |contact )*e-?mail(?: ?(?:address|id))?"), ("phone_type", r"\b(?:phone|device|number|telephone) type\b|\btype of (?:phone|number|device)\b"), ("phone", r"^(?:your |primary |contact |mobile |cell |whats\s?app )*(?:phone|mobile|telephone|contact)(?: ?(?:number|no\.?))?\b|phone number"),
        ("linkedin", r"linked\s?in"), ("github", r"^(?!.*(?:describe|experience|actions|share about|project that|proud))(?:.*?)\bgit\s?hub\b"), ("codeforces", r"code\s?forces"), ("codechef", r"code\s?chef"), ("leetcode", r"leet\s?code|hacker\s?rank"),
        ("twitter", r"^(?:twitter|x)\b.*(?:url|profile|handle)?$|twitter (?:url|handle|profile)"),
        ("portfolio", r"portfolio\W*(?:links?|urls?|(?:web)?site|or|and|/|,|\(|$)|(?:links?|urls?) to (?:your |a |an )?(?:online |personal |design )*portfolio|(?:github|linkedin|website|blog)[^?]{0,20}portfolio|personal (?:web)?site|^(?:other |your |personal )*web\s?site|^website"),
        # education
        ("graduation", r"year of (?:passing|completion|graduation) of (?:your |the )?(?:highest|latest) (?:qualification|degree|education)"), ("highest_education", r"(?:highest|level of) (?:level of )?(?:education|degree|qualification)|education(?:al)? (?:level|qualification)"),
        ("rising", r"\b(?:rising|current(?:ly)?(?: a)?) (?:junior|senior|sophomore|freshman|(?:final|pre-?final|third|fourth)[ -]year)"),
        ("enrolled", r"currently (?:enrolled|pursuing|studying|a student)|are you (?:a |still a )?(?:full-?time )?student|student status"),
        ("post_grad", r"\bpost[- ]?grad(?:uat(?:ion|e))?\b|\bpg (?:degree|college|year|course)\b"), ("graduation", r"date of graduation|graduat(?:ion|e|ing|ed)\b[^?]{0,40}(?:date|year|month|when|time)|(?:when|what year|which year)[^?]{0,40}graduat|expected graduation|year of (?:passing|completion|graduation)|passing (?:out )?year|passout|batch|^end (?:date|year)"),
        ("study_start", r"^start (?:date )?year$|when did you start (?:your )?(?:degree|college|studies)"),
        ("cgpa", r"\bc?gpa\b|grade point|aggregate (?:marks|percentage|score)|academic score"), ("twelfth", r"\b(?:12th|xii|hsc|class 12|senior secondary)\b"), ("tenth", r"\b(?:10th|ssc|class 10|matric)\b"),
        ("backlogs", r"back\s?logs?|arrears"),
        ("field", r"field of study"), ("school_other", r"(?:school|university|college) is not (?:listed|in)"),
        ("school", r"^(?:your |current |name of (?:your )?)*(?:school|college|university|institut(?:e|ion))\b|(?:which|what) (?:school|college|university|institut)|(?:college|university|institute) (?:name|are you|do you)|university is your degree"),
        ("degree", r"^(?:your |current )*degree\b|(?:which|what) degree"), ("field", r"^(?:discipline|major|branch|speciali[sz]ation|field of study|stream|course)\b|(?:what is your|which) (?:major|branch|speciali[sz]ation|discipline)"),
        # right to work
        ("clearance", r"(?:security )?clearance"), ("embargo", r"(?:cuba|iran|north korea|syria|crimea)\b[^?]{0,60}(?:cuba|iran|north korea|syria|crimea)"), ("export_control", r"export control|deemed export|\bitar\b|\bear\b.*(?:citizen|technolog)|protected individual"),
        ("dual_citizen", r"dual citizen"), ("citizen_of", r"are you (?:currently )?an? (?:u\.?s\.?|united states|canadian|uk|british|indian|eu|australian)\s*(?:citizen|national)|citizen of (?:the )?(?:united|india|canada|uk|u\.?s)|hold (?:u\.?s\.?|united states|indian|canadian) citizenship|permanent resident"), ("work_status", r"^(?:work authori[sz]ation|visa|immigration|residency) status"),
        ("nationality", r"nationality|citizenship|country of citizen"),
        ("time_limited", r"authori[sz]ation[^?]{0,60}(?:expir|time-?limited)"),
        ("work_right", r"sponsor|\bvisa\b|work permit|immigration|h-?1b|work authori[sz]ation|authori[sz](?:ed|ation)[^?]{0,60}\b(?:work|country|employ)|(?:eligib\w+|legal\w*|right|permitted|allowed|entitled)[^?]{0,40}\b(?:to (?:legally )?work|for employment|to perform)|right to work|eligibility status"),
        # where
        ("relocate", r"re-?locat"), ("commute", r"\bcommut|local to|within (?:commuting|driving) distance"),
        ("city_state", r"city (?:and|&|/|,) state|state (?:and|&) city"), ("country", r"(?:which|what) country (?:are|do) you"),
        ("lives_in", r"do you (?:currently )?(?:live|reside) (?:in|within)|(?:^|are you |currently )based out|(?:city|state|country) where you (?:are )?(?:currently )?(?:live|living|resid)|located within|are you (?:currently )?(?:based|located|residing|living) in|years? .{0,20}lived in|(?:work|working) (?:from|in) the contiguous|which of the following locations do you live"),
        ("office", r"(?:in-?office|on-?site|hybrid|work from (?:the |our )?office|\bwfo\b|(?:come|coming) in\s?to (?:the|our)|days? (?:a|per) week (?:in|from|at)|office[^?]{0,40}days|days?[^?]{0,20}in (?:the|our) office|work (?:in|at|from) (?:the|our) office|hybrid (?:work|mode|model|setup)|willing to work (?:at|from|in) (?:the |our )?(?:\S+ ){1,3}(?:location|office)|in person)"),
        ("timezone", r"^(?:what|which)[^?]{0,30}\btime ?zones?\W*(?:are you in\W*)?$|^(?:your |preferred |current )*time ?zone\W*$"), ("hours", r"weekend|on-?call|overlap(?:ping)?[^?]{0,40}(?:hours|time)|time ?zone|working hours|flexible schedule"),
        ("shifts", r"\bshifts?\b|\bnights?\b|24\s?[/x]\s?7|rotational"),
        ("overtime", r"over ?time\b"), ("travel", r"\btravel"),
        ("schedule", r"(?:preferred|current) (?:working )?(?:schedule|availability|hours)|full-?time or part-?time"),
        ("preferred_location", r"(?:preferred|preference|which)[^?]{0,30}(?:work )?(?:location|city|office)|location preference"),
        ("pincode", r"\b(?:zip|postal|pin)\s?code|^(?:zip|pin|postal)$"), ("address_more", r"address[^?]{0,20}(?:line ?[2-9]|(?:second|third|2nd|3rd) line)|(?:apartment|apt|suite|unit) (?:number|no|#)"), ("address_city", r"address\W+(?:city|town)\b"), ("address_state", r"address\W+(?:state|province)\b"), ("address_country", r"address\W+country\b"), ("address_code", r"address\W+(?:zip|postal|pin)"), ("address", r"(?:mailing|home|street|postal|permanent|local|current|legal|residential) address|^address\b"),
        ("country", r"(?:which|what|current)?\s*country\b(?!.*(?:authori|eligible|legally|visa|work in))|^country|location \(country\)"),
        ("state", r"^(?:county|region)\s*(?:/|or|and)\s*(?:state|province)\b|^(?:which |what |current |your |residing |home |present )*(?:state|province)\b(?! (?:your|the|any|all|why|how|what|which|when|where|if|whether|briefly|clearly|below|here)\b)|location \(state\)|resident (?:in|of) which state|state are you"),
        ("city", r"(?:current |your |present )(?:work(?:ing)? )?(?:city|location)|^(?:city|location)\b|where (?:are you|do you) (?:currently )?(?:based|located|live|reside|from)|location \(city\)|city will you|where are you from|current(?:ly)? (?:based|located|residing)"),
        # when and pay
        ("both_pay", r"current (?:and|&|/) expected (?:ctc|salary|compensation|pay)"),
        ("offers", r"offers? in hand|other offers?|holding (?:any )?offers?|counter offer"),
        ("expected_pay", r"^(?!.*match your expect)(?:.*?)(?:expect(?:ed|ation|ations|ing)?|desired?|target(?:ed)?|tentative|preferred|ask(?:ing)?)[^?]{0,60}(?:ctc|cost to (?:the )?company|salary|compensation|pay\b|stipend|package|remuneration|wage)|(?:ctc|salary|compensation|pay|stipend|package|remuneration)[^?]{0,40}(?:expect|desire|requirement)|^annual compensation"),
        ("current_pay", r"^(?!.*\bvariable\b)(?:.*?)(?:current|present|existing|last drawn|previous)[^?]{0,40}(?:ctc|cost to (?:the )?company|salary|compensation|pay\b|package|remuneration)|^(?:ctc|salary)$"),
        ("variable_pay", r"^[^?]{0,60}\bvariable (?:pay|compensation|component|remuneration)|\besops?\b|\b(?:rsus?|stock|unvested) (?:and|or|equity)|^[^?]{0,40}\bbonus(?:es)?\b"),
        ("notice", r"notice period|serving notice|last working day"),
        ("dates_ok", r"(?:commit|available|availability|able)[^?]{0,80}(?:\d{1,2}(?:-|\s)weeks?|\d+(?:-|\s)months?|from \w+ \d|starting \w+|through|until|duration|summer|winter|spring|entire)"),
        ("start", r"^can you (?:join|start)\b[^?]{0,20}within|(?:when|how (?:soon|fast|quickly))\b[^?]{0,40}\b(?:can|could|would|are|will|able|available)\b[^?]{0,40}\b(?:start|join|begin|available)|(?:earliest|preferred|available|expected|possible|tentative)[^?]{0,25}\b(?:start|joining|availability)|(?:start|joining|availability) date|available (?:to start|from|for full)|date (?:of joining|available)|\bjoin(?:ing)? (?:us )?(?:immediately|date)|immediate(?:ly)? (?:join|available|start)|availab(?:le|ility) (?:to|for) (?:start|join|a new)|start within"),
        # history
        ("applied_before", r"(?:previously|ever|already|before)[^?]{0,40}(?:applied|interviewed)|applied[^?]{0,60}(?:before|previously|past)"),
        ("referral", r"\breferr(?:ed|al|er)\b|know any(?:one| current)|who referred|employee(?:'s)? (?:name|number|id)|current employee, please"),
        ("conflict", r"conflicts? of interest|business relationship|politically exposed|(?:family|relative)[^?]{0,60}(?:government|official)|do you know (?:anyone|or)"), ("relatives", r"\brelatives?\b|family members?|friends? (?:or|and)|personal (?:or business )?relationship|immediate family|\brelated to\b[^?]{0,140}(?:anyone|any|someone|a current)\b"),
        ("noncompete", r"non-?compet|restrictive covenant|non-?solicit|cooling-?off|contractual (?:obligation|restriction|or)|bound by|post-employment|(?:agreement|restriction)s?\b[^?]{0,80}(?:prevent|restrict|limit|preclude|prohibit)"),
        ("government", r"\b(?:employed by|employee of|worked (?:for|in)|work(?:ing)? for|served in|official|servant|member of)\b[^?]{0,120}\b(?:government|federal|military|armed forces|public servant|public institution)|(?:government|federal|public)[^?]{0,20}(?:official|employee|servant|employment|experience)|(?:transitioning|former|current) service ?member|procurement official"),
        ("worked_here", rf"(?:ever|previously|currently|formerly|former|before)\b[^?]{{0,80}}(?:employed|worked|working|work|associate|interned|contractor)\b[^?]{{0,40}}\b(?:here|us|our company|this company)\b|(?:current|former|previous|past) (?:or (?:current|former|previous|past) )?(?:\S+ ){{1,2}}employee|former associate"),
        ("outside_business", r"outside (?:business|employment|activit)|side business|moonlight"),
        ("convicted", r"convict|criminal|felony|\bfirs?\b|misdemeanou?r|pending (?:case|proceeding)"),
        ("adult", r"(?:at least|over|above|are you)\s*(?:the age of\s*)?(?:18|eighteen)\b|18 years|legal (?:working )?age"),
        ("heard", r"^(?!(?:tell us about|describe|can you share|share an|walk)\b|.*\bthis (?:candidate|applicant|person)\b)(?:.*?)(?:(?:how|where)(?:'d| did| have| do)? (?:or where did )?you (?:first |initially )?(?:hear|learn|find|come to know|come across|know|discover|get to know)[^?]{0,20}\b(?:about|of|this|us|the|our)\b|source of (?:application|hire)|^(?:(?:candidate|application|applicant|job) )?source$|how you (?:heard|found) (?:about|out|us|this))"),
        ("current_company", r"^(?!.*(?:\bsize\b|focus|describe|how (?:many|long)|years|polic|cost to|\bctc\b|reason|leav|\bwide\b|industry|notice))(?:.*?)(?:what company do you (?:currently )?work|(?:current|present|most recent|last|latest|previous)[^?]{0,30}(?:company|employer|organi[sz]ation|firm)\b)"), ("current_title", r"^(?!.*(?:describe|how (?:many|long)|years|reason|leav|apply|open))(?:.*?)(?:(?:current|present|most recent|last|latest|previous)[^?]{0,30}(?:title|role|designation|position)\b)|^(?:job title|designation)$"),
        # experience
        ("years", r"how much (?:experience|experince)|(?:how many|total|number of|overall|relevant)[^?]{0,60}years?[^?]{0,60}|years? of (?:[\w/&-]+ ){0,6}experience|(?:total|relevant|overall) (?:professional |work(?:ing)? )?experience|experience \(?in (?:number of )?(?:years|yrs|months)\b"),
        ("prog_languages", r"(?:programming|coding|scripting|preferred) languages?|languages? (?:do you|are you) (?:code|program|familiar|comfortable|proficient)"),
        ("skills_list", r"(?:key|top|primary|technical|relevant) skills|skills? relevant|list (?:your |out )?(?:key |technical )?skills|tech(?:nical|nology)? stack"),
        ("skill_rating", r"(?:rate|rating|level|proficien|how (?:strong|comfortable|skilled))[^?]{0,80}(?:\b(?:skills?|ability|experience|knowledge|proficien\w+|expertise|in|with|on)\b)"),
        ("headline", r"^headline"), ("summary", r"^(?:summary|profile summary|about (?:you|yourself)|bio|professional summary)\b|tell us about yourself|introduce yourself|describe yourself"),
        ("project", r"(?:describe|tell us about|share|walk (?:us|me) through|pick|talk about|give)\b[^?]{0,90}\b(?:project|system|feature|application|product|tool|workflow|something|model|integration|automation)\b[^?]{0,60}\b(?:you|personally)\b[^?]{0,30}\b(?:built|build|worked|created|developed|designed|shipped|proud|made|led|owned)|(?:proudest|favou?rite|best|challenging|impressive|interesting|recent|relevant) (?:\w+ )?project"),
        ("ai_use", r"(?:did|have) you use[d]? (?:any )?(?:ai|chatgpt|llm)[^?]{0,60}(?:application|answer)|ai use:|used a[il] (?:in|to) [^?]{0,30}application"),
        ("why", r"\bwhy\b|what (?:excites|interests|motivates|attracts|draws|appeals)|interests? you|(?:your|sparked[^?]{0,20}) interest in|interested in|motivat"),
        ("ability", r"essential (?:duties|functions)|with or without (?:reasonable )?accommodation"), ("left_before", r"involuntar|terminated|\bfired\b|asked to resign|dismissed from|disciplin"), ("human_check", r"type the (?:phrase|word|following)|(?:prove|confirm|convince)[^?]{0,40}(?:human|not a (?:ro)?bot|real (?:person|applicant)|generated by a\.?i)|\bbackwards?\b[^?]{0,30}\bbox"),
        ("anything_else", r"anything else|additional (?:information|comments|details|notes)|other (?:information|comments)|share with us|like us to know"),
        ("has_experience", r"^(?:do|have|are|did|can)\s+you\b[^?]*\b(?:experience|worked|built|shipped|hands-?on|familiar|skills?|managed|configured|owned|used|developed|proficient|knowledge|comfortable (?:with|in|using|working with)|led|deployed|created|implemented)\b|years of (?:professional )?experience"),
        ("tell_us", r"^(?:please |briefly |can you |could you |kindly |in \d+)*(?:tell (?:us|me)|describe|explain|share|give|walk|what|which|how|provide)\b"),
        ("availability", r"availab"),
    ]
]  # fmt: skip
VOLUNTARY = re.compile(
    r"\b(?:gender|sex|race|racial|ethnic(?:ity|ities)?|veterans?|disab(?:ility|ilities|led)|transgender|sexual orientation|lgbtq?\w*|pronouns?|age range|current age|religion|caste|marital|indigenous|hispanic|latin[oaex]|tribal|"
    r"neurodiver\w+|communities do you (?:belong|identify)|self-?identif\w+|identify (?:as|with|my|your)|veteranstatus|socio-?economic|first.generation|parental)\b", re.I)
DECLINE = re.compile(r"\b(?:decline|prefer not|rather not|do(?:n'?t| not) (?:wish|want)|choose not|not to (?:answer|say|disclose|identify|specify)|undisclosed|not specified|no answer)\b", re.I)


AROUND = ("overtime", "hours", "shifts", "office", "relocate", "travel", "commute", "ai_recording", "background_check")
CONSENTS = ("nda", "arbitration", "marketing", "ai_recording", "background_check", "truth", "privacy")
RULE = dict(INTENTS)
_SENTENCES = re.compile(r"(?<=[?!])\s+|(?<![A-Z]\.[A-Z]\.)(?<!Inc\.)(?<!Ltd\.)(?<!Corp\.)(?<!e\.g\.)(?<!i\.e\.)(?<=\.)\s+(?=[^a-z\s])")
_AGREES = re.compile(r"^\W*(?:\d+[.)]\s*)?(?:I\b|by (?:checking|ticking|submitting|clicking))|\bI (?:hereby|understand|acknowledge|agree|confirm|certify|consent|have read)\b", re.I)
WORK_AT = r"\b(?:employ(?:ed|ee|ees|ment)|worked|working|work|interned|associate|contractor)\b"


def straight(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')).strip()


_ORDERS = re.compile(r"^(?:please|kindly|briefly)?,? ?(?:share|provide|enter|indicate|specify|list|describe|tell|state|mention|explain|walk|give|select|choose|upload|rate|write)\b", re.I)


def core(label: str) -> str:
    """The part of a label that asks something: its questions, or what it tells you to write, without what is said around them."""
    text = straight(label)
    parts = _SENTENCES.split(text)
    asks = [s for i, s in enumerate(parts) if s.endswith("?") and len(s) > 12 or i == 0 and _ORDERS.search(s) and any(x.endswith("?") for x in parts)]
    if not asks and len(text) > 160:
        asks = [s for s in parts if _ORDERS.search(s)][:1]
    return " ".join(asks) if asks else text


COMMON = set("global group india labs data cloud digital tech technologies software solutions systems services security health energy capital bank first open smart next national international united american general".split())


_RESTS_ON = re.compile(r"\b(?:based|depend\w*|contingent|conditional|reliant) (?:up)?on\b[^?]{0,60}\b(?:visa|permit|sponsor\w*)\b", re.I)
_NEEDS_HELP = re.compile(r"\b(?:require|need|requir\w+|seek|sponsor(?:ed|ing)?\b[^?]{0,20}\bfor you|help|assist\w*|support|file)\b[^?]{0,140}\b(?:sponsor\w*|visa|permit|immigration|authori[sz]ation|h-?1b)\b|\b(?:sponsor\w*|visa|permit)\b[^?]{0,60}\b(?:require|need)(?:d|s)?\b", re.I)
_MAY = re.compile(r"\b(?:authori[sz]ed|entitled|eligib(?:le|ility)\b(?=[^?]{0,20}\b(?:to|for)\b)|legal right|legal(?:ly)? (?:able|allowed|permitted|right)|(?:legal )?right to work|permitted|allowed)\b|\b(?:have|hold|proof of|provide)\b[^?]{0,40}\b(?:work )?authori[sz]ation", re.I)


def _way_round(text: str) -> str:
    """'authorized' when Yes means you may work there, 'sponsorship' when Yes means you need help. Nothing when it is not clear."""
    asks = [s for s in _SENTENCES.split(text) if s.endswith("?")] or [text]
    if len(asks) > 1 and len({bool(_MAY.search(a)) for a in asks}) > 1:
        asks = [a for a in asks if _MAY.search(a) or _NEEDS_HELP.search(a)][:1] or asks[:1]
    ask = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", asks[-1]))
    if _RESTS_ON.search(ask):
        return "sponsorship"
    # "able to work without needing sponsorship" asks whether you may; the need is ruled out, not asked for
    bare = re.sub(r"\b(?:without|no|not)\b[^?]*", " ", ask, flags=re.I)
    needs, may = _NEEDS_HELP.search(bare), _MAY.search(bare)
    if needs and may:
        return "sponsorship" if needs.start() < may.start() else ""
    return "sponsorship" if needs else "authorized" if may else ""


def _names(company: str, text: str) -> bool:
    """Whether a text names the company: 'Coupa' for Coupa Software, 'New Relic' for newrelic."""
    who, low = company_key(company), plain(text)
    if not who:
        return False
    short = who.split()[0]
    squeezed = re.sub(r"[^a-z0-9]", "", who)
    return any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", low) for n in {who, short if len(short) > 2 and short not in COMMON else who}) or len(squeezed) > 4 and squeezed in re.sub(r"[^a-z0-9]", "", low)


def intent(q: Question, company: str = "") -> str:
    """What a question is about: the first rule that fits its words."""
    text = core(q.label) or straight(q.help)[:300]
    low = q.id.lower()
    if q.part == "voluntary":
        return "privacy" if re.search(r"\bconsent\b", text, re.I) else "voluntary"
    if low in ("first_name", "last_name", "email", "phone", "resume", "cover_letter"):
        return low
    if low.startswith("_systemfield_"):
        named = {"_systemfield_email": "email", "_systemfield_resume": "resume", "_systemfield_location": "city", "_systemfield_phone": "phone"}.get(low)
        if named:
            return named
        if low == "_systemfield_name":
            return "preferred_name" if re.search(r"prefer", text, re.I) else "first_name" if re.search(r"^(?:legal )?first name$", text, re.I) else "full_name"
    if row := re.fullmatch(r"(school|degree|discipline)(?:--|_)\d+", low):
        return {"school": "school", "degree": "degree", "discipline": "field"}[row.group(1)]
    if re.fullmatch(r"(?:work|total)?experience(?:\.(?:years|months))?", low) and q.kind in ("text", "number"):
        return "years"
    if q.kind in ("email", "phone"):
        return q.kind
    if re.search(r"experience|employment|prev(?:ious)?_?(?:job|company)", low) and re.search(r"\b(?:date|from|to|start|end|joining|relieving|leaving)\b", text, re.I) and len(text) < 40:
        return "past_job"  # when a job of the past began or ended, not when you can start here
    if re.match(r"(?:experience|employment|company_?name|designation|iscurrentlyworking)\w*_\d+$", low) or re.match(r"education\w*_\d+$", low) and re.fullmatch(r"\W*(?:location|place|city)\W*", text, re.I):
        return "past_job"
    if len(q.options) > 5 and sum(bool(re.match(r"[A-Z]{3}\b", o)) for o in q.options) > 0.9 * len(q.options) and any(o.startswith("INR") for o in q.options):
        return "currency"
    if RULE["follow_up"].search(text):
        return "follow_up"
    asks = "?" in text or len(text) <= 160 or _ORDERS.search(text) is not None
    if VOLUNTARY.search(text) and not re.search(r"convict|discriminat|visa|sponsor|compensation|authori|^\W*why (?:do|are|did|would) you|\bwork (?:for|at|with) ", text, re.I):
        return "voluntary"
    # one box to tick, or "I agree that ...": something to agree to, whatever it speaks about
    if q.kind == "tick" or len(q.options) == 1 or (_AGREES.search(text) and "?" not in text and q.kind in ("yesno", "choice", "many")) or not asks:
        found = next((n for n in CONSENTS if RULE[n].search(text)), "")
        return found or ("statement" if q.kind == "tick" or len(q.options) == 1 or _AGREES.search(text) else "ai_use" if RULE["ai_use"].search(text) else "unknown")
    if RULE["noncompete"].search(text):
        return "noncompete"
    if RULE["work_right"].search(text) and not RULE["clearance"].search(text) and not re.search(r"export|expir|time-?limited", text, re.I):
        if RULE["work_status"].search(text):
            return "work_status"
        way = _way_round(text)
        return way or ("citizen_of" if RULE["citizen_of"].search(text) else "work_status" if q.options and not pick_yes_no(q.options, True) else "unknown")
    if re.search(WORK_AT, text, re.I) and _names(company, text) and re.search(r"\b(?:have you|are you (?:currently )?(?:an?|employed|working)|were you|did you|do you (?:currently )?work|previous\w*|ever|current|former\w*|past|prior|history|before)\b", text, re.I) and not re.search(r"\b(?:partner|client|customer|vendor|competitor|supplier|relative|family member|related|friend|authori[sz]|eligib|legal|sponsor|visa|referr|applied|appl(?:y|ied) |why|interest|excite|refer|hear|relocat|office|hybrid|commut|available|start|join|know|product|platform|reside|physically)\w*", text, re.I):
        return "worked_here"
    bare = re.sub(r"\([^)]*\)", " ", text)  # what stands in brackets is a note, unless nothing else fits
    found = next((name for name, rule in INTENTS if rule.search(bare)), "") or next((name for name, rule in INTENTS if rule.search(text)), "")
    if not found or found in ("tell_us", "has_experience"):  # "Are you able to do this?": what "this" is stands before it
        found = next((n for n in AROUND if RULE[n].search(straight(q.label))), "") or found
    if q.kind == "file" and found not in ("resume", "cover_letter", "photo", "transcript"):
        return "resume" if re.search(r"\b(?:resume|r[ée]sum[ée]|cv)\b", text, re.I) else "other_file"
    if q.options and sum(bool(re.search(r"\d.*(?:year|yr)", o, re.I)) for o in q.options) >= 2 and re.search(r"experience", text, re.I):
        return "years"
    if not found and len(text) < 60 and re.search(r"\b(?:experience|knowledge|skills?|expertise)\b", text, re.I) and skills.find(text):
        return "skill_rating" if q.options else "has_experience"
    if not found and q.help and not q.label:
        found = next((name for name, rule in INTENTS if rule.search(straight(q.help)[:300])), "")
    return found or "unknown"


# ------------------------------------------------------------------ choosing among a form's own options
def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9+#%.]+", " ", plain(text)).strip()


_DENIES = re.compile(r"\b(?:not|no|never|none|without|don'?t|doesn'?t|haven'?t|isn'?t)\b", re.I)


def pick(options: list[str], *wanted: str) -> str | None:
    """The option that says one of these, in order of preference: the same words, then a start, then the words inside.
    An option that denies something is not found by a word inside it."""
    table = [(o, _norm(o)) for o in options]
    for want in wanted:
        w = _norm(want)
        if not w:
            continue
        for test in (lambda o: o == w, lambda o: o.startswith(w + " "), lambda o: re.search(rf"(?:^| ){re.escape(w)}(?: |$)", o) is not None):
            hits = [raw for raw, o in table if test(o) and (o.startswith(w) or not _DENIES.search(straight(raw)) or _DENIES.search(want))]
            if hits:
                return min(hits, key=len)
    return None


def pick_country(options: list[str], *names: str) -> str | None:
    """A country or nationality in a form's list. 'Indian' is not the British Indian Ocean Territory, nor 'Guinea' Papua New Guinea."""
    own = [w for w in map(_norm, names) if w]
    for want in own:
        spare = {w for name in own for w in name.split()} | {"republic", "of", "the", "citizen", "national"}
        hits = [o for o in options if (words := _norm(o).split()) and re.search(rf"(?:^| ){re.escape(want)}(?: |$)", _norm(o)) and all(w in spare or len(w) <= 3 for w in words)]
        if hits:
            return min(hits, key=lambda o: (_norm(o) != want, len(o)))
    return pick(options, *names) if len(options) < 40 and not any("territory" in o.lower() for o in options) else None


def pick_yes_no(options: list[str], yes: bool) -> str | None:
    """The option that says yes, or no. When several do, each says something more, and none is chosen here."""
    word = "yes" if yes else "no"
    hits = [o for o in options if re.match(rf"\W*(?:\d+[.)]\s*)?{word}\b", o, re.I)]
    plainly = [o for o in hits if _norm(re.sub(r"^\W*\d+[.)]\s*", "", o)) == word]
    if plainly or hits:
        return plainly[0] if plainly else hits[0] if len(hits) == 1 else None
    if yes:
        found = [o for o in options if re.match(r"\W*(?:i (?:am|do|agree|have|can|understand)|true|agree|acknowledge)\b", o, re.I) and not re.search(r"\bnot\b|n't", o, re.I)]
    else:
        found = [o for o in options if re.search(r"\b(?:not applicable|n/?a|none|false|never|i (?:am|do|have) not|don'?t)\b", o, re.I)]
    return found[0] if len(found) == 1 else None


UNIT = {"day": 1.0, "week": 7.0, "month": 30.0, "year": 365.0}


def span(option: str, unit: float = 1.0) -> tuple[float, float] | None:
    """The numbers an option covers: '15 days or less' is (0, 15), '10 - 15 LPA' is (10, 15), '5+' has no end."""
    text = plain(option).replace(",", "")
    text = re.sub(r"^\s*\d+[.)]\s+(?=\D|\d+\s*(?:to|-))", "", text)
    if re.search(r"\b(?:immediate(?:ly)?|available now|now|no notice|fresher|none|no experience|zero|currently not|not working)\b", text) and not re.search(r"[1-9]", text):
        return 0.0, 0.0
    per = next((UNIT[u] for u in UNIT if re.search(rf"\b{u}s?\b", text)), unit)
    numbers = [float(n) * per for n in re.findall(r"\d+(?:\.\d+)?", text)]
    if not numbers:
        return None
    if re.search(r"\bimmediate", text):
        return 0.0, max(numbers)
    if len(numbers) >= 2:
        return min(numbers[:2]), max(numbers[:2])
    n = numbers[0]
    if re.search(r"<|less|under|below|up ?to|within|or fewer|max|at most", text):
        return 0.0, n
    if re.search(r">|\+|more|over|above|greater|or longer|at least|min", text):
        return n, float("inf")
    return n, n


def pick_number(options: list[str], value: float, unit: float = 1.0) -> str | None:
    """The option whose range holds the number; the narrowest when several do."""
    spans = [(o, span(o, unit)) for o in options]
    inside = [(high - low, o) for o, s in spans if s for low, high in [s] if low <= value <= high]
    return min(inside, key=lambda x: x[0])[1] if inside else None


CITY = re.compile(r"\b(?:bengaluru|bangalore|hyderabad|pune|chennai|mumbai|navi mumbai|thane|new delhi|delhi|gurgaon|gurugram|noida|kolkata|ahmedabad|kochi|cochin|jaipur|chandigarh|mohali|indore|coimbatore|thiruvananthapuram|trivandrum|mangaluru|mangalore|mysuru|mysore|nagpur|vadodara|surat|lucknow|bhubaneswar|visakhapatnam|vizag|goa|delhi ncr|ncr)\b", re.I)
SAME = {"bangalore": "bengaluru", "gurgaon": "gurugram", "cochin": "kochi", "trivandrum": "thiruvananthapuram", "mangalore": "mangaluru", "mysore": "mysuru", "vizag": "visakhapatnam"}
NCR = {"delhi", "new delhi", "gurugram", "noida", "delhi ncr", "ncr", "ghaziabad", "faridabad", "greater noida"}


def city_key(name: str) -> str:
    low = plain(name).strip()
    return SAME.get(low, low)


def cities_in(text: str) -> set[str]:
    return {city_key(m) for m in CITY.findall(text)}


def same_city(mine: str, named: set[str]) -> bool:
    """Whether you live in one of these places. 'Delhi NCR' holds Noida and Gurugram, but Noida is not Gurugram."""
    here = city_key(mine)
    return bool(here) and (here in named or here in NCR and bool(named & {"delhi ncr", "ncr"}))


def pick_place(options: list[str], city: str, state: str, country: str) -> str | None:
    """Where you live, among a form's places. Another city of your country is not a match, and two that fit are a question for you."""
    twins = [k for k, v in SAME.items() if v == city_key(city)] + ([SAME[city_key(city)]] if city_key(city) in SAME else [])
    for name in [city, city_key(city), *twins]:
        found = pick(options, name) if name else None
        if found:
            return found
    if city_key(city) in NCR:
        found = pick(options, "Delhi NCR", "NCR")
        if found:
            return found
    for name in (state, country):
        same = [o for o in options if name and _norm(o) == _norm(name)]
        if same:
            return same[0]
    rest = [o for o in options if re.search(r"\b(?:other|elsewhere|rest of|anywhere|outside)\b", o, re.I)]
    inside = [o for o in rest if country and plain(country) in plain(o)]
    found = inside or [o for o in rest if not country_in(o)]
    return found[0] if len(found) == 1 else None


COUNTRIES = {
    "india": ("india", "indian"), "united states": ("united states", "united state", "u.s.", "us", "usa", "u.s", "america", "american", "new york", "san francisco", "washington dc", "washington, dc", "california", "texas", "boston", "seattle", "chicago"), "united kingdom": ("united kingdom", "uk", "u.k.", "british", "britain", "london", "england"), "canada": ("canada", "canadian", "toronto", "vancouver"),
    "singapore": ("singapore",), "germany": ("germany", "german"), "ireland": ("ireland", "irish"), "australia": ("australia", "australian"), "european union": ("european union", "eu", "europe"), "netherlands": ("netherlands", "dutch"),
    "france": ("france",), "poland": ("poland",), "spain": ("spain",), "brazil": ("brazil",), "mexico": ("mexico",), "japan": ("japan",), "israel": ("israel",), "uae": ("uae", "united arab emirates", "dubai"),
}  # fmt: skip


def country_in(text: str) -> str:
    low = plain(text)
    for name, words in COUNTRIES.items():
        for word in words:
            if word == "us":  # the word "us" is a country only in capitals
                if re.search(r"\bUS\b", text):
                    return name
            elif re.search(rf"(?<![a-z.]){re.escape(word)}(?![a-z])", low):
                return name
    return ""


def key_of(label: str, company: str = "") -> str:
    """A question made plain, so that it is known again: without the company's name, case or punctuation."""
    text = plain(label)
    for name in {plain(company), company_key(company)} - {""}:
        text = re.sub(rf"\b{re.escape(name)}(?:'s)?\b", "{company}", text)
    return re.sub(r"[^a-z0-9{}+#]+", " ", text).strip()[:300]


# ------------------------------------------------------------------ what you have said before
def saved(label: str, company: str) -> dict[str, Any] | None:
    key, who = key_of(label, company), company_id(company)
    rows = db.query("SELECT * FROM answers WHERE key=? AND company IN (?, '')", (key, who))
    rows.sort(key=lambda r: r["company"] == "")  # the one for this company first
    return rows[0] if rows else None


def remember(label: str, answer: str, company: str = "", everywhere: bool = True, state: str = "yours") -> None:
    db.execute(
        "INSERT INTO answers(key, company, question, answer, state, updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(key, company) DO UPDATE SET question=excluded.question, answer=excluded.answer, state=excluded.state, updated_at=excluded.updated_at",
        (key_of(label, company), "" if everywhere else company_id(company), label, answer if isinstance(answer, str) else "\n".join(answer), state, now_iso()),
    )


def about_company(label: str, company: str) -> bool:
    """Whether an answer is good for this company only."""
    return "{company}" in key_of(label, company) or bool(re.search(r"\b(?:why|excites|interests? you|this (?:role|position|job|company|team)|our (?:company|product|mission|team)|join(?:ing)? us)\b", label, re.I))


# ------------------------------------------------------------------ answers from facts
class Book:
    """Everything known when a form for one job is filled."""

    def __init__(self, job: dict[str, Any], me: dict[str, Any] | None = None):
        self.job = job
        self.me = me or profile.load()
        self.cv = bank.person()
        self.claimed = bank.claimed_skills()
        self.shown = github.skills_shown()
        self.intern = bool(filters.INTERN.search(job.get("title", ""))) or job.get("level") == "Intern"
        self.country = plain(self.job.get("country") or "") or country_in(job.get("location", "")) or ("india" if job.get("region") == "India" else "")
        self.ticks = config.settings()["apply"]["tick_consents"]

    def have(self, key: str) -> str:
        return str(self.me.get(key) or "").strip()

    def years(self) -> float | None:
        return float(self.have("total_years")) if self.have("total_years") else None

    def may_work(self, country: str) -> bool | None:
        listed = [plain(c).strip() for c in self.have("work_countries").split(",") if c.strip()]
        if not listed or not country:
            return None
        return any(country == c or country in c or c in country or country == country_in(c) for c in listed)

    def knows(self, name: str) -> str:
        """Where a skill of yours can be seen, or nothing."""
        shown = self.shown.get(name)
        if shown and shown["level"] == 3:
            return f"it is in the code of {', '.join(shown['projects'][:2])}"
        return "it is on your CV" if name in self.claimed or name in (self.me.get("extra_skills") or []) else ""


Result = tuple[Any, str, str]  # value, state, source
NEEDS: Result = ("", "needs", "")


def _fact(value: Any, source: str = "your profile") -> Result:
    return (value, "fact", source) if value not in ("", None, []) else NEEDS


def _yes_no(q: Question, yes: bool, source: str) -> Result:
    if q.options:
        chosen = pick_yes_no(q.options, yes)
        return (_as_kind(q, chosen), "fact", source) if chosen else NEEDS
    return ("Yes" if yes else "No", "fact", source)


def _as_kind(q: Question, chosen: str | None) -> Any:
    return ([chosen] if q.kind == "many" else chosen) if chosen else ""


def _choice(q: Question, chosen: str | None, source: str = "your profile", state: str = "fact") -> Result:
    return (_as_kind(q, chosen), state, source) if chosen else NEEDS


def _standing(b: Book, q: Question, key: str) -> Result:
    """A yes or no you gave once for all forms."""
    said = b.have(key)
    return _yes_no(q, said == "Yes", "your profile") if said in ("Yes", "No") else NEEDS


def _text(key: str) -> Callable[[Book, Question], Result]:
    def answer(b: Book, q: Question) -> Result:
        value = b.have(key)
        if value and q.options:
            return _choice(q, pick(q.options, value))
        return _fact(value)

    return answer


def _full_name(b: Book, q: Question) -> Result:
    return _fact(f"{b.have('first_name')} {b.have('last_name')}".strip())


def _preferred(b: Book, q: Question) -> Result:
    low = q.label.lower()
    if "last" in low and "first" not in low:
        return _fact(b.have("last_name"))
    if "first and last" in low or "full" in low:
        return _fact(f"{b.have('preferred_name') or b.have('first_name')} {b.have('last_name')}".strip())
    return _fact(b.have("preferred_name") or b.have("first_name"))


def _city(b: Book, q: Question) -> Result:
    city, state, country = b.have("city"), b.have("state"), b.have("country")
    if not city or re.search(r"\bboth\b|(?:&|\band\b) (?:work(?:ing)?|preferred|permanent|native|home) ?location", q.label, re.I):
        return NEEDS
    if q.options:
        return _choice(q, pick_place(q.options, city, state, country), "where you live")
    if re.fullmatch(r"\W*(?:your |current |home )?(?:city|town)(?: ?(?:/|or) ?(?:town|city))?(?: name)?\W*", q.label, re.I):
        return _fact(city)  # the state and the country have boxes of their own
    here = ", ".join(x for x in (city, state, country) if x)
    return _fact(here + (". Indian Standard Time (UTC+5:30)" if re.search(r"time ?zone", q.label, re.I) and country_in(country) == "india" else ""))


def _country(b: Book, q: Question) -> Result:
    return _choice(q, pick_country(q.options, b.have("country")) or pick(q.options, "Other")) if q.options else _fact(b.have("country"))


def _pincode(b: Book, q: Question) -> Result:
    code = b.have("pincode")
    if code and re.search(r"\bcity\b", q.label, re.I) and not q.options:
        return _fact(f"{', '.join(x for x in (b.have('city'), b.have('state')) if x)} {code}")
    return _fact(code)


def _state(b: Book, q: Question) -> Result:
    if not q.options:
        return _fact(b.have("state"))
    return _choice(q, pick(q.options, b.have("state"), "Outside", "Not in the US", "Other", "N/A")) if b.have("state") else NEEDS


def _month_name(value: str, style: str) -> str:
    year, month = (value.split("-") + ["06"])[:2]
    return date(int(year), int(month), 1).strftime(style)


def _graduation(b: Book, q: Question) -> Result:
    when = b.have("graduation")
    if not re.fullmatch(r"\d{4}-\d{2}", when):
        return NEEDS
    year = when[:4]
    if q.options:
        full = _month_name(when, "%B %Y")
        between = next((o for o in q.options if _holds_month(o, when)), None)
        return _choice(q, pick(q.options, full, _month_name(when, "%b %Y")) or between or pick(q.options, year))
    if q.kind == "date":
        return _fact(f"{when}-01")
    if q.kind == "number" or re.search(r"\byear\b|batch|passout", q.label, re.I) and not re.search(r"month|date", q.label, re.I):
        return _fact(year)
    return _fact(_month_name(when, "%B %Y"))


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _holds_month(option: str, when: str) -> bool:
    """'December 2026 - June 2027' holds 2027-05."""
    found = [(int(y), MONTHS.index(m[:3].lower()) + 1) for m, y in re.findall(rf"\b({'|'.join(MONTHS)})[a-z]*\.?\s+(20\d\d)", option, re.I)]
    me = (int(when[:4]), int(when[5:7]))
    if len(found) >= 2:
        return min(found) <= me <= max(found)
    if len(found) == 1:
        return bool(re.search(r"after|later|onwards|\+", option, re.I)) and me >= found[0] or bool(re.search(r"before|earlier|prior", option, re.I)) and me <= found[0]
    return False


_OTHER_STUDY = re.compile(r"second[- ]highest|second (?:degree|major|school)|previous (?:degree|school|qualification)|(?:other|additional) (?:degree|school|education|qualification)|high school|12th|10th|post-?graduat|master'?s", re.I)


def _degree(b: Book, q: Question) -> Result:
    if _OTHER_STUDY.search(q.label):
        return NEEDS
    degree = b.have("degree")
    if not degree:
        return NEEDS
    if q.options:
        level = "Bachelor" if re.search(r"bachelor|b\.?\s?tech|b\.?e\b|b\.?sc|bca", degree, re.I) else "Master" if re.search(r"master|m\.?\s?tech|m\.?sc|mca", degree, re.I) else ""
        return _choice(q, pick(q.options, degree, "B.Tech", "Bachelor of Technology", "Bachelor's Degree", "Bachelors", "Bachelor") if level == "Bachelor" else pick(q.options, degree, "Master's Degree", "Masters", "Master"))
    return _fact(degree)


def _field(b: Book, q: Question) -> Result:
    if _OTHER_STUDY.search(q.label):
        return NEEDS
    if q.options:
        return _choice(q, pick(q.options, b.have("field"), "Computer Science and Engineering", "Computer Science Engineering", "Computer Science", "Computer Engineering", "Engineering")) if b.have("field") else NEEDS
    return _fact(b.have("field"))


def _school(b: Book, q: Question) -> Result:
    if _OTHER_STUDY.search(q.label):
        return NEEDS
    # Sites load their list of schools as you type, so what is listed here may be a part of it.
    return _fact((pick(q.options, b.have("school")) or b.have("school")) if q.options else b.have("school"))


def _highest(b: Book, q: Question) -> Result:
    """A degree still being studied for is not a completed one."""
    if not b.have("degree"):
        return NEEDS
    now = profile.studying(b.me)
    done = bool(re.search(r"complet|attain|obtain|earned|have you", q.label, re.I))
    if q.options:
        if now:
            going = next((o for o in q.options if re.search(r"(?:pursuing|in progress|current(?:ly)? (?:enrolled|student)|some (?:college|university)|undergraduate student)", o, re.I)), None)
            chosen = going or (pick(q.options, "High School", "High School diploma or GED", "Secondary school", "12th", "Higher Secondary") or next((o for o in q.options if re.search(r"high school|secondary|12th|diploma", o, re.I) and not re.search(r"\bno\b", o, re.I)), None) if done else pick(q.options, "Bachelor's Degree", "Bachelors", "Bachelor", "B.Tech", "Undergraduate", "BSc or BA"))
            if not done and not going:
                return _choice(q, chosen, f"you are still studying for it, until {_month_name(b.have('graduation'), '%B %Y')}: check that they accept that", "draft")
            return _choice(q, chosen, "your degree ends in " + _month_name(b.have("graduation"), "%B %Y") + (", so it is not completed yet" if done and not going else ""))
        return _choice(q, pick(q.options, "Bachelor's Degree", "Bachelors", "Bachelor", "B.Tech", "Undergraduate", "BSc or BA"))
    return _fact(profile.headline(b.me))


def _rising(b: Book, q: Question) -> Result:
    when = b.have("graduation")
    if not when:
        return NEEDS
    left = (int(when[:4]) - date.today().year) * 12 + int(when[5:7]) - date.today().month
    low = q.label.lower()
    if "rising" in low:  # the next year of study begins in summer
        return _yes_no(q, 0 <= left and (("senior" in low and 7 <= left <= 20) or ("junior" in low and 19 <= left <= 32)), f"you graduate in {_month_name(when, '%B %Y')}")
    if re.search(r"final|fourth|senior", low) and not re.search(r"pre-?final|third|junior", low):
        return _yes_no(q, 0 <= left <= 12, f"you graduate in {_month_name(when, '%B %Y')}")
    return NEEDS


def _enrolled(b: Book, q: Question) -> Result:
    return _yes_no(q, profile.studying(b.me), f"you graduate in {_month_name(b.have('graduation'), '%B %Y')}") if b.have("graduation") else NEEDS


def _cgpa(b: Book, q: Question) -> Result:
    value, scale = b.have("cgpa"), b.have("cgpa_scale") or "10"
    if not value:
        return NEEDS
    number = float(value)
    if re.search(r"scale|out of", q.label, re.I) and not re.search(r"\b(?:on|out of) (?:a )?(?:scale of )?(?:4|5|10)", q.label, re.I) and len(q.label) < 40:
        return _fact(scale)
    if q.options:
        return _choice(q, pick_number(q.options, number))
    if re.search(r"out of 4|/\s?4(?:\.0)?\b|4\.0 scale", q.label, re.I) and scale != "4":
        return NEEDS  # there is no exact way to turn one scale into another
    if q.kind == "number" and scale != "4" and re.search(r"\bgpa\b", q.label, re.I) and not re.search(r"cgpa|10|scale", q.label, re.I):
        return value, "draft", f"yours is out of {scale}, and this form does not ask for a scale"
    return _fact(value if q.kind == "number" else f"{value}/{scale}")


def _asked_country(b: Book, q: Question) -> str:
    """Which country a question is about: yours, the one it names, or the one the job is in."""
    if re.search(r"country of residence|(?:country|where) you (?:currently )?(?:reside|live)", q.label, re.I):
        return country_in(b.have("country"))
    text = straight(q.label)
    bare = re.sub(r"\([^)]*\)", " ", core(text))
    return country_in(bare) or country_in(re.sub(r"\([^)]*\)", " ", text)) or b.country


def _status_option(options: list[str], may: bool) -> str | None:
    """Among several ways to say it: the one with no help needed, or the one that says help is needed."""
    helped = re.compile(r"sponsor|visa|permit|support|require|future|opt\b|h-?1b", re.I)
    ruled_out = re.compile(r"\b(?:without|no|not|never|won't|don't|do not|will not)\b[^.;]{0,60}(?:sponsor|visa|permit|support|require|need)", re.I)
    clean = [o for o in options if not helped.search(straight(o)) or ruled_out.search(straight(o))]
    if may:
        good = [o for o in clean if re.search(r"\b(?:yes|authori[sz]ed|citizen|can work|legal|rights?|eligible|permitted)\b", o, re.I) and not re.search(r"\b(?:not|no|never|don't|cannot|restricted|limited|temporary|only)\b[^.;,]{0,40}", re.sub(r"\b(?:without|no|not) (?:any )?(?:restrict|need|requir|sponsor)\w*", " ", straight(o)), re.I)]
        named = [o for o in good if re.search(r"citizen|national", o, re.I)]
        best = named or good
        return best[0] if len(best) == 1 else None
    bad = [o for o in options if o not in clean and re.search(r"sponsor|require|need", o, re.I) and not re.match(r"\W*yes\b", o, re.I)] or [o for o in options if re.search(r"\bnot (?:legally |currently )?(?:authori[sz]ed|eligible)", o, re.I)]
    return bad[0] if len(bad) == 1 else None


def _authorized(b: Book, q: Question) -> Result:
    may = b.may_work(_asked_country(b, q))
    if may is None:
        return NEEDS
    source = f"where you may work ({b.have('work_countries')})"
    if q.options and not pick_yes_no(q.options, may):
        return _choice(q, _status_option(q.options, may), source)
    return _yes_no(q, may, source)


def _sponsorship(b: Book, q: Question) -> Result:
    may = b.may_work(_asked_country(b, q))
    if may is None:
        return NEEDS
    return _yes_no(q, not may, f"where you may work ({b.have('work_countries')})")


def _work_status(b: Book, q: Question) -> Result:
    home = country_in(b.have("citizenship"))
    if not home or home != _asked_country(b, q):
        return NEEDS
    if q.options and not any(re.search(r"\bcitizen", o, re.I) for o in q.options):
        return _choice(q, _status_option(q.options, True), f"where you may work ({b.have('work_countries')})")
    return _choice(q, next((o for o in q.options if re.search(r"\bcitizen", o, re.I) and not re.search(r"non-?citizen|not a citizen", o, re.I) and country_in(o) in ("", home)), None), "your citizenship") if q.options else _fact(f"{b.have('citizenship')} citizen", "your citizenship")


def _citizen_of(b: Book, q: Question) -> Result:
    asked, mine = country_in(core(q.label)), country_in(b.have("citizenship"))
    if re.search(r"\b(?:list|which|each)\b", core(q.label), re.I):
        return NEEDS
    return _yes_no(q, asked == mine, "your citizenship") if asked and mine else NEEDS


def _nationality(b: Book, q: Question) -> Result:
    value = b.have("citizenship")
    if not value:
        return NEEDS
    if re.search(r"outside|other than|another|additional|second|dual|export", q.label, re.I):
        return NEEDS
    name = country_in(value)
    if q.options:
        return _choice(q, pick_country(q.options, value, name.title(), COUNTRIES.get(name, ("",))[-1].title()))
    return _fact(name.title() if name and "country" in q.label.lower() else value)


def _far(b: Book, q: Question) -> bool:
    """A question about another country, or for a job there: the answers you gave are about work you may do."""
    named = country_in(q.label) or b.country
    return bool(named) and b.may_work(named) is False


_TOWARDS = re.compile(r"\b(?:relocat\w+|mov(?:e|ing)|commut\w+|liv(?:e|ing)|based|located|resid\w+|work\w*|onsite|on-site) (?:to|in|at|near|from|within|out of) (?:the |our )?(?:greater )?([A-Z][A-Za-z.]+(?:[ -][A-Z][A-Za-z.]+)*)")


def _unknown_place(b: Book, q: Question) -> str:
    """'relocate to NYC or Santa Barbara': a place that is neither yours nor one known here, so nothing you said covers it."""
    text = straight(q.label)
    if cities_in(text) or country_in(text):
        return ""
    for name in _TOWARDS.findall(text):
        if plain(name) not in (plain(b.have("state")), "india", "office", "hq", "headquarters") and not _names(b.job.get("company", ""), name) and not re.match(r"(?:Office|HQ|Hybrid|Mode|Person|Shift|WFO|WFH|This|Our|The)\b", name):
            return name
    return ""


def _places(b: Book, q: Question) -> set[str]:
    return cities_in(q.label) or cities_in(b.job.get("location", ""))


def _relocate(b: Book, q: Question) -> Result:
    if q.kind in ("text", "long") and re.search(r"where|which|office\(s\)", q.label, re.I) or _far(b, q) or _unknown_place(b, q):
        return NEEDS
    here = b.have("city")
    if same_city(here, _places(b, q)):
        mine = next((o for o in q.options if not re.search(r"\b(?:different|another|other|outside|not|would|relocating|open)\b", o, re.I) and re.search(r"\blocal\b|\b(?:already|currently|i am|i'm) (?:based|liv\w+|located|resid\w+|in)\b|\bi live in\b", straight(o), re.I)), None)
        if mine:
            return _choice(q, mine, f"you live in {here}")
    said = b.have("relocate")
    if said not in ("Yes", "No") or re.search(r"support|assistance", q.label, re.I):
        return NEEDS
    return _yes_no(q, said == "Yes", "your profile")


def _office(b: Book, q: Question) -> Result:
    if b.have("office") not in ("Yes", "No") or _far(b, q) or _unknown_place(b, q) or re.search(r"contract\b|over ?time", q.label, re.I) or RULE["shifts"].search(q.label) and b.have("shifts") != "Yes":
        return NEEDS
    away = bool(_places(b, q)) and not same_city(b.have("city"), _places(b, q))
    if q.options and b.have("office") == "Yes" and not pick_yes_no(q.options, True):
        here = [o for o in q.options if re.match(r"\W*yes\b", o, re.I) and re.search(r"already|\blocal|based|live", o, re.I)]
        return _choice(q, here[0], f"you live in {b.have('city')}") if _places(b, q) and not away and len(here) == 1 else NEEDS
    if b.have("office") == "Yes" and away and b.have("relocate") != "Yes":
        return NEEDS
    return _yes_no(q, b.have("office") == "Yes", "your profile" + (", which says you would move" if away and b.have("office") == "Yes" else ""))


def _travel(b: Book, q: Question) -> Result:
    return NEEDS if re.search(r"contract|over ?time|international|abroad|overseas", q.label, re.I) or _far(b, q) else _standing(b, q, "travel")


def _shifts(b: Book, q: Question) -> Result:
    # hours named by the clock are for you to judge, unless they are plainly at night
    named = re.search(r"\d ?(?:a\.?m|p\.?m)\b", q.label, re.I) and not re.search(r"night|rotat|24 ?[/x] ?7", q.label, re.I)
    return NEEDS if named or _far(b, q) else _standing(b, q, "shifts")


def _commute(b: Book, q: Question) -> Result:
    if not b.have("city") or not _places(b, q):
        return NEEDS
    return _yes_no(q, True, f"you live in {b.have('city')}") if same_city(b.have("city"), _places(b, q)) else NEEDS


def _timezone(b: Book, q: Question) -> Result:
    if country_in(b.have("country")) != "india":
        return NEEDS
    return _choice(q, next((o for o in q.options if re.search(r"5:30|\bIST\b|india|kolkata", o, re.I)), None), "where you live") if q.options else _fact("Indian Standard Time (UTC+5:30)", "where you live")


def _embargo(b: Book, q: Question) -> Result:
    mine = {country_in(b.have("citizenship")), country_in(b.have("country"))}
    if mine != {"india"}:
        return NEEDS
    return _choice(q, pick(q.options, "None of the above", "None", "No", "Not applicable"), "your citizenship and where you live") if q.options else _yes_no(q, False, "your citizenship and where you live")


def _lives_in(b: Book, q: Question) -> Result:
    city, state, country = (b.have(k) for k in ("city", "state", "country"))
    if not city:
        return NEEDS
    asks = re.search(r"^(?:.*[.?!]\s*)?(?:do|are|is|will|have|can)\b", core(q.label), re.I) and not re.search(r"\b(?:where|which|what)\b", core(q.label), re.I)
    if q.options and not pick_yes_no(q.options, True):
        return _choice(q, pick_place(q.options, city, state, country), "where you live")
    if not asks and q.kind != "yesno" and not q.options:
        if state and re.search(r"\b(?:which|what) (?:\w+ )?(?:state|province)\b", q.label, re.I) and not re.search(r"\bcity\b|\bcountry\b", q.label, re.I):
            return _fact(state)
        return NEEDS if country_in(q.label) not in ("", country_in(country)) else _city(b, q)
    ask = core(q.label)
    of_job = re.search(r"(?:city|location|area|place|where)\b[^?]{0,25}\b(?:this|the) (?:role|position|job)", ask, re.I)
    named, there = cities_in(ask) or (cities_in(b.job.get("location", "")) if of_job else set()), country_in(ask)
    if same_city(city, named) or (state and plain(state) in plain(q.label)):
        return _yes_no(q, True, "where you live")
    if named or there:
        yes = not named and there == country_in(country)
        if not yes and q.options and sum(bool(re.match(r"\W*no\b", o, re.I)) for o in q.options) > 1:
            return NEEDS
        return _yes_no(q, yes, "where you live")
    return NEEDS


def _two_in_one(b: Book, q: Question) -> Result | None:
    """'What is your current pay, and what is your notice period?': both, or it waits for you."""
    if q.options or q.kind not in ("text", "long") or not re.search(r"\band\b|[&/,|]", q.label):
        return None
    text = straight(q.label)
    asked = [(name, rule) for name, rule in (("current_pay", r"current (?:ctc|salary|compensation|pay)"), ("expected_pay", r"expected (?:ctc|salary|compensation|pay)"), ("notice", r"notice period")) if re.search(rule, text, re.I)]
    if len(asked) < 2:
        return None
    parts = [(name, RULES[name](b, Question(q.id, {"current_pay": "Current CTC", "expected_pay": "Expected CTC", "notice": "Notice period"}[name], "text", True))) for name, _ in asked]
    if any(r[1] != "fact" for _, r in parts):
        return NEEDS
    return _fact(" ".join(f"{ {'current_pay': 'Current pay', 'expected_pay': 'Expected pay', 'notice': 'Notice period'}[n]}: {str(r[0]).rstrip('.')}." for n, r in parts))


BARE = re.compile(r"\b(?:only|just) (?:in )?(?:numbers|digits|figures|numeric)|\b(?:numbers?|digits|figures|numeric(?: values?)?) only\b", re.I)


def _pay(kind: str) -> Callable[[Book, Question], Result]:
    def answer(b: Book, q: Question) -> Result:
        text = f"{q.label} {q.help}"
        if country_in(text) not in ("", "india") or re.search(r"\$|€|£|\b(?:usd|eur|gbp|sar|aed|sgd|cad|aud|qar|myr|jpy|chf)\b|hourly|per hour|range aligned", text, re.I) or (b.country and b.country != "india"):
            return NEEDS  # pay in another country's money is yours to name
        if q.kind == "yesno" or re.search(r"\bthousands?\b", q.label, re.I):  # the whole year in thousands, or what is left over the lakhs? Forms mean both
            return NEEDS
        monthly = bool(re.search(r"month|stipend", q.label, re.I)) and not re.search(r"annual|year", q.label, re.I)
        if kind == "expected" and (b.intern or re.search(r"stipend", text, re.I)):
            value = b.have("expected_stipend")
            if not value or q.options:
                return NEEDS
            year = float(value) * 12
            if re.search(r"lakh|lpa|lacs?\b", text, re.I):
                return _fact(f"{year / 100000:g}", "your stipend over a year")
            if re.search(r"annual|per annum|per year|yearly", text, re.I) and not monthly:
                return _fact(str(round(year)) if q.kind == "number" or BARE.search(text) else f"₹{round(year):,} a year", "your stipend over a year")
            return _fact(value if q.kind == "number" or BARE.search(text) else f"₹{int(float(value)):,} a month")
        value = b.have("current_ctc" if kind == "current" else "expected_ctc")
        if not value:
            return NEEDS
        lakhs = float(value)
        if lakhs == 0 and q.kind != "number" and not q.options and not re.search(r"lakh|lpa|lacs?\b|\binr\b", text, re.I):
            return _fact("Not applicable, I am a student" if profile.studying(b.me) else "Not applicable, I am not working now")
        if q.options:
            return _choice(q, pick_number(q.options, lakhs))
        if re.search(r"lakh|lpa|lacs?\b", text, re.I):
            return _fact(value)
        if monthly:
            return _fact(str(round(lakhs * 100000 / 12)))
        if q.kind == "number" or re.search(r"\binr\b|rupees|₹", text, re.I) or BARE.search(text):
            return _fact(str(round(lakhs * 100000)))
        return _fact(f"₹{value} lakh a year")

    return answer


def _both_pay(b: Book, q: Question) -> Result:
    now, hope = b.have("current_ctc"), b.have("expected_ctc")
    return _fact(f"Current: {'none, I am a student' if float(now) == 0 and profile.studying(b.me) else f'₹{now} lakh a year'}. Expected: ₹{hope} lakh a year.") if now and hope else NEEDS


def _notice(b: Book, q: Question) -> Result:
    value = b.have("notice_days")
    if not value:
        return NEEDS
    if q.kind == "yesno":
        return _yes_no(q, False, "you have no notice to serve") if value == "0" else NEEDS
    days = float(value)
    if q.options:
        unit = 7.0 if re.search(r"week", q.label, re.I) else 30.0 if re.search(r"month", q.label, re.I) else 1.0
        start = _start_day(b)
        if days == 0 and start and re.search(r"start date|when (?:can|could)|\bto join\b", re.sub(r"\([^)]*\)", " ", q.label), re.I):
            return _choice(q, pick_number(q.options, (start - date.today()).days, unit), f"your start date, {start.day} {start:%B %Y}")
        chosen = pick_number(q.options, days, unit)
        if days == 0 and start and start > date.today() + timedelta(days=14):  # nothing to serve, but "immediate" would say more than that
            return _choice(q, chosen, f"you have no notice to serve, but you start on {start.day} {start:%B %Y}: check that this option is right", "draft")
        return _choice(q, chosen)
    if q.kind == "number" or re.search(r"\(?(?:in|number of) (?:days|weeks|months)", q.label, re.I):
        per = 7 if re.search(r"week", q.label, re.I) else 30 if re.search(r"month", q.label, re.I) else 1
        return _fact(str(round(days / per)))
    start = _start_day(b)
    if days == 0 and start and start > date.today() + timedelta(days=14):
        return _fact(f"No notice period. I can start on {start.day} {start:%B %Y}.")
    return _fact("None, I can join immediately" if days == 0 else f"{round(days)} days")


def _start_day(b: Book, asked: str = "") -> date | None:
    value = b.have("intern_start" if b.intern or re.search(r"\binternship\b", asked, re.I) else "fulltime_start")
    try:
        return max(datetime.strptime(value, "%Y-%m-%d").date(), date.today()) if value else None
    except ValueError:
        return None


def _start(b: Book, q: Question) -> Result:
    day = _start_day(b, q.label)
    if not day:
        return NEEDS
    away = (day - date.today()).days
    limit = re.search(r"within (?:the next )?(\d+) (day|week|month)", q.label, re.I)
    if re.search(r"\bend date|until when|duration", q.label, re.I):
        return NEEDS
    if limit and q.kind in ("text", "long") and re.search(r"^(?:can|could|will|are)\b", straight(q.label), re.I):
        soon = away <= int(limit.group(1)) * UNIT[limit.group(2).lower()]
        return _fact(f"{'Yes' if soon else 'No'}, I can start on {day.day} {day:%B %Y}", "your start date")
    if limit and (q.kind == "yesno" or pick_yes_no(q.options, True)):
        soon = away <= int(limit.group(1)) * UNIT[limit.group(2).lower()]
        return _yes_no(q, soon, f"your start date, {day.day} {day:%B %Y}")
    per = re.search(r"\(?in (day|week|month)s?\)?", q.label, re.I)
    if q.kind == "number" or per and not q.options:
        return _fact(str(round(away / UNIT[per.group(1).lower()] if per else away)), f"your start date, {day.day} {day:%B %Y}") if per else NEEDS
    if q.options:
        return _choice(q, pick_yes_no(q.options, away <= 14) if {o.lower() for o in q.options} <= {"yes", "no"} else pick_number(q.options, away), f"your start date, {day.day} {day:%B %Y}")
    if q.kind == "date":
        return _fact(day.isoformat())
    if q.kind == "yesno":
        return _yes_no(q, away <= 14, "your start date")
    return _fact(f"{day.day} {day:%B %Y}" if away > 7 else "Immediately")


def _years(b: Book, q: Question) -> Result:
    """Years of work. For one skill it is a draft: what you built is yours to count."""
    years = b.years()
    if years is None or re.search(r"\bdriv(?:e|ing)\b|licen[cs]ed|lived|resid|current (?:company|role|organi[sz]ation|employer|position)", q.label, re.I):
        return NEEDS
    if q.kind == "long" and not re.search(r"\byears?\b|\bhow (?:much|long)\b|\btotal\b|\boverall\b", q.label, re.I):
        return NEEDS  # it asks what the experience is, not how long it was
    named = skills.find(q.label)
    shown = str(int(years)) if years == int(years) else str(years)
    threshold = re.search(r"(\d+)\s*\+?\s*(?:or more\s*)?(?:-\s*\d+\s*)?years", q.label, re.I)
    if q.kind == "yesno" or {o.lower() for o in q.options} == {"yes", "no"}:
        return _yes_no(q, years >= float(threshold.group(1)), f"you have {shown} years of full-time work") if threshold else NEEDS
    if q.options:
        own = next((o for o in q.options if re.search(r"academic|personal project|coursework|self-?taught|own projects", o, re.I)), None)
        if years == 0 and own and named and all(b.knows(n) for n in named):
            return _choice(q, own, "; ".join(f"{n}: {b.knows(n)}" for n in named[:3]), "draft")
        low = (pick(q.options, "Fresher", "No experience", "0") or next((o for o in q.options if re.match(r"\W*(?:i (?:have|do not have|don'?t have) )?(?:none\b|(?:no|any)\b[^,;]{0,60}\bexperience\b)", o, re.I)), None)) if years == 0 else None
        chosen = low or pick_number(q.options, years)
        return _choice(q, chosen, "your years of work", "draft" if named else "fact")
    beside = re.search(r"\.months$", q.id, re.I)
    if beside or re.fullmatch(r"(?:work|total)?experience", q.id, re.I):  # one box for the full years, and one beside it for the months above them
        return _fact(str(round(years % 1 * 12) if beside else int(years)), "your years of work")
    unit = re.search(r"\(?\bin (years|yrs|months)\b\)?", q.label, re.I)
    if unit:  # "Experience in years" wants the number and no words
        shown = str(round(years * 12)) if unit.group(1).lower() == "months" else shown
        return _fact(shown, "your years of work") if not named else (shown, "draft", "your years of work")
    if named or re.search(r"\bin\b|\bwith\b|leading|remote", q.label, re.I) and q.kind != "number":
        proof = [f"{n}: {b.knows(n)}" for n in named if b.knows(n)]
        return (f"{shown} years professionally" + ("; I have used it in my own projects" if proof else "") if q.kind != "number" else shown, "draft", "; ".join(proof) or "your years of work")
    return _fact(shown, "your years of work")


def _has_experience(b: Book, q: Question) -> Result:
    """'Do you have experience with X?' A draft with its proof, except where a number of years settles it."""
    threshold = re.search(r"(\d+)\s*\+?\s*(?:or more\s*)?(?:-\s*\d+\s*)?years?", q.label, re.I)
    years = b.years()
    if threshold and years is not None and years < float(threshold.group(1)):
        return _yes_no(q, False, f"it asks for {threshold.group(0)}, and you have {int(years) if years == int(years) else years} of full-time work")
    named = skills.find(core(q.label))
    known = [(n, b.knows(n)) for n in named]
    if q.kind == "many" and q.options and not re.search(PROFESSIONAL, q.label, re.I):
        seen = {o: [n for n in skills.find(o) if b.knows(n)] for o in q.options}
        chosen = [o for o, names in seen.items() if names and len(names) == len(skills.find(o))]
        return (chosen, "draft", "; ".join(f"{n}: {b.knows(n)}" for o in chosen for n in seen[o][:1])) if chosen else NEEDS
    if not named:
        return NEEDS
    seen = [f"{n}: {where}" for n, where in known if where]
    left = [w for w in re.findall(r"[a-z][a-z'-]+", skills.without(core(q.label)).lower()) if w not in PLAIN_WORDS]
    either = bool(seen) and re.search(r"\bor\b", core(q.label)) and not re.search(r"\band\b", core(q.label))  # 'Java or Scala?': one of them is a yes
    if (len(seen) == len(named) or either) and not left and (not q.options or pick_yes_no(q.options, True)):
        value, _, _ = _yes_no(q, True, "")
        if q.kind in ("text", "long"):
            value = "Yes. " + " ".join(_first_person(b, n) for n, where in known if where)
        return value or "", "draft", "; ".join(seen[:4])
    return "", "needs", ("What you can show: " + "; ".join(seen[:4])) if seen else "Nothing on your CV or GitHub shows this"


PROFESSIONAL = r"production|professional|enterprise|customers?|real users|clients?|\bled\b|managed"
PLAIN_WORDS = set("""do does did you have has had any a an the your with in on of to and or for using use used at is are experience experienced hands-on hands working work worked knowledge familiar familiarity building build built development
developing developed develop programming coding code writing written strong good basic prior previous some projects project skills skill ever been can comfortable proficient such as like language languages backend frontend front-end back-end software
applications application apps app tools tool frameworks framework technologies technology if yes briefly please describe relevant practical through from personal academic""".split())


def _first_person(b: Book, name: str) -> str:
    shown = b.shown.get(name)
    if shown and shown["level"] == 3:
        return f"I used {name} in {' and '.join(shown['projects'][:2])}."
    return f"{name} is on my CV."


def _languages(b: Book, q: Question) -> Result:
    mine = [n for n in skills.ALL if skills.GROUP[n] == "Language" and b.knows(n)]
    mine.sort(key=lambda n: (-(b.shown.get(n, {}).get("level", 0)), -len(b.shown.get(n, {}).get("projects", [])), n not in b.claimed))
    most = re.search(r"up to (\d+)", q.label)
    if re.search(PROFESSIONAL, q.label, re.I):
        return "", "needs", "What you can show from your own projects: " + ", ".join(mine[:6])
    if re.search(r"script", q.label, re.I):
        mine = [n for n in mine if n in {"Python", "JavaScript", "Bash", "PowerShell", "Ruby", "Perl", "PHP", "Lua", "TypeScript"}]
    if re.search(r"strongest|primary|main|favou?rite|\blanguage\b(?!s)", q.label, re.I) and not q.options:
        mine = mine[:1]
    if q.options:
        chosen = list(dict.fromkeys(o for n in mine for o in [pick(q.options, n)] if o))
        count = 1 if q.kind == "choice" else int(most.group(1)) if most else 6
        return (_as_kind(q, chosen[0]) if count == 1 else chosen[:count], "draft", "the languages in your projects, most used first") if chosen else NEEDS
    return (", ".join(mine[: int(most.group(1)) if most else 7]), "draft", "the languages in your projects, most used first") if mine else NEEDS


def _skills_list(b: Book, q: Question) -> Result:
    asked = re.search(r"\b(?:top|best|main|key|primary)? ?(\d{1,2}|three|five|ten)\b", q.label, re.I)
    many = {"three": 3, "five": 5, "ten": 10}.get(asked.group(1).lower()) or int(asked.group(1)) if asked else 10
    fits = [h["name"] for h in (b.job.get("fit") or {}).get("have", [])]
    have = (fits + [s for s in b.claimed if s not in fits])[: max(1, min(many, 12))]
    return (", ".join(have), "draft", "the skills this job asks for that you can show, then the others on your CV" if fits else "the skills on your CV") if have and not q.options else NEEDS


def _company(b: Book, q: Question) -> Result:
    last = b.have("current_company")
    either = re.search(r"previous|last|recent|latest|/", q.label, re.I)
    ended = not any(re.search(r"present|current|now", j["dates"], re.I) for j in b.cv.get("experience") or [])
    if profile.studying(b.me) and ended and not either:
        return _fact(f"Student at {b.have('school')}", "you are a student")
    return _fact(last)


def _title(b: Book, q: Question) -> Result:
    either = re.search(r"previous|last|recent|latest|/", q.label, re.I)
    ended = not any(re.search(r"present|current|now", j["dates"], re.I) for j in b.cv.get("experience") or [])
    if profile.studying(b.me) and ended and not either:
        return _fact("Student", "you are a student")
    return _fact(b.have("current_title"))


def _past_job(b: Book, q: Question) -> Result:
    """A row in a form's list of past jobs. The CV tells them in full, so only what the form insists on is filled in, from the latest of them."""
    if not q.required:
        return "", "skip", "optional, and your CV says it"
    last = next(iter(b.cv.get("experience") or []), None)
    asked = next((k for k, words in (("company", r"company|employer|organi[sz]ation"), ("title", r"title|designation|role|position"), ("place", r"location|place|city")) if re.search(words, q.label, re.I)), "")
    return _fact(last[asked], "the latest job on your CV") if last and asked and not q.id.lower().startswith("education") else NEEDS


def _worked_here(b: Book, q: Question) -> Result:
    who = company_key(b.job.get("company", ""))
    past = [company_key(j["company"]) for j in b.cv.get("experience") or []] + [company_key(b.have("current_company"))]
    if not who:
        return NEEDS
    worked = any(p and (p == who or who in p.split() or p in who.split()) for p in past)
    if worked:
        return NEEDS  # the dates and the role are yours to give
    if q.options and not pick_yes_no(q.options, False):
        return _choice(q, pick(q.options, "Not applicable", "N/A", "None", "Never", "I have never"), "your work history")
    if q.kind in ("text", "long") and _ORDERS.search(straight(q.label)):
        return _fact("N/A", "your work history")
    return _yes_no(q, False, "your work history")


def _applied_before(b: Book, q: Question) -> Result:
    who = company_id(b.job.get("company", ""))
    rows = db.query("SELECT j.company FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.state='submitted'")
    before = any(company_id(r["company"]) == who for r in rows)
    value, state, _ = _yes_no(q, before, "")
    return (value, "fact" if before else "draft", "your applications here" if before else f"no application to {b.job.get('company') or 'them'} is recorded here") if state == "fact" else NEEDS


def _post_grad(b: Book, q: Question) -> Result:
    """A second degree. Who studies for the first has none."""
    if not b.have("degree") or re.search(r"\b(?:m\.? ?tech|m\.? ?sc?|mca|mba|m\.? ?e|master|ph\.? ?d|pgd\w*|post)", b.have("degree"), re.I):
        return NEEDS
    if q.kind == "yesno":
        return _yes_no(q, False, "your degree")
    if not q.required:
        return "", "skip", "you have no second degree"
    if q.options:
        return _choice(q, next((o for o in q.options if re.search(r"not applicable|^n/?a$|^none$|no post", o, re.I)), None), "you have no second degree")
    return _fact("Not applicable", "you have no second degree") if q.kind in ("text", "long") else NEEDS


def _phone_type(b: Book, q: Question) -> Result:
    """Numbers of ten digits that begin with 6 to 9 are mobiles in India. Of others that cannot be told."""
    sure = re.fullmatch(r"(?:91|0)?[6-9]\d{9}", re.sub(r"\D", "", str(b.me.get("phone", ""))))
    said = next((o for o in q.options if re.search(r"\b(?:mobile|cell(?:ular)?|smart ?phone)\b", o, re.I)), None) if q.options else "Mobile"
    return _choice(q, said, "your number", "fact" if sure else "draft") if q.options else (said, "fact" if sure else "draft", "your number")


def _heard(b: Book, q: Question) -> Result:
    """The truth: the posting was found on the company's own careers page."""
    if q.kind == "yesno":
        return NEEDS
    if q.options:
        named = re.compile(r"college|universit|campus|alumni|linked ?in|indeed|glass ?door|naukri|instagram|facebook|twitter|\bx\b|youtube|tiktok|referr|recruiter|event|fair|friend", re.I)
        open_ = [o for o in q.options if not named.search(o)]
        chosen = next((o for o in open_ if re.search(r"\b(?:careers?|jobs?) ?(?:page|site|website|portal)\b|\bcompany (?:web ?site|page)|\bour (?:web ?site)", o, re.I)), None) or next((o for o in open_ if _names(b.job.get("company", ""), o) and re.search(r"web ?site|page|\.(?:com|co|in|io|org|net|ai)\b", o, re.I)), None)
        chosen = chosen or pick(open_, "Company website", "Careers page", "Company careers page", "Company career page", "Career site", "Corporate website", "Job board", "Job boards", "Online job board", "Other job board", "Other job boards", "Internet search", "Online search", "Other")
        chosen = chosen or next((o for o in open_ if re.search(r"careers? (?:page|site|website)|web\s?site|job (?:board|site|portal)", o, re.I)), None)
        return _choice(q, chosen, "it was found on their careers page")
    return _fact("Your careers page", "it was found on their careers page")


def _relatives(b: Book, q: Question) -> Result:
    if b.have("relatives") != "No" or {o.lower() for o in q.options} == {"true", "false"}:
        return NEEDS
    if q.options and not pick_yes_no(q.options, False):
        return _choice(q, next((o for o in q.options if re.search(r"don'?t have|do not have|none|no\b", o, re.I)), None))
    if q.kind in ("text", "long") and re.search(r"name|who", q.label, re.I):
        return _fact("No" if re.search(r"^do|^are|^have", q.label, re.I) else "N/A")
    return _yes_no(q, False, "your profile")


def _referral(b: Book, q: Question) -> Result:
    return ("", "skip", "no one referred you, as far as is known here") if not q.required else NEEDS


def _follow_up(b: Book, q: Question) -> Result:
    if not q.required:
        return "", "skip", "it depends on the question before it"
    value = pick(q.options, "N/A", "Not applicable", "None") if q.options else "N/A"
    return (_as_kind(q, value), "draft", "it depends on the question before it") if value else NEEDS


def _voluntary(b: Book, q: Question) -> Result:
    low = q.label.lower()
    if not q.options and re.fullmatch(r"\W*(?:(?:your|full|print(?:ed)?|signature|employee|applicant'?s?) )*name\W*", low):  # the American form on disabilities wants them even beside "I do not want to answer"
        return _fact(f"{b.have('first_name')} {b.have('last_name')}".strip(), "your name, which this form wants beside that answer")
    if not q.options and re.fullmatch(r"\W*(?:(?:today'?s|current|signature) )*date\W*", low):
        return _fact(date.today().isoformat() if q.kind == "date" else f"{date.today().day} {date.today():%B %Y}", "today")
    for key, rule in (("pronouns", r"pronoun"), ("gender", r"\bgender\b|\bsex\b"), ("disability", r"disab")):
        if b.have(key) and re.search(rule, low) and "trans" not in low:
            if key == "disability":
                return _yes_no(q, b.have(key) == "Yes", "your profile")
            if not q.options:
                return _fact(b.have(key))
            chosen = pick(q.options, b.have(key), *{"male": ("Man", "Male"), "female": ("Woman", "Female"), "he/him": ("He/Him/His", "He")}.get(b.have(key).lower(), ()))
            if chosen:
                return _choice(q, chosen)
    out = next((o for o in q.options if DECLINE.search(o)), None)
    if out:
        return _as_kind(q, out), "decline", "you have not chosen to share this"
    if not q.required:
        return "", "skip", "you have not chosen to share this"
    if not q.options:
        return "Prefer not to say", "decline", "you have not chosen to share this"
    return NEEDS


def _consent(kind: str) -> Callable[[Book, Question], Result]:
    def answer(b: Book, q: Question) -> Result:
        standing = {"ai_recording": "ai_recording", "background_check": "background_check"}.get(kind)
        if standing and b.have(standing):
            return _yes_no(q, b.have(standing) == "Yes", "your profile") if pick_yes_no(q.options, b.have(standing) == "Yes") or not q.options else NEEDS
        if kind == "marketing":
            no = pick_yes_no(q.options, False) or next((o for o in q.options if re.search(r"do not|don'?t|disagree|decline", o, re.I)), None)
            if not q.required:
                return "", "skip", "optional, and only for messages from them"
            if no:
                return _choice(q, no, "it is only for messages from them")
            if len(q.options) != 1:
                return "", "needs", "It is only about messages from them, so No should do no harm."
        if not q.required and kind != "truth":
            return "", "skip", "optional"
        if q.kind in ("text", "long"):
            return "", "needs", "They ask you to sign this yourself."
        agree = q.options[0] if len(q.options) == 1 else next((o for o in q.options if re.search(r"agree|acknowledg|confirm|consent|accept|yes|true|understand|certify|by (?:checking|submitting|ticking)", o, re.I) and not re.search(r"\bnot\b|n't|disagree|decline", o, re.I)), None)
        value = _as_kind(q, agree) if q.options else (True if q.kind == "tick" else "Yes" if q.kind == "yesno" else "")
        if not value:
            return NEEDS
        if b.ticks and kind == "privacy":
            return value, "fact", "you agree to privacy notices automatically"
        return "", "consent", "Only you can agree to this."  # nothing is chosen for you, not even as a suggestion

    return answer


def _dates_ok(b: Book, q: Question) -> Result:
    """'Can you commit to June 7 to August 13, 2027?' Your start date can say no; only you can say yes."""
    return NEEDS


def _clearance(b: Book, q: Question) -> Result:
    if country_in(b.have("citizenship")) != "india" or re.search(r"\b(?:able|eligible|willing|obtain)\b", q.label, re.I):
        return NEEDS
    if q.kind == "yesno":
        return _yes_no(q, False, "an Indian citizen holds no such clearance")
    never = [o for o in q.options if not re.search(r"\bbut\b|expired|previous|former|\bheld a\b|inactive|lapsed", o, re.I) or re.search(r"never", o, re.I)]
    return _choice(q, pick_yes_no(never, False) or pick(never, "None", "No clearance", "Not applicable", "Never held", "I do not hold", "I have never"), "an Indian citizen holds no such clearance") if q.options else NEEDS


def _currency(b: Book, q: Question) -> Result:
    return _choice(q, next((o for o in q.options if o.startswith("INR")), None), "the money your pay is given in") if b.country == "india" else NEEDS


def _english(b: Book, q: Question) -> Result:
    said = b.have("english")
    if not said or q.kind == "many" or re.search(r"in addition to|other than|\b(?:hindi|german|french|spanish|japanese|kannada|tamil|telugu|marathi|bengali|arabic|mandarin|chinese|dutch|italian|portuguese|korean)\b", q.label, re.I):
        return NEEDS
    if q.kind == "yesno" or {o.lower() for o in q.options} == {"yes", "no"}:
        rank = {"Basic": 1, "Conversational": 2, "Fluent": 3, "Native": 4}[said]
        asked = next((n for n, words in ((4, r"native|mother tongue|\bc2\b"), (3, r"fluen|advanced|proficien|professional|upper[- ]intermediate|excellent|\bb2\b|\bc1\b"), (2, r"intermediate|conversational|\bgood\b|\bb1\b"), (1, r"basic|elementary")) if re.search(words, q.label, re.I)), 0)
        asked = asked or (2 if re.fullmatch(r"(?:do|can) you speak english", straight(q.label).strip(" ?."), re.I) else 0)
        return _yes_no(q, True, f"your English: {said.lower()}") if asked and rank >= asked else NEEDS
    if not q.options:
        return _fact(said)
    alone = [o for o in q.options if not re.search(r"spanish|hindi|german|french|japanese|chinese|portuguese", o, re.I)]
    order = {"Native": ["Native", "Proficient", "Fluent", "Advanced"], "Fluent": ["Fluent", "Advanced", "Proficient", "Professional"], "Conversational": ["Conversational", "Intermediate", "Good"], "Basic": ["Basic", "Beginner"]}[said]
    return _choice(q, pick(alone, *order))


def _work_links(b: Book, q: Question) -> Result:
    links = [x for x in [b.have("portfolio"), b.have("github"), *(p.get("url", "") for p in b.job.get("chosen_projects") or [])] if x][:4]
    if q.kind == "url":
        return _fact(links[0] if links else "", "your profile")
    return ("\n".join(links), "draft" if len(straight(q.label)) > 80 else "fact", "your GitHub and the projects chosen for this job") if links else NEEDS


def _summary(b: Book, q: Question) -> Result:
    return (profile.headline(b.me) + ".", "draft", "your education") if profile.headline(b.me) else NEEDS


def _project(b: Book, q: Question) -> Result:
    """'Describe something you built': your own words about the project that fits the question best."""
    versions = bank.wordings(github.stored().get("user", ""))
    if not versions or q.options:
        return NEEDS
    names = list(versions)
    texts = [" ".join([w.title, *(x for v in versions[n] for x in v.bullets)]) for n in names for w in versions[n][:1]]
    asked = set(skills.with_implied(skills.find(core(q.label))))
    corpus = match.Corpus(texts)
    liking = corpus.vector(core(q.label))
    chosen = [p["repo"].lower() for p in b.job.get("chosen_projects") or []]
    def worth(i: int) -> float:
        shared = asked & set(skills.with_implied(skills.find(texts[i])))
        return (len(shared) / len(asked) if asked else 0) + corpus.alike(liking, corpus.vector(texts[i])) + (0.15 if names[i] in chosen else 0)
    best = max(range(len(names)), key=worth)
    shared = asked & set(skills.with_implied(skills.find(texts[best])))
    if asked and len(shared) < len(asked) / 2 or not asked and worth(best) < 0.12:
        return NEEDS
    words = next((v for v in versions[names[best]] if v.approved), versions[names[best]][0])
    return f"{tex.plain(words.title)}. " + " ".join(tex.plain(x).rstrip(".") + "." for x in words.bullets), "draft", f"your own words about {words.name}; make them answer the question"


RULES: dict[str, Callable[[Book, Question], Result]] = {
    "first_name": _text("first_name"), "last_name": _text("last_name"), "full_name": _full_name, "preferred_name": _preferred, "email": _text("email"), "phone": _text("phone"), "phone_type": _phone_type, "linkedin": _text("linkedin"), "github": _text("github"),
    "project": _project, "portfolio": lambda b, q: _fact(b.have("portfolio")) if b.have("portfolio") else (_fact(b.have("github"), "your GitHub, as you have no other site") if q.required or re.search(r"git\s?hub", q.label, re.I) else ("", "skip", "you have no website in your profile")),
    "codeforces": _text("codeforces"), "codechef": _text("codechef"), "leetcode": _text("leetcode"), "work_links": _work_links,
    "city": _city, "country": _country, "state": _state, "pincode": _pincode, "address": _text("address"), "city_state": lambda b, q: _fact(", ".join(x for x in (b.have("city"), b.have("state")) if x)) if b.have("city") else NEEDS,
    "post_grad": _post_grad, "school": _school, "degree": _degree, "field": _field, "graduation": _graduation, "study_start": lambda b, q: _fact(b.have("study_start")[:4]), "cgpa": _cgpa, "twelfth": _text("twelfth"), "tenth": _text("tenth"), "backlogs": _text("backlogs"),
    "highest_education": _highest, "rising": _rising, "enrolled": _enrolled, "school_other": lambda b, q: _fact(b.have("school")),
    "authorized": _authorized, "sponsorship": _sponsorship, "citizen_of": _citizen_of, "nationality": _nationality, "work_status": _work_status, "address_city": _text("city"), "address_state": _state, "address_country": _country, "address_code": _text("pincode"), "timezone": _timezone, "address_more": lambda b, q: ("", "skip", "the first line holds it all") if not q.required else NEEDS, "clearance": _clearance, "time_limited": lambda b, q: _yes_no(q, False, "your citizenship") if b.may_work(country_in(q.label) or b.country) and country_in(b.have("citizenship")) == (country_in(q.label) or b.country) else NEEDS,
    "relocate": _relocate, "commute": _commute, "embargo": _embargo,
    "lives_in": _lives_in, "office": _office, "shifts": _shifts, "travel": _travel,
    "expected_pay": _pay("expected"), "current_pay": _pay("current"), "both_pay": _both_pay, "variable_pay": lambda b, q: _fact("0" if q.kind == "number" else "None") if b.have("current_ctc") == "0" and not re.search(r"expect", q.label, re.I) and q.kind != "yesno" else _yes_no(q, False, "you are not working now") if b.have("current_ctc") == "0" and q.kind == "yesno" else NEEDS,
    "offers": lambda b, q: _standing(b, q, "other_offers"), "notice": _notice, "start": _start, "dates_ok": _dates_ok,
    "worked_here": _worked_here, "applied_before": _applied_before, "heard": _heard, "relatives": _relatives, "referral": _referral, "government": lambda b, q: _standing(b, q, "government"), "noncompete": lambda b, q: _standing(b, q, "noncompete"),
    "convicted": lambda b, q: _standing(b, q, "convicted"), "adult": lambda b, q: _standing(b, q, "over_18"), "current_company": _company, "current_title": _title, "past_job": _past_job, "years": _years, "has_experience": _has_experience,
    "currency": _currency, "write_in": lambda b, q: _choice(q, next((o for o in sorted(q.options, key=len) if re.search(r"\benglish\b", o, re.I)), None), "your CV is in English", "draft") if q.options else ("English", "draft", "your CV is in English"), "english": _english, "spoken_languages": _text("languages"), "prog_languages": _languages, "skills_list": _skills_list, "headline": lambda b, q: _fact(profile.headline(b.me), "your education"), "summary": _summary, "follow_up": _follow_up, "voluntary": _voluntary,
    "privacy": _consent("privacy"), "truth": _consent("truth"), "nda": _consent("nda"), "arbitration": _consent("arbitration"), "marketing": _consent("marketing"), "ai_recording": _consent("ai_recording"), "background_check": _consent("background_check"), "statement": _consent("statement"),
}  # fmt: skip
CAREFUL = {"office", "relocate", "shifts", "travel", "authorized", "sponsorship", "lives_in", "commute", "government", "noncompete", "relatives", "convicted", "worked_here", "clearance", "years", "start", "dates_ok", "adult", "citizen_of", "embargo"}
WHY_NEEDED = {
    "legal_name": "Forms need this to match your ID exactly, so type it yourself.", "why": "Say it in your own words. A reader can tell.", "tell_us": "Only you know this. The projects chosen for this job may help.", "dates_ok": "Only you know whether these dates work.", "applied_before": "Have you applied to them outside this program?",
    "human_check": "This checks that a person is applying, so do it yourself.", "conflict": "Only you know this.", "ability": "Read the job's duties, then answer.", "left_before": "Only you know this.", "hours": "These hours are theirs alone, so decide for this job.",
    "skill_rating": "Rate yourself.", "worked_here": "Your work history names this company, so give the details yourself.", "ai_use": "They want to know how you used AI for this application. Answer truthfully.",
}  # fmt: skip


def answer(q: Question, book: Book) -> Answer:
    what = intent(q, book.job.get("company", ""))
    out = Answer(q.id, q.label, q.kind, q.required, q.options, q.help, q.part, what)
    said = saved(q.label, book.job.get("company", "")) if what not in ("resume", "cover_letter", "first_name", "last_name", "full_name", "email", "phone") else None
    if said:
        value: Any = said["answer"]
        if q.options:
            chosen = [o for o in q.options if o in value.split("\n")] or [o for o in [pick(q.options, value)] if o]
            value = (chosen if q.kind == "many" else chosen[0]) if chosen else ""
        elif q.kind == "tick":
            value = value == "Yes"
        if value not in ("", []):
            # A statement you agreed to before is a new agreement each time, unless its words are the same: they are, or it would not be found.
            out.value, out.state, out.source = value, "saved" if said["state"] == "yours" else "draft", "your earlier answer"
            return out
    if not q.required and re.search(r"if different", q.label, re.I):
        out.state, out.source = "skip", "it is asked only if it differs"
        return out
    only = re.match(r"\W*(?:if you(?:'re| are)?|for (?:candidates|applicants|those)|(?P<other>non-)?(?P<who>u\.?s\.?) applicants)\b[^,:?]{0,60}", straight(q.label), re.I)
    if only and only.group("other") is None and re.search(r"\b(?:based|locat|resid|liv|apply|applicants|candidates)", only.group(0), re.I) and not cities_in(only.group(0)):
        there = "united states" if only.group("who") else country_in(only.group(0))
        if there and book.have("country") and there != country_in(book.have("country")) and there != book.country:
            na = pick(q.options, "N/A", "Not applicable") if q.options else "N/A"
            out.value, out.state, out.source = ("", "skip", "it is only for people there") if not q.required else (_as_kind(q, na), "fact", "it is only for people there") if na else NEEDS
            return out
    if what == "resume":
        out.value, out.state, out.source = "cv", "fact", "the CV made for this job"
        return out
    if what == "cover_letter":
        out.value, out.state, out.source = ("letter", "draft", "the letter written for this job") if q.required or book.job.get("letter") else ("", "skip", "optional")
        return out
    rule = RULES.get(what)
    out.value, out.state, out.source = (_two_in_one(book, q) if what in ("current_pay", "expected_pay", "notice") else None) or (rule(book, q) if rule else NEEDS)
    if out.state in ("fact", "draft") and (not _fits(q, out.value, what) or _beside_the_point(q, out.value, what)):
        out.value, out.state, out.source = NEEDS
    if out.state == "fact" and what not in SAFE:
        # someone with no years of work at all has none in any one thing either
        odd = [] if what in ("years", "has_experience") and book.years() == 0 else unusual(q.label, what, book.job.get("company", ""))
        if odd or len(straight(q.label)) > 260:
            why = f"This is not a usual wording ({', '.join(odd[:4])}), so read it." if odd else "This question says more than usual, so read it."
            out.state, out.source = "draft", f"{why} {out.source[:1].upper()}{out.source[1:]}."
    if out.state == "needs":
        if not q.required:
            out.state, out.source = "skip", out.source or "optional, and there is no fact for it"
        else:
            if what in ("skill_rating", "has_experience", "tell_us", "unknown") and not out.source:
                shown = [f"{n} ({book.knows(n).replace('it is ', '')})" for n in skills.find(core(q.label)) if book.knows(n)]
                out.source = "What you can show: " + ", ".join(shown[:4]) + "." if shown else ""
            field_name = {"expected_pay": "expected_ctc", "current_pay": "current_ctc", "notice": "notice_days", "start": "intern_start" if book.intern else "fulltime_start", "authorized": "work_countries", "sponsorship": "work_countries", "nationality": "citizenship",
                          "years": "total_years", "adult": "over_18", "city_state": "city", "citizen_of": "citizenship"}.get(what, what)  # fmt: skip
            blank = field_name in profile.KEYS and not book.have(field_name)
            out.source = out.source or (f"Fill in “{profile.KEYS[field_name][0]}” in your profile once, and every form gets it." if blank else WHY_NEEDED.get(what, "No fact here answers this."))
    return out


def _settle(items: list[Answer]) -> None:
    """Answers that hang on one another. "If yes, ..." has its answer in the question before it."""
    no = lambda i: i.state == "fact" and bool(re.match(r"\W*no\b", str(i.value[0] if isinstance(i.value, list) and i.value else i.value), re.I))
    abroad = next((country_in(i.label) for i in items if i.intent == "authorized" and no(i) and country_in(i.label)), "")
    for item in items if abroad else []:  # "I may not work there" beside "I need no visa" would look false
        if item.intent == "sponsorship" and no(item) and not country_in(item.label):
            item.state, item.source = "draft", f"Right for a job where you may work. But this form also asks about {abroad.title()}, where you may not. Check it."
    before: Answer | None = None
    for item in items:
        if item.intent != "follow_up":
            before = item if item.kind in ("yesno", "choice", "many") or item.value in ("Yes", "No") else before
            continue
        if item.state in ("saved", "skip") and not item.required or before is None or before.state not in ("fact", "saved"):
            continue
        said = " ".join(before.value) if isinstance(before.value, list) else str(before.value)
        about_other = re.search(r"(?:selected|chose|answered|if)\W+(?:the )?(?:option )?\W*other\b(?! than)", core(item.label), re.I) and not re.search(r"\byes\b", core(item.label), re.I)
        if re.search(r"dual citizen", item.label, re.I):
            continue
        holds = re.match(r"\W*other\b", said, re.I) if about_other else re.match(r"\W*yes\b", said, re.I)
        if holds:
            item.value, item.state, item.source = "", "needs", f"You answered “{said[:40]}” to the question before it."
        elif re.match(r"\W*(?:no|not|none|n/a|i (?:don't|do not|am not))\b", said, re.I) or about_other:
            item.state, item.source = "fact" if item.value else "needs", f"you answered “{said[:40]}” to the question before it"


SAFE = {"currency", "phone_type", "resume", "cover_letter", "first_name", "last_name", "email", "phone", "codeforces", "codechef", "leetcode", "voluntary", "headline", "summary", "follow_up", "address_more", "address_city", "address_state",
        "address_country", "address_code", "timezone", "school_other", "privacy", "statement"}
LISTED = {"school", "degree", "field", "country", "state", "city", "nationality"}  # sites load these lists as you type, so what is seen here may be a part


def _fits(q: Question, value: Any, what: str) -> bool:
    """Whether a value can go in this kind of box at all."""
    if value in ("", None, []):
        return False
    if q.kind == "yesno" and not q.options:
        return value in ("Yes", "No")
    if q.options and what not in LISTED:
        return all(v in q.options for v in (value if isinstance(value, list) else [value])) or q.kind == "yesno" and value in ("Yes", "No")
    if q.kind == "number":
        return re.fullmatch(r"-?\d+(?:\.\d+)?", str(value)) is not None
    if q.kind == "url":
        return str(value).startswith("http")
    return q.kind != "date" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)) is not None


_YES_OR_NO = re.compile(r"^(?:are|is|do|does|did|have|has|had|can|could|will|would|were|was) (?:you|your|there|this|it|we)\b", re.I)
_SHARES = {"linkedin", "github", "portfolio", "work_links", "project", "email", "phone", "cover_letter", "resume", "leetcode", "codeforces", "codechef"}


def _beside_the_point(q: Question, value: Any, what: str) -> bool:
    """'Are you open to a contract in your location?' is not answered by a city."""
    ask = core(q.label)
    if q.options or q.kind not in ("text", "long") or what in _SHARES or not _YES_OR_NO.search(ask) or re.search(r"\b(?:where|which|what|when|how|share|provide|tell|mention|specify|state your|confirm|name|list|or)\b", ask, re.I):
        return False
    return not re.match(r"\W*(?:yes|no|n/?a|not|none|i )\b", str(value), re.I)


_LITTLE = set("a an the of to in on at for and or is are be been do does did you your we our us my it this that these those with by as if have has had will would can could any please what which how when where who from so not no yes etc".split())


def stems(label: str, company: str = "") -> list[str]:
    """The words of a question that carry its meaning, lightly trimmed, without places and the company's own name."""
    text = CITY.sub(" ", re.sub(r"\([^)]*\)", " ", plain(core(label))))
    own = set(re.findall(r"[a-z][a-z'-]+", plain(company))) | {re.sub(r"[^a-z0-9]", "", plain(company))}
    out = [re.sub(r"(?<=[a-z]{4})(?:ing|ed|es|s|e)$", "", w.strip("'-").removesuffix("'s")) for w in re.findall(r"[a-z][a-z'-]+", text) if w.removesuffix("'s") not in own]
    return [w for w in dict.fromkeys(out) if len(w) > 1 and w not in _LITTLE]


WORDINGS: dict[str, list[str]] = config.read_json(config.COMPANIES_FILE.with_name("wordings.json"), {})
_USUAL = {what: set(words) for what, words in WORDINGS.items()}


def unusual(label: str, what: str, company: str = "") -> list[str]:
    """Words in a question that real questions of its kind do not use. One is enough to make the rule doubtful."""
    usual = _USUAL.get(what, set()) | _USUAL.get("*", set())
    return [w for w in stems(label, company) if w not in usual] if usual else []


def prepare(job: dict[str, Any], questions: list[dict[str, Any]] | list[Question], me: dict[str, Any] | None = None) -> list[Answer]:
    book = Book(job, me)
    items = [answer(q if isinstance(q, Question) else Question(**{k: q[k] for k in ("id", "label", "kind", "required", "options", "help", "part") if k in q}), book) for q in questions]
    _settle(items)
    return items


def tally(items: list[Answer] | list[dict[str, Any]]) -> dict[str, int]:
    """How ready a form is. Only required questions hold it back."""
    rows = [i if isinstance(i, dict) else i.as_dict() for i in items]
    out = {"total": len(rows), "ready": 0, "draft": 0, "consent": 0, "needs": 0}
    for r in rows:
        out["ready" if r["state"] in READY else r["state"]] += 1
    return out
