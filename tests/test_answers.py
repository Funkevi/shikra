"""Real wordings from employers' forms, each with the answer it must get. Most of these were answered wrongly once."""
from datetime import date

import pytest

from shikra import answers
from shikra.forms import Question, tidy_label


def ask(job, me, label, kind="text", options=(), required=True, **more):
    return answers.prepare(job, [Question("q", label, kind, required, list(options), **more)], me)[0]


YN = ("Yes", "No")
FACTS = [
    # the right to work, which way round it is asked, and where
    ("Are you legally authorized to work in the United States?", "yesno", (), "No"),
    ("Are you legally authorized to work in India?", "yesno", (), "Yes"),
    ("Are you legally authorized to work in the country in which this role is based?", "yesno", (), "Yes"),
    ("Are you legally authorized in the country of this position?", "yesno", (), "Yes"),
    ("Will you now, or in the future, require sponsorship (i.e. H-1B visa, etc.) to legally work in the United States?", "yesno", (), "Yes"),
    ("Do you now or will you in the future require employer-sponsored visa status (eg: H-1B, O-1, TN visa status) to work legally for our Company in the United States?", "yesno", YN, "Yes"),
    ("Will you now or in the future require sponsorship for employment visa status (e.g., H-1B)?", "yesno", (), "No"),
    ("Octane currently does not sponsor or transfer visas. Are you legally authorized to work in the United States without company support?", "text", (), "No"),
    ("Do you require any authorization to work in the US?", "yesno", (), "Yes"),
    ("Non-US Applicants: Are you legally authorized to work in your country of residence?", "choice", ("Yes", "No", "N/A - I will be working in the US"), "Yes"),
    ("Do you have Right to Work in the country of this role without sponsorship?", "yesno", (), "Yes"),
    ("Do you have the legal right to work in the country this role is based?", "choice", ("Yes", "No, I require sponsorship", "Yes, but I will require sponsorship in the future"), "Yes"),
    ("Which best describes your right to work in the country where this role is based?", "choice", ("I can work there now and won’t need sponsorship in future (e.g. citizen)", "I can work there now, but will need sponsorship later", "I’d need visa sponsorship to work there"), "I can work there now and won’t need sponsorship in future (e.g. citizen)"),
    ("Work Authorization Status", "choice", ("Citizen", "PR", "Work Visa", "Dependent Pass"), "Citizen"),
    ("Are you a citizen of the United States?", "choice", YN, "No"),
    # where you are
    ("In which of the following locations do you live?", "choice", ("United States", "Hyderabad, Telangana, India", "Any other location in India"), "Any other location in India"),
    ("What country do you currently live in?", "choice", ("United States", "Brazil", "other"), "other"),
    ("Current Location:", "choice", ("Pune", "Other"), "Other"),
    ("To perform this role you must be located within the lower 48 United States due to contractual limitations. Do you live within the lower 48 United States?", "yesno", (), "No"),
    ("Are you based out to Mumbai, Maharashtra?", "yesno", (), "No"),
    ("City, State & Zip Code", "text", (), "Bengaluru, Karnataka 560001"),
    ("This role is based out of our Gurugram location. If you are not local, are you willing to relocate?", "choice", ("Yes", "No", "I'm local"), "Yes"),
    ("Are you willing to relocate to Bangalore?", "choice", ("Yes", "No", "I'm already located where the position is based"), "I'm already located where the position is based"),
    ("Are you currently based in Bangalore, or are you open to relocating?", "choice", ("Yes, I am based in Bangalore", "Yes, I am open to relocating", "No"), "Yes, I am based in Bangalore"),
    ("What is your country of citizenship? If you have more than one, please list them all.", "text", (), "India"),
    # pay and dates
    ("What is your desired annual base salary in LPAs (Lakhs Per Annum) or INR? (Please exclude any bonuses, benefits, or CTC components)", "text", (), "8"),
    ("What are your monthly salary expectations for this role?", "number", (), "66667"),
    ("Expected CTC", "choice", ("< 10 LPA", "10 - 15 LPA", "15 - 20 LPA"), "< 10 LPA"),
    ("Expected fixed salary (LPA)", "number", (), "8"),
    ("Current CTC (In Lakhs - INR)", "text", (), "0"),
    ("Notice Period (In Days)", "text", (), "0"),
    ("What’s your notice period, or earliest start date if you’re not currently employed?", "choice", ("Available now", "1 month", "1–2 months", "2–3 months", "More than 3 months"), "More than 3 months"),
    # work so far
    ("Do you have 5+ years of professional experience in database security?", "yesno", (), "No"),
    ("Total Years of Experience", "choice", ("0 - 3 Years", "3 - 5 Years", "6 - 8 Years"), "0 - 3 Years"),
    ("Have you previously worked at Acme as an employee or contractor?", "yesno", (), "No"),
    ("Are you a current or former Acme employee?", "yesno", (), "No"),
    ("Do you have a Non-Compete agreement with your current or former employer(s) that would prevent you from working with Acme?", "choice", ("Yes", "No", "Unsure"), "No"),
    ("What is the highest level of education you've completed?", "choice", ("High School diploma", "Associate's degree", "Bachelor's degree", "Master's degree"), "High School diploma"),
    ("Current/Previous Company: Please add previous company if you are currently unemployed", "text", (), "Example Telecom"),
    # where it was found, which is the truth
    ("How did you hear about us?", "choice", ("I am an Acme Employee", "Twitter", "Acme Career Website", "Google", "Other"), "Acme Career Website"),
    ("How did you first hear about us?", "choice", ("Outreach", "LinkedIn: (Acme post; Job board listing)", "Other Job Boards"), "Other Job Boards"),
    # wrong once on forms never seen before
    ("Is your right to work based (either now or in the future) on obtaining a visa, work permit or equivalent?", "yesno", (), "No"),
    ("Do you now, or will you, later on, require sponsorship for employment visa status to legally work for our company in the United State?", "yesno", (), "Yes"),
    ("Where are you based? Please note, we can't provide visa sponsorship or hire outside of Europe at this point in time.", "long", (), "Bengaluru, Karnataka, India"),
    ("What is your current cost to company (CTC)?", "text", (), "Not applicable, I am a student"),
    ("What is your level of proficiency in English?", "choice", ("A) Basic - I can write simple sentences", "B) Proficient - I can communicate effectively", "C) Bilingual - I am fluent in both Spanish and English"), "B) Proficient - I can communicate effectively"),
    ("How did you learn about this job?", "choice", ("College Careers Page / Event", "LinkedIn", "Acme Careers Page"), "Acme Careers Page"),
    ("How did you hear about this Opportunity?", "choice", ("LinkedIn - Job Ad", "McKinsey Alumni Career Page", "Other"), "Other"),
    ("Please select from the options below, your current status regarding eligibility to work in India.", "choice", ("I have unrestricted work rights in India", "I have restricted work rights in India", "I do not currently have the right to work in India"), "I have unrestricted work rights in India"),
    ("Which best describes your right to work?", "choice", ("I have permanent work rights", "I have temporary work rights", "I require sponsorship to work for a new employer"), "I have permanent work rights"),
    ("Are you legally entitled to work in the country where this position is located?", "choice", YN, "Yes"),
    ("Please provide prior dates/company name, that you were previously employed by Acme Software or any of its subsidiaries.", "long", (), "N/A"),
    ("Have you worked for Acme Software Inc. or any of its subsidiaries in the past?", "yesno", (), "No"),
    ("Ready to relocate to Bangalore in the next 2-3 months?", "choice", ("Yes", "No", "I already reside in Bangalore"), "I already reside in Bangalore"),
    ("Home Address - City", "text", (), "Bengaluru"),
    ("Home Address - Country", "text", (), "India"),
    ("Do you currently hold a security clearance?", "many", ("Yes, I currently hold a US Security Clearance", "No, but I held a US Security Clearance in the last 24 months", "No, I have no US Security Clearance"), ["No, I have no US Security Clearance"]),
    ("If you are based in the U.S. please provide your zipcode:", "text", (), "N/A"),
    ("What is your time zone?", "choice", ("UTC+0: London", "UTC+5:30: India, Sri Lanka"), "UTC+5:30: India, Sri Lanka"),
    ("Date of Graduation", "date", (), "2027-05-01"),
    ("Can you join within 15 days?", "yesno", (), "No"),
    # and these on the last batch
    ("Years of Licensure Experience", "choice", ("No licensed clinical experience yet", "Less than 1 year", "1–2 years", "3–5 years"), "No licensed clinical experience yet"),
    ("How many years of professional accounting experience do you have within the healthcare industry?", "choice", ("No healthcare industry experience", "Less than 1 year", "1–2 years"), "No healthcare industry experience"),
    ("How many years of UX research experience do you have?", "choice", ("0-3 years", "3-6 years", "6+ years"), "0-3 years"),
    ("What state do you reside in?", "text", (), "Karnataka"),
    ("Which city are you currently based in? (e.g., Bangalore, Chennai)", "text", (), "Bengaluru, Karnataka, India"),
    ("What are your salary expectations? (ONLY NUMBERS)", "text", (), "800000"),
    ("How did you hear about us?", "choice", ("Google / Search", "Job board", "LinkedIn (company page)", "Other"), "Job board"),
    ("How did you hear about Acme?", "choice", ("LinkedIn", "Google search", "TikTok", "Other"), "Other"),
    # and these while practising on real pages
    ("Phone Device Type", "choice", ("Landline", "Mobile"), "Mobile"),
    ("Current Salary (currency)", "choice", ("AFN", "ALL", "AOA", "ARS", "AUD", "INR", "USD"), "INR"),
    ("Source", "choice", ("Agency", "Acme.com", "LinkedIn", "Other"), "Acme.com"),
    ("Apply With Resume", "file", (), "cv"),
    ("Experience in Years", "text", (), "0"),
    ("Total Experience (in months)", "text", (), "0"),
    ("Current CTC (in lakhs)", "text", (), "0"),
    ("Expected CTC in lacs", "text", (), "8"),
    ("Year of Completion of Highest Qualification (For students - Expected Year)", "text", (), "2027"),
    ("What is your level of English?", "choice", ("Basic", "Conversational", "Professional", "Native"), "Professional"),
]  # fmt: skip


@pytest.mark.parametrize("label,kind,options,expected", FACTS, ids=[f[0][:60] for f in FACTS])
def test_facts(job, me, label, kind, options, expected):
    got = ask(job, me, label, kind, options)
    assert (got.value, got.state) == (expected, "fact"), got.source


# These look like something else, or say more than the facts can answer: they must wait for the person.
WAITS = [
    ("Describe a data integration or automation you built that saved your team meaningful time. What did you build, with what tools, and how did you know it worked?", "long", ()),
    ("When describing your past work, are you able to clearly separate what you personally built from what was achieved by the wider team?", "yesno", ()),
    ("When you join a new codebase or system you’ve never seen before, what do you do in your first few days to get up to speed? Be specific.", "long", ()),
    ("Do you have experience working in a Private Equity, Startup, or similar fast-paced environment with ever-changing priorities?", "long", ()),
    ("Have you worked with document AI (OCR, invoice or receipt extraction) or finance data? Briefly describe the use case.", "long", ()),
    ("If applying for a position that requires you to drive vehicles, do you have at least 5 years of licensed driving experience?", "yesno", ()),
    ("Are/were you or anyone in your immediate family a government official?", "yesno", ()),
    ("Do you have experience supporting a Federal Government client?", "yesno", ()),
    ("Are you comfortable working in a hybrid mode, three days a week, in an 11 a.m. to 8 p.m. shift from our Bengaluru office?", "yesno", ()),
    ("Are you willing and able to work 4 days a week in our New York City office?", "yesno", ()),
    ("What is your expected monthly salary in SAR?", "number", ()),
    ("What is your current salary in LPA?", "choice", ("1", "2", "3", "4")),
    ("Are you comfortable reading and writing in both Hindi and English?", "long", ()),
    ("We take security seriously. Please type the phrase 'I am a real applicant' backward in the box below.", "text", ()),
    ("Why do you want to work at Acme?", "long", ()),
    ("Do you have DevSecOps presales experience? If yes, briefly tell us about it.", "long", ()),
    ("Do you have citizenship outside of the country you're located in? If so, please indicate for which countries.", "text", ()),
    ("Name as per Aadhaar card", "text", ()),
    ("Which of the following AWS tools have you used professionally?", "many", ("IAM", "CloudTrail", "Inspector")),
    ("Where are you currently located in the United States? CITY, STATE?", "text", ()),
    # answered wrongly once on forms never seen before
    ("Please mention your current location & Work location in India. (Please mention both)", "text", ()),
    ("Briefly describe the focus of your current or last organization?", "long", ()),
    ("Have you previously authored or maintained company-wide policies or SOPs?", "yesno", ()),
    ("How many years have you been in your current company?", "choice", ("Less than 1 year", "1-3 years", "More than 3 years")),
    ("What was the size of your last organization?", "choice", ("1-50", "51-500", "500+")),
    ("Knowledge of procurement and ERP integrations.", "text", ()),
    ("Are you comfortable with a 3-month contract engagement and a hybrid work arrangement based out of our Delhi office?", "choice", YN),
    ("Are you currently employed by a Vista portfolio company? Or have you ever taken a pre-employment assessment with a Vista portfolio company?", "yesno", ()),
    ("Are you willing and able to travel internationally for customer work?", "yesno", ()),
    ("Are you able to reside and physically perform all work within the United States for the duration of your employment with Acme?", "yesno", ()),
    ("Are you currently working with, or have you ever worked with, an Acme product?", "yesno", ()),
    ("Are you related to, or have you had (now or previously) a close personal or business relationship with, any current Acme employees?", "yesno", ()),
    ("GPA", "number", ()),
    ("Can you share an example of a customer-reported issue you debugged and how you found the root cause?", "text", ()),
    ("Tell us about the most significant deal you closed with a utility. How did you find the opportunity, who did you need to win over, what nearly stopped it, and how long did it take?", "long", ()),
    ("Do you have experience directly overseeing a loan portfolio for a financial institution (CDFI, regulated Bank or Credit Union)?", "text", ()),
    ("Tell us about a funder portfolio you’ve owned reporting for. How many funders, roughly what size were the grants, and what did you own (200 words)", "long", ()),
    ("Signature (please type your name):", "text", ()),
    ("Are you open to being hired on an external consulting contract if an employment agreement would not be suited to your location?", "text", ()),
    ("What is the field of study for your second highest academic qualification?", "text", ()),
    ("Do you already live in or are you willing to relocate to NYC or Santa Barbara?", "choice", ("I live in NYC or Santa Barbara and I'm willing to be in-office.", "I am willing to relocate and work from the NYC or Santa Barbara office.", "I do not live in NYC or Santa Barbara or I'm not willing to relocate or work in the office.")),
    ("Are you able to work from our SF office in alignment with our hybrid work model?", "text", ()),
    ("Would you be interested in relocating to Denver, CO or the DMV area?", "yesno", ()),
    ("What is your relevant experience?", "long", ()),
    ("How did you hear about Acme?", "choice", ("LinkedIn", "Google search", "TikTok")),
    ("Why do you want to work for Indigenous Pact?", "long", ()),
]  # fmt: skip


@pytest.mark.parametrize("label,kind,options", WAITS, ids=[w[0][:60] for w in WAITS])
def test_waits_for_you(job, me, label, kind, options):
    got = ask(job, me, label, kind, options)
    assert got.state in ("needs", "draft"), (got.intent, got.value)


def test_skills_are_listed_as_many_as_asked(job, me):
    got = ask({**job, "fit": {"have": [{"name": "Go"}, {"name": "Docker"}]}}, me, "Your top 5 key skills")
    assert got.state == "draft" and got.value.startswith("Go, Docker, ") and len(got.value.split(", ")) == 5


def test_a_second_degree_is_not_claimed(job, me):
    assert ask(job, me, "Post Graduation College/University Name").value == "Not applicable"
    assert ask(job, me, "Post-Graduation Year", "date").state == "needs"
    assert ask(job, me, "Post Graduation Degree", "choice", ("MBA", "M.Tech"), required=False).state == "skip"
    assert ask(job, me, "Have you completed your post graduation?", "yesno").value == "No"


def test_the_dates_of_a_past_job_are_not_your_start(job, me):
    got = answers.prepare(job, [Question("ExperienceDetails[0].dateOfJoining", "Date of Joining", "text", False)], me)[0]
    assert (got.intent, got.value, got.state) == ("past_job", "", "skip")
    assert ask(job, me, "Date of Joining").intent == "start"


def test_rows_of_past_jobs_and_schools(job, me):
    asks = [Question("companyName_0", "Company Name", "text"), Question("designation_0", "Job Title", "text"), Question("experienceLocation_0", "Location", "text"), Question("educationLocation_0", "Location", "text"), Question("degree_0", "Course", "text")]
    assert [a.state for a in answers.prepare(job, asks, me)[:4]] == ["skip"] * 4  # the CV says it
    must = [Question(q.id, q.label, q.kind, True) for q in asks]
    assert [a.value for a in answers.prepare(job, must, me)] == ["Example Telecom", "Security Intern", "New Delhi, India", "", "Bachelor of Technology"]


def test_years_and_months_side_by_side(job, me):
    def both(total):
        return [a.value for a in answers.prepare(job, [Question("workExperience", "Experience (in years)", "text", True), Question("workExperience.months", "workExperience.months", "text", True)], me | {"total_years": total})]

    assert both("0") == ["0", "0"] and both("1.5") == ["1", "6"]
    assert ask(job, me, "Experience (in years)").value == "0"


def test_a_country_is_found_by_its_own_name(job, me):
    world = ["Afghanistan", "British Indian Ocean Territory", *(f"Country {n}" for n in range(60)), "India", "Indonesia"]
    assert ask(job, me, "Nationality", "choice", options=world).value == "India"
    assert ask(job, me, "Country", "choice", options=world).value == "India"
    assert ask(job, me, "Nationality", "choice", options=[w for w in world if w != "India"]).value == ""
    assert ask(job, me, "Nationality", "choice", options=["Indian (India)", "Indonesian (Indonesia)"]).value == "Indian (India)"
    assert answers.pick_country(["Papua New Guinea", "Guinea-Bissau", "Equatorial Guinea", "Guinea"], "Guinea") == "Guinea"
    assert answers.pick_country(["IN - India", "ID - Indonesia"], "India") == "IN - India"
    assert answers.pick_country(["United States", "India +91"], "India") == "India +91"


def test_the_state_you_live_in(job, me):
    assert ask(job, me, "Residing State", "choice", options=["Kerala", "Karnataka", "Other"]).value == "Karnataka"
    assert ask(job, me, "State your reasons for leaving").intent != "state"


def test_who_knows_this_candidate_is_not_where_you_heard_of_the_job(job, me):
    assert ask(job, me, "How do you know this candidate ?", required=True).state == "needs"
    assert ask(job, me, "How did you hear about this job?").intent == "heard"


def test_a_stipend_over_a_year(job, me):
    intern = {**job, "title": "Software Engineering Intern"}
    assert ask(intern, me, "Expected CTC (in LPA)", "number").value == f"{float(me['expected_stipend']) * 12 / 100000:g}"
    assert ask(intern, me, "What are your monthly salary expectations in INR?", "number").value == me["expected_stipend"]


def test_days_until_the_start(job, me):
    got = ask(job, me, "Available To Join (in days)")
    assert got.state == "fact" and int(got.value) == max(0, (date(2027, 6, 15) - date.today()).days)


def test_a_phone_type_is_only_sure_for_a_known_kind_of_number(job, me):
    assert ask(job, {**me, "phone": "+44 20 7946 0000"}, "Device Type", "choice", ("Telephone", "Mobile")).state == "draft"


@pytest.mark.parametrize("raw, tidy", [("Full Name: *", "Full Name"), ("Email address * Required", "Email address"), ("Phone number (required)", "Phone number"), ("Are you 18?", "Are you 18?"), ("C++ *", "C++"), ("Rate yourself 1-5:", "Rate yourself 1-5")])
def test_labels_lose_their_marks(raw, tidy):
    assert tidy_label(raw) == tidy


def test_two_answers_that_would_contradict(job, me):
    """Not allowed to work in America, and no visa needed: true for a job in India, but it looks false on a form that asks both."""
    visa = Question("v", "Will you now, or in the future, require employment-based visa sponsorship?", "yesno", True, ["Yes", "No"])
    said = lambda country: [(a.value, a.state) for a in answers.prepare(job, [Question("w", f"Are you legally authorized to work in {country}?", "yesno", True, ["Yes", "No"]), visa], me)]
    assert said("the United States") == [("No", "fact"), ("No", "draft")]
    assert said("India") == [("Yes", "fact"), ("No", "fact")]


def test_nothing_is_said_without_a_fact(job):
    """With an empty profile, no question about the person gets an answer."""
    for label in ("Are you legally authorized to work in India?", "What is your notice period?", "Expected CTC", "Have you ever been convicted of a crime?", "Are you 18 or older?", "Current location", "Will you require visa sponsorship?"):
        got = ask(job, {"first_name": "Asha"}, label)
        assert (got.state, got.value) == ("needs", ""), (label, got.value)


def test_agreements_are_never_given_for_you(job, me):
    for label, kind, options in [
        ("I certify that the information I provide is true, accurate, and complete.", "tick", ()),
        ("I agree to the terms of this mutual non-disclosure agreement.", "yesno", ()),
        ("I have read and understood the AI Policy for Hiring. I agree to follow the guidelines.", "yesno", ()),
        ("Applicant Privacy Notice", "many", ("Acknowledge and confirm",)),
        ("I understand that working with relatives needs approval. I hereby confirm that I DO NOT have any Relatives working here.", "choice", ("True", "False")),
    ]:
        assert ask(job, me, label, kind, options).state == "consent", label


def test_personal_questions_are_declined(job, me):
    got = ask(job, me, "What is your gender identity?", "choice", ("Man", "Woman", "Non-Binary", "I prefer not to answer"), part="voluntary")
    assert (got.value, got.state) == ("I prefer not to answer", "decline")
    assert ask(job, me, "What is your age range?", "choice", ("18-20", "21-29"), required=False, part="voluntary").state == "skip"
    got = ask(job, {**me, "gender": "Female"}, "Gender", "choice", ("Male", "Female", "Decline to self-identify"), part="voluntary")
    assert (got.value, got.state) == ("Female", "fact")


def test_a_follow_up_looks_at_the_question_before(job, me):
    pair = [Question("a", "Have you ever been convicted of a crime?", "yesno", True), Question("b", "If yes, please explain:", "long", True)]
    assert [(a.value, a.state) for a in answers.prepare(job, pair, me)] == [("No", "fact"), ("N/A", "fact")]
    first, second = answers.prepare(job, pair, {**me, "convicted": ""})
    assert (first.state, second.state) == ("needs", "draft")


def test_your_own_answers_come_back(job, me):
    label = "Why do you want to work at Acme?"
    answers.remember(label, "Because of the compiler team.", "Acme Software", everywhere=False)
    assert ask(job, me, label, "long").value == "Because of the compiler team."
    assert ask({**job, "company": "Other Co"}, me, "Why do you want to work at Other Co?", "long").state == "needs"
    answers.remember("Do you have a valid driver's license?", "Yes")
    got = ask({**job, "company": "Other Co"}, me, "Do you have a valid driver's license?", "yesno", YN)
    assert (got.value, got.state) == ("Yes", "saved")


def test_a_saved_choice_must_be_on_this_form(job, me):
    answers.remember("Preferred office", "Pune")
    assert ask(job, me, "Preferred office", "choice", ("Pune", "Chennai")).value == "Pune"
    assert ask(job, me, "Preferred office", "choice", ("Delhi", "Chennai")).state == "needs"


def test_ranges():
    assert answers.pick_number(["15 days or less", "30 days", "60+ days"], 0) == "15 days or less"
    assert answers.pick_number(["Immediate - 15 days", "30 days"], 0) == "Immediate - 15 days"
    assert answers.pick_number(["< 1 week", "2 to 4 weeks", "More than 2 months"], 172) == "More than 2 months"
    assert answers.pick_number(["1", "2", "3"], 0) is None
    assert answers.pick_yes_no(["Yes, I'm already nearby", "Yes, but I'd need support", "No"], True) is None


def test_an_unusual_wording_waits(job, me):
    """The rule for notice periods fits these words, but no real notice question mentions a garden."""
    plain = ask(job, me, "What is your notice period?")
    odd = ask(job, me, "What is the notice period you would give before closing a community garden?")
    assert plain.state == "fact" and odd.state in ("draft", "needs")


def test_an_answer_must_fit_its_box(job, me):
    for kind, label in (("number", "What is your current location?"), ("url", "Where are you based?"), ("yesno", "Current location"), ("date", "What is your notice period?")):
        assert ask(job, me, label, kind).state not in ("fact",), (kind, label)
