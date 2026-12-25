<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner-dark.svg" />
  <img src="docs/img/banner-light.svg" width="100%" alt="Shikra. Finds jobs, picks your best GitHub projects for each one, and fills in the application. Nothing is sent without your yes." />
</picture>

[![tests](https://github.com/Funkevi/shikra/actions/workflows/ci.yml/badge.svg)](https://github.com/Funkevi/shikra/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.12%20to%203.15-1259d8)
![windows](https://img.shields.io/badge/app-Windows-1766e8)
![android](https://img.shields.io/badge/app-Android-ff8a1f)
![ai key](https://img.shields.io/badge/AI%20key-not%20needed-ff8a1f)
[![license](https://img.shields.io/badge/license-MIT-3f5b94)](LICENSE)

<img src="docs/img/demo.gif" width="900" alt="Shikra scoring a job, choosing GitHub projects for the CV, answering the form's questions and filling in a real application form without sending it" />

<sub>Real postings, real application forms and real GitHub projects. The applicant, Asha Testwala, is made up, and nothing was sent.
<a href="https://github.com/Funkevi/shikra/raw/main/docs/shikra-demo.mp4"><b>Download the whole video</b></a> (mp4, 83 seconds, 9 MB, no sound).</sub>

</div>

---

A shikra is a small Indian hawk. This one hunts for jobs, and it runs on your own computer:

1. **It searches** about five million live postings for those that suit you, and says why each one fits or does not.
2. **It reads your GitHub** and chooses the projects that prove what this job asks for.
3. **It makes a CV for the job** from your own LaTeX file, in your own words.
4. **It answers the form's questions** from facts you gave it, and shows you the ones it cannot answer.
5. **It fills in the employer's form** in a Chrome window you can watch, and stops before Submit.
6. **You press Submit**, or tell Shikra to. It calls an application sent only when the employer's page says so, and keeps a picture.

It is built from the best ideas of [five open-source job tools](#the-best-of-five-tools), without the guessed answers, the disguised browsers and the mass sending.

## Contents

- [Results at a glance](#results-at-a-glance)
- [Screens](#screens)
- [Architecture](#architecture)
- [The best of five tools](#the-best-of-five-tools)
- [How it picks your projects](#how-it-picks-your-projects)
- [Quick start](#quick-start): Windows app, source, phone, Claude, MCP
- [What it does on each hiring system](#what-it-does-on-each-hiring-system)
- [Proof](#proof): real forms, wrong answers counted, how to repeat it
- [Rules it keeps](#rules-it-keeps)
- [Privacy](#privacy)
- [Limitations](#limitations)
- [Repository layout and tests](#repository-layout-and-tests)
- [Credits and license](#credits-and-license)

## Results at a glance

All measured on real postings on 25 December 2026. The [method and the misses](#proof) are below.

| | Result |
|---|---|
| Real application forms filled in practice runs | **118** of 130 postings (12 did not open) |
| Answers that went into those forms, of those Shikra had | **1,206 of 1,208** |
| The same on 39 postings it had never tried, first attempt | **377 of 384** (98.2%) |
| Facts it got wrong or imprecise, on 286 postings it had never seen | **17 of 1,003** (1.7%), each since fixed |
| Postings in India or open to remote work, looked through in the first search | **138,902**, of which 2,660 were kept |
| One CV, made for one job | about 9 seconds |
| Applications sent to an employer during all this | **none** |

## Screens

| | |
|---|---|
| <img src="docs/img/today.png" alt="The page Today in light colours: what waits for you, what is ready, and new jobs" /> **Today.** What waits for you, what is ready, and what is new. | <img src="docs/img/dark.png" alt="The same page in dark colours, with a moon instead of the sun" /> **Light or dark.** One click in the menu, or the same as your device. |
| <img src="docs/img/fit.png" alt="A job with its score, the reasons for it and the skills it names" /> **A job.** Its score, the reasons, and where you have shown each skill. | <img src="docs/img/cv.png" alt="The CV made for a job, beside the projects chosen for it and why" /> **CV and projects.** The CV made for this job, and why each project is on it. |
| <img src="docs/img/questions.png" alt="The form's questions with their answers, and those that wait for the applicant" /> **Questions.** What it answered, from which fact, and what waits for you. | <img src="docs/img/proof.png" alt="The picture of a real application form after a practice run" /> **Pictures.** The employer's real form after a practice run. Nothing was sent. |
| <img src="docs/img/github.png" alt="The projects read from GitHub, with the skills their code proves" /> **Projects.** What your GitHub proves, and what only its README claims. | <img src="docs/img/applications.png" alt="The applications: one ready to send, two that wait for answers, seven to fill" /> **Applications.** What is ready, what waits for an answer, and what became of it. |
| <img src="docs/img/desktop.png" alt="Shikra in its own window on Windows, in dark colours" /> **Windows.** The same program in a window of its own, with an icon in the tray. | <img src="docs/img/phone.png" alt="Three screens of the phone app: today, a job, and an application to approve, in dark colours" /> **Phone.** Jobs, open questions and approvals, over an encrypted link to your computer. |

## Architecture

<img src="docs/img/architecture.svg" alt="What goes in, what Shikra does with it on your computer, and the four ways to use it" width="100%" />

One Python process does the work. The web app, the Windows app and the phone app are three views of it.

| Part | What it does |
|---|---|
| [`sources/`](shikra/sources) | Reads the open job index from afar with DuckDB (only the short columns, and after the first time only what changed), 112 employers' own boards and five boards for remote work. Then it reads each likely posting in full at the employer's own page, with the form's questions where the hiring system publishes them |
| [`filters.py`](shikra/filters.py), [`guard.py`](shikra/guard.py) | Level, years, graduation year, place. Signs of a scam, and text planted for AI tools: shown to you and never followed |
| [`score.py`](shikra/score.py) | 0 to 100, each point explained: skills 45, level 20, kind of work 20, place 10, freshness 5 |
| [`github.py`](shikra/github.py), [`projects.py`](shikra/projects.py) | What your code proves, and which projects suit which job |
| [`bank.py`](shikra/bank.py), [`cv.py`](shikra/cv.py), [`factcheck.py`](shikra/factcheck.py) | Your CV taken apart into sentences, the best of them put together for one job, and a check that every number, tool and claim has a source |
| [`answers.py`](shikra/answers.py) | 117 kinds of form question, answered from your facts or left to you |
| [`apply/`](shikra/apply) | Drives Chrome with Playwright: finds the form, fills it, reads each box back, waits for the site's own confirmation |
| [`app.py`](shikra/app.py), [`web/`](shikra/web) | The web app: FastAPI and Preact without a build step, open to this computer only |
| [`desktop.py`](shikra/desktop.py), [`link.py`](shikra/link.py), [`phone/`](phone) | The Windows window and tray, and the encrypted link to the Flutter app |
| [`mcp_server.py`](shikra/mcp_server.py), [`ai.py`](shikra/ai.py) | Optional: AI assistants that may look and draft, and cannot send |

Everything is kept in one SQLite file in a folder of yours.

## The best of five tools

| Project | What Shikra takes from it | What it leaves out |
|---|---|---|
| [AIHawk](https://github.com/feder-cr/Jobs_Applier_AI_Agent) (MIT) | What it knows about each hiring system's forms, proof of sending from the page's own words, and its open index of live postings | Filling gaps with the most plausible answer, and a browser made to look like something else |
| [career-ops](https://github.com/career-ops-hq/career-ops) (MIT) | Checking every CV line against its source, three levels of proof for a skill, looking for planted text, advising against weak fits | |
| [job-application-agent](https://github.com/vaibhavarora14/job-application-agent) (MIT) | "Sent" only when the site confirms it, a queue of what needs you, stopping at sign-ins, CAPTCHAs and legal questions, the MCP server | |
| [Auto_job_applier_linkedIn](https://github.com/GodsScion/Auto_job_applier_linkedIn) (MIT) | Ideas: stopping before Submit, a control panel | Working on LinkedIn, which forbids it and bans accounts |
| [job-autoapplier-ai](https://github.com/Hraghuwa/job-autoapplier-ai-latest) (no license) | Ideas only, no code: a memory for answers, limits per employer | |

The board of applications is an idea of [job-ops](https://github.com/DaKheera47/job-ops), without its code. The search and the filters come from the author's own job-hunter. What Shikra adds is the reading of your GitHub, the choice of projects for each job, practice runs, and the three apps. Details are in [NOTICE](NOTICE).

## How it picks your projects

Shikra reads each repository once: README, file list, imports, manifests, workflows, topics. Nothing is run. Every skill it finds gets a level of proof:

| Proof | Counts |
|---|---|
| **In the code**: an import, real files of a language, a Dockerfile, a workflow | 1.0 |
| **Declared**: in the description, topics or dependencies | 0.55 |
| **Mentioned** somewhere in the README | 0.2 |

Then it chooses for one job at a time, one project after another, each for what it **adds**. A second project that proves FastAPI again is worth little once the first has shown it, so the page covers the job instead of repeating one skill. The value of a project is the sum of

```
0.50 × the skills of this job that it newly proves
0.25 × how much its README is about the same things
0.15 × its quality: README, tests, checks, amount of code
0.18   if it is the same kind of work
0.10   if your CV describes it already
```

Forks never count, and exercise repositories are left out unless your CV describes them. You see the reason for each choice, and you can pin projects of your own.

A project gets onto the CV only with words you wrote or approved. For a repository your CV does not describe yet, Shikra drafts a title and points from the README, checks them against it, and waits for you to approve them.

## Quick start

You need **Windows 10 or 11**, **Google Chrome** to fill forms, and **LaTeX** ([MiKTeX](https://miktex.org/download)) to make CVs.

### Windows app

Get `Shikra-0.1.0-windows-x64.zip` from the [latest release](https://github.com/Funkevi/shikra/releases/latest), unzip it anywhere and start `Shikra.exe`. The program is not signed, so Windows asks once: choose **More info, Run anyway**.

### From source

With Python 3.12 or newer:

```powershell
git clone https://github.com/Funkevi/shikra
cd shikra
.\start.bat
```

The first start sets up a Python environment in the folder and takes a few minutes. For the web app in your browser instead of a window, run `.venv\Scripts\shikra`.

**Light or dark?** Shikra starts in the colours your computer or phone has. The switch is at the foot of the menu, on the phone it is the sun or moon at the top.

### First steps

1. **Your CV.** Choose the folder with your LaTeX CV. Shikra reads the widespread one-page template with `\resumeSubheading`, `\resumeProjectHeading` and `\resumeItem`.
2. **Your GitHub.** With the [GitHub CLI](https://cli.github.com) signed in, one click is enough. Or enter any GitHub ID or link under **Projects**, and its public projects are read.
3. **Facts that forms ask for**: notice period, expected pay, where you may work. Anything you leave empty is asked when a form wants it.
4. **Search**, open a job, press **Prepare application**, then **Practice run**. It fills the real form and lets nothing leave the page.

### Phone app

Install the APK for your phone from the [latest release](https://github.com/Funkevi/shikra/releases/latest) (`arm64-v8a` for nearly all). On the computer open **Settings, Your phone**, switch it on, press **Pair a phone** and scan the code. The phone shows jobs, takes your answers, and approves applications. The computer does the work, so it must be on and in the same network. If a campus or office network keeps devices apart, use your phone's hotspot. More in [`phone/README.md`](phone/README.md).

### Drafts by Claude (optional, off by default)

Shikra works without any AI. If you want drafts for open questions and letters, sign in and switch it on under **Settings, Drafts by Claude**:

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

It uses Claude Opus 5.6 (or Sonnet 5.6), billed to your own API account. Opus 5.6 needs an account with 30-day data retention. If the model declines a request, the API may answer with another Claude model instead. Every draft is marked, checked against your CV for things it does not say, and never sent before you have read it. Where an employer refuses AI-written answers, Shikra writes none.

### AI assistants over MCP (optional)

```powershell
.venv\Scripts\shikra mcp
```

Tools: `jobs`, `job`, `prepare_application`, `open_questions`, `leave_draft`. There is no tool that sends.

## What it does on each hiring system

| Hiring system | Shikra | Forms filled, of postings tried | Answers that went in |
|---|---|---|---|
| Ashby | **can send** | 13 of 13 | 99 of 99 |
| JazzHR | **can send** | 11 of 11 | 126 of 126 |
| Lever | **can send** | 11 of 12 | 121 of 121 |
| Workable | **can send** | 11 of 12 | 118 of 118 |
| BambooHR | **can send** | 10 of 10 | 120 of 120 |
| Greenhouse | **can send** | 10 of 12 | 145 of 145 |
| Breezy | **can send** | 2 of 2 | 8 of 8 |
| Teamtailor | **can send** | 1 of 1 | 7 of 8 |
| Recruitee, Personio | **can send** | never tried on a real form | |
| Keka | fills in | 12 of 12 | 144 of 144 |
| Manatal | fills in | 11 of 12 | 81 of 81 |
| Zoho Recruit | fills in | 10 of 12 | 122 of 122 |
| Trakstar | fills in | 8 of 10 | 43 of 43 |
| Freshteam | fills in | 4 of 4 | 24 of 24 |
| Employers' own pages | fills in | 3 of 3 | 28 of 28 |
| Eightfold | fills in | 1 of 4 | 20 of 21 |
| Workday, Oracle, SuccessFactors, iCIMS, Darwinbox | opens the page | want an account of yours first | |
| SmartRecruiters | opens the page | wants proof of a person from everyone | |
| LinkedIn, Naukri, Indeed, Internshala, Glassdoor, Instahyre, Unstop, Foundit | by hand | they forbid programs | |

**Can send** means that Shikra may press Submit after you approve the application and every required answer is ready. **Fills in** means that you press Submit in the window. On LinkedIn, Naukri, Indeed, Internshala, Glassdoor, Instahyre, Unstop and Foundit it does neither, because they forbid programs and close accounts for it: there it prepares the CV and the answers for you to use.

## Proof

**How it is measured.** `tools/practice.py` fills in real postings as a made-up person, the way a practice run in the app does. Once a form has loaded, every form post, upload, socket and address with one of the made-up details in it is stopped before it leaves the browser. An answer counts only if the page still shows it at the end, and the CV only if the page shows the file. The counts of every run, without addresses, are in [`docs/practice.json`](docs/practice.json).

**Filling in.** With this version 118 of 130 postings opened a form, and 1,206 of 1,208 answers went in (99.8%). Of the rest, eight had closed since, three wanted an account and one wanted to see a person first. Two answers did not go in: a made-up street that the site's address search does not know, and a CV on a page that hides its upload when the file is held back. Many of these postings had helped to find mistakes along the way. A fairer number is the first attempt on 39 postings Shikra had never tried: 37 opened, and 377 of 384 answers went in (98.2%).

**Right or wrong.** An answer that went in can still be wrong, so the answers for 286 postings it had never seen were read one by one. Contact details and files aside, it gave 1,003 facts, and **17 of them were wrong or imprecise** (1.7%). Four more mistakes were among the personal questions, which it should decline. One of those was serious: on a form about race it ticked the first choice instead of "Decline to self-identify", because the page's label held the whole list. All 21 are fixed, each with a test that has the real wording.

**What is left to you.** Shikra leaves a required question open when no fact of yours answers it. On 60 of the 118 forms there was none, and on 89 at most two.

**Sending.** Never tried on an employer. It was tested on copies of the forms, among them one that refuses the application, one with a CAPTCHA, one that loses the CV, one whose server takes its time and one that never confirms. Shikra calls an application sent only when the page says so in its own words. Between the press on Submit and that word it counts as "may have gone through", even if Shikra is closed in that moment, and it is not offered again until you have said what became of it.

**Try it yourself**, with postings from your own search:

```powershell
.venv\Scripts\python tools/practice.py --unseen 3 --seed 11   # three postings of each hiring system
```

## Rules it keeps

- **It does not invent.** An answer is a fact of yours, a reply you gave before, or a gap you fill. Drafts are marked and need your yes.
- **It does not claim.** "Sent" needs the employer's own confirmation. Anything else is called unconfirmed.
- **It does not pretend.** It uses the Chrome you have, solves no CAPTCHA, makes no account and hides nothing about itself. It stops there and hands you the window.
- **It does not flood.** At most 15 applications a day and 2 to one employer in 90 days, and never the same job twice: one that may have gone through counts as sent until you say otherwise. You can change the limits.
- **Personal questions are yours.** Gender, disability, community and the like are answered with "prefer not to say", unless you choose to answer.
- **Agreements are yours.** Contracts, NDAs, arbitration and declarations wait for you.
- **Postings are read, never obeyed.** Text that tries to instruct AI tools is shown to you as a warning.
- **Applying on its own** after a search exists, is off, and only works with a high score, on systems where it can send, and when no answer is missing.

## Privacy

Your CVs, facts, answers and applications stay in one folder on your computer (`data`, or `%LOCALAPPDATA%\Shikra` for the Windows app). There is no account, no cloud and no telemetry. API keys go into the Windows Credential Manager.

What leaves your computer: searches of the public index and job boards, reading of postings and of GitHub, and the application itself, to the employer, when you send it. If you switch on Claude, it gets the posting, the questions and what your CV says, without your name, contact details or pay.

The web app answers only to this computer and checks a token on every request. The phone link is off until you switch it on, uses TLS with a certificate the phone pins when it pairs, and opens only for paired phones.

## Limitations

- **Sending was tested on copies of the forms, not on employers.** Filling was tested on real ones.
- Made for India and remote work, for internships and first jobs. Another country can be set, but was not tried.
- Forms in English. LaTeX CVs in the template named above.
- Used on Windows 11 only. The tests of the web app and the form filler pass on Linux too. Nobody has tried macOS.
- The iOS project of the phone app has never been built. The Android app sends no notifications.
- Workday, Oracle, SuccessFactors, iCIMS and most large employers want an account for every company. Shikra opens the page and waits until you have signed in. What it does behind a Workday sign-in is untested.
- SmartRecruiters and some others ask every visitor for a proof that a person is there, and a few turn a program's window away altogether. Then the CV and answers are ready for you to use by hand.
- Drafts by Claude were tested against a stand-in for the API, not with a real account.
- Hiring systems change their pages. The numbers here are from one day.

Read the terms of a site before you let a program use it. You are responsible for what you send.

## Repository layout and tests

```
shikra/            the program: search, score, projects, CV, answers, form filler, web app
phone/             the Flutter app
tests/             376 tests, with copies of the hiring systems' pages
tools/practice.py  practice runs on real postings, for the numbers above
tools/demo/        makes the demo with the invented applicant
tools/desktop/     builds the Windows app
docs/              pictures, video and measurements
```

```powershell
.venv\Scripts\python -m pip install -e ".[desktop,test,build]"
.venv\Scripts\python -m pytest                       # no network needed; test_apply.py and test_panel.py drive Chrome
.venv\Scripts\python tools/desktop/build.py --zip    # the Windows app, into dist
flutter test                                         # in the folder phone: 25 tests, five of them talk to a real server
```

## Credits and license

[MIT](LICENSE). Shikra contains adapted code and knowledge from AIHawk, career-ops and job-application-agent, and ships Preact and htm. Their licenses and what came from where are in [NOTICE](NOTICE). The index of postings is published by the AIHawk project.
