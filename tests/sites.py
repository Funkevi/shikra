"""Small copies of the ways job sites build their forms, written for these tests. Nothing here goes to the network."""
from __future__ import annotations

import re
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STYLE = "<style>body{font:14px sans-serif;margin:20px}.field{margin:12px 0}[role=listbox]{border:1px solid #999;max-height:120px;overflow:auto}.error{color:red}.hide{position:absolute;opacity:0;width:1px;height:1px}</style>"

# A list drawn by the site: an input that opens rows, filters them as you type, and shows the picked row beside itself.
COMBO = """
function combo(id, rows, load){
  const input = document.getElementById(id), box = input.closest('.select__control'), shown = box.querySelector('.select__single-value');
  let menu = null;
  const close = () => { if(menu) menu.remove(); menu = null; input.setAttribute('aria-expanded','false'); input.removeAttribute('aria-controls'); };
  const draw = (list) => { close(); menu = document.createElement('div'); menu.className = 'select__menu'; menu.id = id + '-listbox'; menu.setAttribute('role','listbox');
    input.setAttribute('aria-expanded','true'); input.setAttribute('aria-controls', menu.id);
    if(!list.length) menu.textContent = 'No options';
    list.forEach(r => { const o = document.createElement('div'); o.setAttribute('role','option'); o.textContent = r; o.onmousedown = e => e.preventDefault(); o.onclick = () => { shown.textContent = r; input.value=''; close(); if(window.changed) changed(id, r); }; menu.append(o); });
    box.after(menu); };
  const show = async () => draw(load ? await load(input.value) : rows.filter(r => r.toLowerCase().includes(input.value.toLowerCase())));
  input.onclick = () => menu ? close() : show(); input.oninput = show; input.onblur = () => { input.value=''; close(); };
  input.onkeydown = e => { if(e.key==='Escape') close(); if(e.key==='ArrowDown' && !menu) show(); };
}"""


def combo(id_: str, label: str, star: bool = False) -> str:
    return f'<div class="field"><label id="{id_}-label" for="{id_}">{label}{"*" if star else ""}</label><div class="select__control"><div class="select__single-value"></div><input id="{id_}" role="combobox" aria-haspopup="true" aria-autocomplete="list" aria-expanded="false" type="text" aria-labelledby="{id_}-label" {"aria-required=true" if star else ""}></div></div>'


def text(id_: str, label: str, star: bool = False, kind: str = "text", more: str = "") -> str:
    return f'<div class="field"><label for="{id_}">{label}{"*" if star else ""}</label><input id="{id_}" name="{id_}" type="{kind}" {"aria-required=true" if star else ""} {more}></div>'


def greenhouse(extra: str = "", captcha: bool = False, refuse: bool = False, auto: bool = False) -> str:
    """Boxes, drawn lists, a CV upload, and a confirmation on an address of its own."""
    return f"""<!doctype html><title>Job Application for Software Engineer at Acme</title>{STYLE}<h1>Software Engineer</h1><p>Acme builds things. Thank you for your interest in the role.</p><form onsubmit="return false">
{text("first_name", "First Name", True)}{text("last_name", "Last Name", True)}{text("email", "Email", True)}{text("phone", "Phone", False, "tel")}{combo("candidate-location", "Location (City)", True)}
<div class="field" role="group" aria-labelledby="upload-label-resume"><div id="upload-label-resume">Resume/CV*</div><label class="hide" for="resume">Attach</label><button type="button">Attach</button><input class="hide" id="resume" type="file" accept=".pdf,.doc"><span id="name"></span></div>
{combo("school--0", "School")}{combo("question_1", "Are you legally authorized to work in India?", True)}{text("question_2", "LinkedIn Profile")}
<div class="hide" aria-hidden="true"><label for="website_url">Leave this field blank</label><input id="website_url" name="website_url"></div>
<fieldset><legend>Which programming languages do you use? (up to 3)</legend><label><input type="checkbox" name="langs[]" value="1">Python</label><label><input type="checkbox" name="langs[]" value="2">Cobol</label><label><input type="checkbox" name="langs[]" value="3">Java</label></fieldset>
{combo("gender", "Gender")}{extra}
<button type="submit" onclick="send()">Submit application</button></form>{'<iframe src="https://www.google.com/recaptcha/api2/anchor?k=1" width="304" height="78"></iframe>' if captcha else ""}
<script>{COMBO}
combo('candidate-location', [], async q => (await (await fetch('https://places.test/find?q=' + encodeURIComponent(q))).json()));
combo('school--0', ['Aalto University','Other']); combo('question_1', ['Yes','No']); combo('gender', ['Male','Female','Decline To Self Identify']);
document.getElementById('resume').onchange = e => {{ document.getElementById('name').textContent = e.target.files[0].name; }};
const picked = id => document.getElementById(id).closest('.select__control').querySelector('.select__single-value').textContent;
async function send() {{
  document.querySelectorAll('.error').forEach(e => e.remove());
  const missing = ['first_name','last_name','email'].filter(i => !document.getElementById(i).value).concat(['candidate-location','question_1'].filter(i => !picked(i))).concat(document.getElementById('resume').files.length ? [] : ['resume']);
  if (missing.length || {str(refuse).lower()}) {{ const p = document.createElement('p'); p.className = 'error'; p.setAttribute('role','alert'); p.textContent = {'"This phone number is not valid."' if refuse else '"This field is required: " + missing.join()'}; document.querySelector('form').append(p); return; }}
  const f = new FormData(); f.append('email', document.getElementById('email').value); f.append('resume', document.getElementById('resume').files[0]); f.append('langs', [...document.querySelectorAll('[name="langs[]"]:checked')].map(x => x.parentElement.textContent).join());
  f.append('place', picked('candidate-location')); f.append('trap', document.getElementById('website_url').value);
  await fetch(location.pathname, {{method: 'POST', body: f}});
  history.pushState({{}}, '', location.pathname + '/confirmation'); document.body.innerHTML = '<h1>Thank you for applying.</h1><p>Your application has been received.</p>';
}}
{"setTimeout(function wait(){ picked('question_1') && document.getElementById('resume').files.length && document.getElementById('name').textContent ? setTimeout(send, 2500) : setTimeout(wait, 200) }, 500);" if auto else ""}
</script>"""


ASHBY = f"""<!doctype html><title>Engineer @ Bolt</title>{STYLE}<div class="field"><p>Autofill from resume</p><p>Upload your resume here to autofill key application fields.</p><button>Upload file</button><input type="file" class="hide"></div>
<div class="field"><label class="required" for="_systemfield_name">Name</label><input id="_systemfield_name" name="_systemfield_name" required></div><div class="field"><label class="required" for="_systemfield_email">Email</label><input id="_systemfield_email" name="_systemfield_email" type="email" required></div>
<div class="field"><label class="required" for="_systemfield_resume">Resume</label><button type="button">Upload File</button><input id="_systemfield_resume" type="file" class="hide" required><b id="up"></b></div>
{combo("loc", "Location", True)}
<div class="field"><label class="_required_1 _label" for="aa11">Will you now or in the future require visa sponsorship to work in India?</label><div><button type="button" onclick="pick(this)">Yes</button><button type="button" onclick="pick(this)">No</button><input type="checkbox" name="aa11" class="hide" tabindex="-1"></div></div>
<div class="field"><label class="_required_1" for="bb22">Why do you want to work at Bolt?</label><textarea id="bb22" name="bb22" required></textarea></div><button class="ashby-application-form-submit-button" onclick="send()">Submit Application</button>
<script>{COMBO}
combo('loc', [], async q => q ? (await (await fetch('/api/non-user-graphql?op=ApiAutocompleteGeoLocation', {{method:'POST', body: JSON.stringify({{text:q}})}})).json()) : []);
function pick(b) {{ [...b.parentElement.querySelectorAll('button')].forEach(x => x.className = x === b ? '_option_1 _active_1' : '_option_1'); }}
document.getElementById('_systemfield_resume').onchange = async e => {{ document.getElementById('up').textContent = e.target.files[0].name; await fetch('/api/upload', {{method:'POST', body:'the file'}}).catch(() => 0); }};
async function send() {{ await fetch('/api/submit', {{method:'POST', body: document.getElementById('_systemfield_email').value}}); document.body.innerHTML = '<p>Your application was successfully submitted. We will contact you if there are next steps.</p>'; }}
</script>"""

# The upload fills the name from the CV, and gets it wrong. Afterwards the program must put it right.
LEVER = f"""<!doctype html><title>Acme - Engineer</title>{STYLE}<h2>Engineer</h2><form><ul><li class="application-question"><label><div class="application-label">Resume/CV<span class="required">✱</span></div><a>ATTACH RESUME/CV</a><input id="resume-upload-input" name="resume" type="file" class="hide"><span class="resume-upload-success" style="display:none">Success!</span></label></li>
<li class="application-question"><label><div class="application-label">Full name<span class="required">✱</span></div><input name="name" required></label></li><li class="application-question"><label><div class="application-label">Email<span class="required">✱</span></div><input name="email" type="email" required></label></li>
<li class="application-question"><label><div class="application-label">LinkedIn URL</div><input name="urls[LinkedIn]"></label></li>
<li class="application-question"><div class="application-label">Are you willing to relocate to Bengaluru?<span class="required">✱</span></div><ul><li><label><input type="radio" name="cards[c1][field0]" value="Yes" required>Yes</label></li><li><label><input type="radio" name="cards[c1][field0]" value="No">No</label></li></ul></li>
<li class="application-question"><label><div class="application-label">Notice period</div><select name="cards[c1][field1]"><option value="">Select...</option><option>Immediate</option><option>30 days</option><option>90 days</option></select></label></li></ul>
<button id="btn-submit" type="button" onclick="location='https://jobs.lever.test/acme/1/thanks'">Submit application</button></form>
<script>document.getElementById('resume-upload-input').onchange = () => setTimeout(() => {{ document.querySelector('[name=name]').value = 'Curriculum Vitae'; document.querySelector('.resume-upload-success').style.display = 'inline'; }}, 60);</script>"""

# Lists as buttons with a hidden twin, and an address that is drawn anew when the country changes.
BAMBOO = f"""<!doctype html><title>Careers</title>{STYLE}<p>We make tools.</p><button onclick="document.getElementById('f').hidden=false;this.remove()">Apply for This Job</button><div id="f" hidden><input readonly value="https://acme.bamboohr.test/careers/1" aria-label="Link to This Job">
{text("firstName", "First Name", True)}{text("email", "Email", True)}<div id="address"></div>
<div><p>Resume*</p><div><div><button type="button">Choose File*</button><p id="none">No file selected</p></div><input type="file" aria-label="file-input" required class="hide"></div></div><button type="submit" onclick="document.body.innerHTML='<h2>Thank you! Your application was submitted successfully.</h2>'">Submit Application</button></div>
<script>let n = 0; const LISTS = {{Country: ['India','United States'], State: ['Alaska','Ohio']}};
function draw(country) {{ n += 9; const second = country === 'India' ? 'Province' : 'State';
  document.getElementById('address').innerHTML = `<div class="field"><label for="F-${{n}}">City</label><input id="F-${{n}}"></div>` + (second === 'State' ? list('State', '–Select–') : `<div class="field"><label for="F-${{n+1}}">Province</label><input id="F-${{n+1}}"></div>`) + list('Country', country); }}
function list(name, held) {{ return `<div class="field"><button type="button" aria-haspopup="listbox" aria-expanded="false" aria-label="${{name}} ${{held}}" onclick="openList(this,'${{name}}')">${{held}}</button></div>`; }}
function openList(b, name) {{ const old = document.querySelector('[role=listbox]'); if (old) {{ old.remove(); b.setAttribute('aria-expanded','false'); return; }} b.setAttribute('aria-expanded','true'); const m = document.createElement('div'); m.setAttribute('role','listbox');
  LISTS[name].forEach(r => {{ const o = document.createElement('div'); o.setAttribute('role','option'); o.textContent = r; o.onclick = () => {{ m.remove(); if (name === 'Country') draw(r); else {{ b.textContent = r; b.setAttribute('aria-label', name + ' ' + r); b.setAttribute('aria-expanded','false'); }} }}; m.append(o); }}); b.after(m); b.onkeydown = e => {{ if (e.key === 'Escape') {{ m.remove(); b.setAttribute('aria-expanded','false'); }} }}; }}
draw('United States'); document.querySelector('input[type=file]').onchange = e => {{ document.getElementById('none').textContent = e.target.files[0].name; }};</script>"""

SHADOW = """<!doctype html><title>Shadow</title><my-form></my-form><script>customElements.define('my-form', class extends HTMLElement { constructor() { super(); this.attachShadow({mode:'open'}).innerHTML = `<label for="fn">First name *</label><input id="fn"><label for="em">Email *</label><input id="em" type="email"><label for="cl">When can you start? *</label><input id="cl" placeholder="DD/MM/YYYY"><button>Submit</button>`; } });</script>"""

CLOSED = "<!doctype html><title>Jobs</title><h1>Current openings</h1><p>The job you are looking for is no longer open.</p>" + "<p>We are always glad to hear from people who like to build things with others.</p>" * 4
LOGIN = "<!doctype html><title>Sign in</title><h1>Sign in to apply</h1><p>You need an account to apply for this job at our company, so that we can keep you posted.</p><label>Email<input type=email></label><label>Password<input type=password></label>" + "<p>Terms apply to all accounts on this site.</p>" * 6

# A job board of Manatal's kind: the form is behind a link in other words, no label is tied to its box, and the box to tick has only words beside it.
BEHIND = f"""<!doctype html><title>Intern</title>{STYLE}<h1>Web Developer Intern</h1><p>{"We build web shops for small firms all over the world. " * 5}</p><a href="/acme/job/1/apply">Apply for Position</a>"""
UNTIED = f"""<!doctype html><title>Intern</title>{STYLE}<form onsubmit="return false"><div class="form-group"><label for="">Full Name: <span>*</span></label><div><input type="text" placeholder="Full Name" id="field1"></div></div><div class="form-group"><label for="">Email: <span>*</span></label><div><input type="text" placeholder="Email" id="field2"></div></div>
<div class="form-group"><label for="">Phone: <span>*</span></label><div><input type="text" placeholder="Phone" id="field3"></div></div><div class="form-group"><label for="">Resume: <span>*</span></label><div><input type="file" id="field4"><label>Choose file</label></div></div>
<div><input type="checkbox" name="terms" value="checked"><span> I agree to the <a href="/terms">terms and conditions</a></span><br></div><button type="submit">Apply</button></form>"""

# Zoho and Keka: names on an element round the box, a list of calling codes before the number, a hidden search box, a list drawn over the real one, pay as a bare number, and a picture to read.
SPLIT = f"""<!doctype html><title>Trainee</title>{STYLE}<form onsubmit="return false">
<x-list cx-prop-label="Salutation"><div role="combobox" tabindex="0" aria-expanded="false" onclick="open_(this,['Mr.','Ms.'])">-None-</div></x-list><x-text cx-prop-label="First Name"><div class="mandatoryField"><input name="rec-1"></div></x-text><x-text cx-prop-label="Email"><div class="mandatoryField"><input name="rec-2"></div></x-text>
<x-phone cx-prop-label="Mobile"><div class="cxGroupMandatoryField"><div role="combobox" tabindex="0" id="code" aria-expanded="false" onclick="open_(this,['Canada +1','United States +1','Bangladesh +880','India +91'])">+1</div><span style="display:none"><input type="search" placeholder="Search country"></span><input name="rec-3" maxlength="13" oninput="this.value=this.value.replace(/[^0-9]/g,'')"></div></x-phone>
<div class="row"><label for="cur">Current Salary *</label><div><select id="cur" aria-hidden="true">{"".join(f"<option>{c}</option>" for c in ("", "AFN", "ALL", "AOA", "ARS", "INR", "USD"))}</select><span class="select2-container"><span role="combobox" tabindex="0">Select</span></span></div><div><input id="pay" aria-label="Current Salary *" oninput="this.value=this.value.replace(/[^0-9]/g,'')"></div></div>
<div class="row"><label for="hope">Expected Salary</label><input id="hope" oninput="this.value=this.value.replace(/[^0-9]/g,'')"></div>
<div class="row"><p>This will auto-fill the fields below. 10MB max file size.</p><input type="file" id="resume-upload" onchange="fetch('https://store.s3.us-west-2.amazonaws.com/', {{method: 'POST', body: 'name=\"key\"\\r\\n\\r\\nx'}}).then(r => {{ document.getElementById('kept').textContent = r.ok ? this.files[0].name : 'failed'; }})"><b id="kept"></b></div>
<div class="crc-captcha"><input type="text" placeholder="Type below image text"></div><button type="submit">Submit Application</button></form>
<script>function open_(at, rows) {{ const m = document.createElement('div'); m.setAttribute('role', 'listbox'); at.setAttribute('aria-expanded', 'true'); rows.forEach(r => {{ const o = document.createElement('div'); o.setAttribute('role', 'option'); o.textContent = r; o.onclick = () => {{ at.textContent = r; m.remove(); at.setAttribute('aria-expanded', 'false'); }}; m.append(o); }}); at.after(m); at.onkeydown = e => {{ if (e.key === 'Escape') {{ m.remove(); at.setAttribute('aria-expanded', 'false'); }} }}; }}</script>"""

# Eightfold: a list that only Escape closes, whose rows something else lies over. And a page of jobs with a place for a CV is no application.
STAYS = f"""<!doctype html><title>Associate</title>{STYLE}{text("n", "First Name", True)}{text("e", "Email", True, "email")}{text("lost", "Email address without domain", False, "text", 'style="opacity:0"')}
{"".join(f'<div class="field"><label id="l{i}">{name}*</label><input id="i{i}" role="combobox" aria-expanded="false" aria-controls="m{i}" aria-labelledby="l{i}" onclick="show({i})" onkeydown="event.key===`Escape` && hide({i})"></div>' for i, name in enumerate(("Source", "Are you 18 years of age or older?", "Preferred Language")))}<button type="submit">Submit</button><div id="over" style="position:fixed;inset:0;pointer-events:none"></div>
<script>const L = [['Agency', 'Acme.com', 'LinkedIn'], ['Yes', 'No'], ['Deutsch (German)', 'English US (English US)']]; const at = i => document.getElementById('i' + i);
function show(i) {{ if (document.getElementById('m' + i)) return; const m = document.createElement('div'); m.id = 'm' + i; m.setAttribute('role', 'listbox'); at(i).setAttribute('aria-expanded', 'true'); L[i].forEach(r => {{ const o = document.createElement('button'); o.type = 'button'; o.setAttribute('role', 'option'); o.textContent = r; o.onclick = () => {{ at(i).value = r; hide(i); }}; m.append(o); }}); const lid = document.createElement('div'); lid.style = 'position:relative'; lid.innerHTML = '<i style="position:absolute;inset:0;z-index:9"></i>'; lid.append(m); at(i).after(lid); }}
function hide(i) {{ const m = document.getElementById('m' + i); if (m) m.parentElement.remove(); at(i).setAttribute('aria-expanded', 'false'); }}</script>"""
SEARCH = f"""<!doctype html><title>Careers</title>{STYLE}<p>{"Find your next job with us, all over the world. " * 5}</p><input role="combobox" aria-label="Search for job title or keywords"><input role="combobox" aria-label="Search for location"><p>Use AI to find out how well you match</p><input type="file"><button onclick="location='/stays'">Apply Now</button>"""
FIRST = f"""<!doctype html><title>Apply</title>{STYLE}<h1>Data Engineer</h1><p>{"We make engines. " * 14}</p>{text("primary-email", "Email Address", True, "email")}<label><input type="checkbox" required> I agree with the privacy notice</label><button>Next</button>"""

# SuccessFactors: Apply opens a menu, and the menu a page to sign up on. Its own Apply button sends that form, so it is never pressed on the way.
MENU = f"""<!doctype html><title>Java</title>{STYLE}<p>{"We write Java. " * 20}</p><button type="button" aria-haspopup="true" onclick="document.getElementById('m').hidden=false">Apply now</button>
<ul id="m" hidden><li><a role="menuitem" href="#" onclick="location='/careers';return false">Apply Now</a></li><li><a role="menuitem" href="#" onclick="location='/linkedin'">Start apply with LinkedIn</a></li></ul><h2>Other jobs</h2><a href="/job/2">Apply Now</a>"""
SIGN_UP = f"""<!doctype html><title>Create an account</title>{STYLE}<form method="post" action="/careers/send">{text("u", "Valid Email", True)}{text("p", "Choose Password", True, "password")}{text("f", "First Name", True)}{text("l", "Last Name", True)}{text("t", "Phone Number:", True, "tel")}<button type="submit">Apply</button></form>"""
LOG_IN = f"""<!doctype html><title>Junior .NET</title>{STYLE}<p>{"Develop software. " * 20}</p><p>Am I a good fit?</p><input type="file"><a href="/login">Log in to apply</a>"""
SHORT = f"""<!doctype html><title>Join us</title>{STYLE}<p>{"We are hiring. " * 20}</p><form method="post" action="/lead">{text("n", "Name")}{text("e", "Email", False, "email")}<button type="submit">Apply</button></form>"""

# Phenom: a link among links to other jobs, a box for job alerts that is no application, then a form of several pages, all of it one group, behind a dialog about cookies, and drawn anew once the CV is in.
ALERTS = f"""<!doctype html><title>.NET</title>{STYLE}<p>{"Our engineers build. " * 20}</p><label><input type="checkbox" name="save-1"> Save this job</label><label><input type="checkbox" name="save-2"> Save that job</label>{text("a", "Enter Email address", True, "email")}<a href="/apply" target="_self">Apply Now<br>(opens the form)</a><h2>Similar jobs</h2><a href="/job/2">Apply Now</a>"""
STEPS = f"""<!doctype html><title>Apply</title>{STYLE}<div aria-hidden="true"><fieldset id="all"></fieldset><button type="button">Next</button></div><div role="dialog" style="position:fixed;top:40px;left:80px;width:400px;height:300px;background:#fff;z-index:9"><p>Your Privacy Matters</p><button>Accept all cookies</button><button>Manage cookies</button></div>
<script>const F = `<div class="field"><label for="cv">Resume</label><input type="file" id="cv" onchange="setTimeout(draw, 300)"></div>{text("fn", "First Name", True)}{text("ln", "Last Name", True)}{text("em", "Email", True, "email")}
<div class="field"><label>Device Type* <span>Please Select</span><select id="dt" required><option value="">Please Select</option><option>Telephone</option><option>Mobile</option></select></label></div>{text("ph", "Phone number", True, "tel")}
<div><input type="checkbox" id="c1"><label for="c1">By checking this box, I consent to receive conversational and promotional messages. Reply STOP to opt out. Message and data rates may apply, and frequency may vary.</label></div>
<div><input type="checkbox" id="c2" required><label for="c2">I declare that I have read the Job Applicant Privacy Notice, and I agree that Acme processes my personal data for the purposes of finding matches with other jobs.</label></div>`; function draw() {{ const had = document.getElementById('cv'); const all = document.getElementById('all'); all.innerHTML = F; if (had) document.getElementById('cv').replaceWith(had); }} draw();</script>"""

# Greenhouse: the CV goes straight to a file store, and the page counts it only once the progress bar was full.
UPLOAD = f"""<!doctype html><title>Engineer</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}<div class="field"><label for="cv">Resume*</label><input type="file" id="cv" name="resume" aria-required="true"></div><div id="rest"></div>
<script>document.getElementById('cv').onchange = e => {{ let full = false; const x = new XMLHttpRequest(), d = new FormData(); d.append('key', 'cv/1.pdf'); d.append('file', e.target.files[0]); x.open('POST', 'https://acme.s3.amazonaws.com/');
x.upload.onprogress = p => {{ full = p.loaded === p.total; }}; x.onload = () => {{ if (full) document.getElementById('rest').innerHTML = `{text("c", "City", True)}`; }}; x.send(d); }};</script>"""

# Pages whose upload script is not ready at first: one does not notice the file, one breaks on it. Another sends it to its own server, which a practice run holds back.
def late(first: str, then: str = "taken(f)") -> str:
    return f"""<!doctype html><title>Engineer</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}<div class="field"><label for="cv">Resume*</label><button type="button">Attach</button><input class="hide" type="file" id="cv" name="resume" aria-required="true"><p id="s">PDF or Word, up to 5 MB</p></div><div id="rest"></div>
<script>let ready = false; setTimeout(() => {{ ready = true; }}, 3000); const say = w => {{ document.getElementById('s').textContent = w; }};
const taken = f => {{ say(f.name); document.getElementById('rest').innerHTML = `{text("c", "City", True)}`; }};
document.getElementById('cv').onchange = async e => {{ const f = e.target.files[0]; say('PDF or Word, up to 5 MB'); if (!ready) {{ {first}; return; }} {then}; }};</script>"""


LATE, BREAKS = late(""), late("say(\"Cannot read properties of undefined (reading 'uploadFile')\")")
OWN = late("send(f)", "send(f)").replace("const say", "const send = async f => { const d = new FormData(); d.append('cv', f); try { await fetch('/upload', {method: 'POST', body: d}); taken(f); } catch (x) { say('Upload failed. Try again.'); } }; const say")

# Manatal: a box that only its calendar (flatpickr) can fill. Workable breaks a long file name in the middle.
PICKER = f"""<!doctype html><title>Intern</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("d", "When can you start the internship?", True, "text", "readonly")}{text("p", "Promo dates", True, "text", 'readonly')}
<div class="field"><label for="cv">Resume*</label><button type="button">Upload</button><input class="hide" type="file" id="cv" name="resume" aria-required="true"><div id="s"></div></div>
<script>const box = document.getElementById('d'); box._flatpickr = {{ selectedDates: [], close() {{}}, setDate(day, tell, shape) {{ if (shape !== 'Y-m-d' || !tell) return; this.selectedDates = [new Date(day)]; box.value = day.split('-').reverse().join('.'); }} }};
document.getElementById('cv').onchange = e => {{ const f = e.target.files[0].name; document.getElementById('s').innerHTML = '<p>' + f.slice(0, 14) + '</p><p>' + f.slice(14) + '</p>'; }};</script>"""

# Workable draws its upload anew after each try, under a name it makes up. A second try can work, or none does.
def redraws(fails: int) -> str:
    return f"""<!doctype html><title>Engineer</title>{STYLE}<div class="field"><span id="rl">Resume*</span><div id="box"></div></div>{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("c", "City", True)}
<div id="cookies" style="position:fixed;inset:0;background:#0009;color:#fff">This website uses cookies to improve your experience. <button onclick="document.title='all'">Accept all</button><button onclick="this.parentElement.remove()">Decline all</button></div>
<script>const names = ['QyX3rJBmnPxsWeRI', 'iTIUHgQP5lRiGnGY', 'zW8kLmN2pQrS7tUv', 'B4nM9xKc2LpQ7wEr', 'h7Jk3LmPq9RsT2vW', 'Xc5Vb8Nm1Qw4ErTy', 'u6Io9Pa2Sd5FgHjK', 'Lz3Xc6Vb9Nm2QwEr', 'T5yU8iO1pA4sDfGh', 'J7kL2zX5cV8bNmQw']; let tries = 0;
const draw = said => {{ const at = document.getElementById('box'); at.innerHTML = '<p>' + said + '</p><button type="button">Choose file</button> or drag and drop here<input class="hide" type="file" aria-labelledby="rl" aria-required="true" id="input_files_input_' + names[tries % 10] + '">';
  at.querySelector('input').onchange = e => {{ const f = e.target.files[0].name; tries++; setTimeout(() => draw(tries <= {fails} ? 'Something went wrong. We are working on this, please try again later.' : f), 120); }}; }}; draw('');</script>"""


# An upload that is drawn anew many times a second while it is busy.
FLICKERS = f"""<!doctype html><title>Engineer</title>{STYLE}<div class="field"><span id="rl">Resume*</span><div id="box"></div></div>{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("c", "City", True)}
<script>const draw = said => {{ const at = document.getElementById('box'); at.innerHTML = '<p>' + said + '</p><input class="hide" type="file" aria-labelledby="rl" aria-required="true" id="cv">';
  at.querySelector('input').onchange = e => {{ const f = e.target.files[0].name, end = Date.now() + 2500, go = () => {{ const busy = Date.now() < end; draw(busy ? 'One moment' : f); if (busy) setTimeout(go, 5); }}; go(); }}; }}; draw('');</script>"""

# Something of the site's lies over the whole page, so that nothing can be pressed.
COVERED = f"""<!doctype html><title>Engineer</title>{STYLE}<form method="post">{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("c", "City", True)}<label>Resume <input type="file" name="resume" required></label>
<button type="submit">Submit application</button></form><div style="position:fixed;inset:0;background:#0001">One moment</div>"""

# Lever's form on equal opportunity: a label round the whole question on race, and a name and a date that show up once the one on disabilities is answered.
RACES = ["Hispanic or Latino", "White (Not Hispanic or Latino)", "Asian (Not Hispanic or Latino)", "Two or More Races (Not Hispanic or Latino)", "Decline to self-identify"]
EQUAL = f"""<!doctype html><title>Acme - Engineer</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("c", "City", True)}
<div class="application-question"><label><div class="application-label multiple-choice">Race</div><div class="application-field"><ul>{"".join(f'<li><label><input type="radio" name="eeo[race]" value="{r}"><span>{r}</span>{"" if "Decline" in r else "<div>All about them.</div>"}</label></li>' for r in RACES)}</ul></div></label></div>
<div class="application-question"><label><div class="application-label">Disability status</div><select name="eeo[disability]" onchange="document.getElementById('sign').style.display=''"><option value="">Select ...</option><option>Yes, I have a disability, or have had one in the past</option><option>No, I do not have a disability and have not had one in the past</option><option value="x">I do not want to answer </option></select></label></div>
<div id="sign" style="display:none"><div class="application-question"><label><div class="application-label">Name</div><input type="text" name="eeo[disabilitySignature]" placeholder="Enter your full name" required></label></div><div class="application-question"><label><div class="application-label">Date</div><input type="text" name="eeo[disabilitySignatureDate]" placeholder="MM/DD/YYYY" required></label></div></div>"""

# JazzHR ties the words of a question to a hidden box, and gives each square button a name of its own.
SQUARES = f"""<!doctype html><title>Engineer</title>{STYLE}{text("n", "First name", True)}{text("e", "Email", True, "email")}{text("m", "Mobile / Whatsapp: *", True)}{"".join(f'<div class="form-group"><label for="q{n}">{asks}<i class="asterisk">*</i></label><input type="hidden" id="q{n}" name="questionnaire[{n}]">' + "".join(f'<label class="checkbox" for="box-{n}-{i}"><input type="checkbox" class="resumator-questionnaire-checkbox" id="box-{n}-{i}" name="box-{n}-{i}" value="{o}">{o}</label>' for i, o in enumerate(choices)) + "</div>" for n, asks, choices in ((1, "Are you legally authorized to work in India?", ("Yes", "No")), (2, "Have you used vector search in a product?", ("Yes", "No")), (3, "Which of these do you know?", ("Python", "COBOL")), (4, "By submitting this form you understand that you will be subject to our Privacy Policy", ("Yes",))))}
<div class="resumator-field-wrapper"><div class="resumator-label">Which of these have you used at work?*</div><div class="resumator-input"><input type="hidden" name="questionnaire[5]">{"".join(f'<label class="checkbox" for="box-5-{i}"><input type="checkbox" class="resumator-questionnaire-checkbox" id="box-5-{i}" name="box-5-{i}" value="{o}">{o}</label>' for i, o in enumerate(("Kafka", "Hadoop")))}</div></div>"""

# Its own server turns it away for asking too often, and it says only that something is wrong.
SLOW = f"""<!doctype html><title>Jobs</title>{STYLE}<h1>Jobs</h1><p id="t">Loading</p><script>fetch('/api/form').then(r => {{ document.getElementById('t').textContent = 'Oops, something is wrong here. ' + 'We are looking into it and will be back soon. '.repeat(8); }});</script>"""

# A banner about cookies comes when the form is there already, and the form goes with it.
VANISHES = f"""<!doctype html><title>Engineer</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("c", "City", True)}
<script>const wait = () => document.querySelector('[data-shikra]') ? setTimeout(() => {{ document.body.insertAdjacentHTML('beforeend', '<div style="position:fixed;bottom:0;background:#fff">We use cookies. <button onclick="document.body.innerHTML = `<h1>Engineer</h1>` + `We build things that last. `.repeat(20)">Reject all</button></div>'); }}, 1300) : setTimeout(wait, 20); wait();
setInterval(() => fetch('/ping'), 300);</script>"""

# Each answer brings another question.
ENDLESS = f"""<!doctype html><title>Engineer</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}<div id="more"></div>
<script>let n = 0; const next = () => {{ const d = document.createElement('div'); d.className = 'field'; n++; d.innerHTML = '<label for="x' + n + '">City, for the ' + n + '. time*</label><input id="x' + n + '" aria-required="true">'; document.getElementById('more').append(d); d.querySelector('input').addEventListener('input', next, {{once: true}}); }}; next();</script>"""

# JazzHR folds its upload away until its link is pressed.
FOLDED = f"""<!doctype html><title>Engineer</title>{STYLE}<form onsubmit="return false">{text("n", "Full name", True)}{text("e", "Email", True, "email")}<div class="field"><label for="cv">Resume*</label><div id="choose"><a id="up" href="#">Attach resume</a> or <a href="#">Paste resume</a></div>
<div id="place" style="display:none">Attach resume as .pdf or .doc (limit 5MB) or <a href="#">Paste resume</a><input type="file" id="cv" name="resume" aria-required="true"></div></div>{text("c", "City", True)}</form>
<script>document.getElementById('up').onclick = e => {{ e.preventDefault(); document.getElementById('choose').remove(); document.getElementById('place').style.display = ''; }};</script>"""
PICKED = f"""<!doctype html><title>Engineer</title>{STYLE}<form onsubmit="return false">{text("n", "Full name", True)}{text("e", "Email", True, "email")}<div class="field"><label for="cv">Resume*</label><button type="button" id="up">Upload</button><input class="hide" type="file" id="cv" name="resume" aria-required="true"><b id="s"></b></div>{text("c", "City", True)}</form>
<script>let asked = false; const cv = document.getElementById('cv'); document.getElementById('up').onclick = () => {{ asked = true; cv.click(); }}; cv.onchange = () => {{ if (asked) document.getElementById('s').textContent = cv.files[0].name; }};</script>"""

# DataDome puts its own page in front of a site. Others draw letters to type. Some let nobody in without an account elsewhere.
PERSON = """<!doctype html><title>site.test</title><iframe src="https://geo.captcha-delivery.com/captcha/?cid=1" width="600" height="400"></iframe>"""
LETTERS = f"""<!doctype html><title>Engineer</title>{STYLE}<form onsubmit="return false">{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("p", "Phone", True, "tel")}<img alt="letters" width="120" height="40"><input type="text" id="captcha_code" placeholder="Type the letters"><button type="submit">Submit</button></form>"""
ELSEWHERE = f"""<!doctype html><title>Careers</title>{STYLE}<h1>Welcome</h1><p>{"Build the future with us. " * 20}</p><button>Sign in using Microsoft</button><button>Sign in using Google</button>"""

MOMENT = f"""<!doctype html><title>Acme</title>{STYLE}<div id="t">This job is no longer available.</div><p>{"We are always looking for talented people. " * 9}</p><div><button onclick="this.parentElement.remove(); document.getElementById('t').remove()">Decline all</button></div>"""

# Workable: a calendar that opens with its box, only takes typed dates, and takes every key while it is open.
CALENDAR = f"""<!doctype html><title>Intern</title>{STYLE}{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("g", "Graduation Year", True, "text", 'placeholder="MM/DD/YYYY" onfocus="cal(true)"')}{text("c", "City", True)}<button type="submit">Submit</button><div id="cal" class="x-datepicker"></div>
<script>let typed = false; const box = document.getElementById('cal'); function cal(on) {{ box.innerHTML = on ? '<select aria-label="Select month"><option>May</option></select>' + '<i role="gridcell">1</i>'.repeat(30) : ''; }}
document.addEventListener('keydown', e => {{ typed = true; if (e.key === 'Escape' || e.key === 'Tab') cal(false); }}, true); document.addEventListener('input', e => {{ if (e.target.id === 'g' ? !typed : box.children.length) e.target.value = ''; }}, true);</script>"""

PAGES: dict[str, str] = {
    r"redraws\.test/apply$": redraws(1), r"refuses\.test/apply$": redraws(99), r"flickers\.test/apply$": FLICKERS, r"covered\.test/apply$": COVERED, r"equal\.test/apply$": EQUAL, r"squares\.test/apply$": SQUARES, r"slow\.test/apply$": SLOW, r"endless\.test/apply$": ENDLESS, r"vanishes\.test/apply$": VANISHES,
    r"picker\.test/apply$": PICKER, r"folded\.test/apply$": FOLDED, r"picked\.test/apply$": PICKED, r"late\.test/apply$": LATE, r"breaks\.test/apply$": BREAKS, r"own\.test/apply$": OWN,
    r"upload\.test/apply$": UPLOAD, r"person\.test/job/1$": PERSON, r"captcha-delivery\.com/": "<!doctype html><h1>Slide to the right</h1>", r"letters\.test/apply$": LETTERS, r"elsewhere\.test/job/1$": ELSEWHERE,
    r"calendar\.test/apply$": CALENDAR, r"moment\.test/job/1$": MOMENT,
    r"unify\.test/job/1$": MENU, r"unify\.test/careers$": SIGN_UP, r"builtin\.test/job/1$": LOG_IN, r"short\.test/job/1$": SHORT, r"phenom\.test/job/1$": ALERTS, r"phenom\.test/apply$": STEPS,
    r"manatal\.test/acme/job/1$": BEHIND, r"manatal\.test/acme/job/1/apply$": UNTIED, r"split\.test/apply$": SPLIT, r"eightfold\.test/careers$": SEARCH, r"eightfold\.test/stays$": STAYS, r"oracle\.test/apply$": FIRST,
    r"job-boards\.greenhouse\.test/acme/jobs/1$": greenhouse(),
    r"job-boards\.greenhouse\.test/acme/jobs/2$": greenhouse(refuse=True),
    r"job-boards\.greenhouse\.test/acme/jobs/3$": greenhouse(captcha=True),
    r"job-boards\.greenhouse\.test/acme/jobs/4$": greenhouse(auto=True),
    r"job-boards\.greenhouse\.test/acme/jobs/5$": greenhouse(extra='<div class="field"><label for="q9">Tell us about a hard bug you fixed*</label><textarea id="q9" name="q9" aria-required="true"></textarea></div>'),
    r"job-boards\.greenhouse\.test/acme/jobs/6$": CLOSED,
    r"job-boards\.greenhouse\.test/acme/jobs/7$": greenhouse().replace("Resume/CV*", "Resume/CV").replace("? [] : ['resume']", "? [] : []").replace("document.getElementById('name').textContent = e.target.files[0].name", "document.getElementById('name').textContent = 'The file could not be uploaded'"),
    r"jobs\.ashbyhq\.test/bolt/1/application$": ASHBY,
    r"jobs\.lever\.test/acme/1/apply$": LEVER,
    r"jobs\.lever\.test/acme/1/thanks": "<h1>Application submitted!</h1>",
    r"acme\.bamboohr\.test/careers/1$": BAMBOO,
    r"shadow\.test/apply$": SHADOW,
    r"login\.test/job$": LOGIN,
    r"google\.com/recaptcha": "<!doctype html><body style='background:#eee'>I'm not a robot</body>",
}
SENT: list[tuple[str, str, bytes]] = []  # everything that reached a site and was not a plain read


@contextmanager
def office(says: str, wait: float = 0):
    """An employer's own server, a real one on this computer. It takes its time to answer an application, which the pages above cannot: they would hold up the browser itself."""

    class Desk(BaseHTTPRequestHandler):
        def do_GET(self):
            self.reply(f"""<!doctype html><title>Engineer</title>{STYLE}<form method="post" enctype="multipart/form-data">{text("n", "Full name", True)}{text("e", "Email", True, "email")}{text("c", "City", True)}
            <label>Resume <input type="file" name="resume" required></label><button type="submit">Submit application</button></form>""")

        def do_POST(self):
            got.append(self.rfile.read(int(self.headers["content-length"])))
            time.sleep(wait)
            self.reply(says)

        def reply(self, html):
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode())

        def log_message(self, *_):
            pass

    got: list[bytes] = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Desk)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/apply", got
    finally:
        server.shutdown()
        server.server_close()


def serve(context) -> None:
    """Puts these pages behind their addresses. Any other address gets nothing."""

    def answer(route):
        request = route.request
        if request.url.startswith("http://127.0.0.1:"):
            return route.continue_()  # an office of these tests
        if request.method not in ("GET", "HEAD"):
            SENT.append((request.method, request.url, request.post_data_buffer or b""))
        if "places.test" in request.url or "ApiAutocompleteGeoLocation" in request.url:
            asked = (request.url + (request.post_data or "")).lower()
            rows = '["Bengaluru, Karnataka, India", "Bengaluru, Ohio, United States"]' if "bengaluru" in asked else "[]"
            return route.fulfill(status=200, content_type="application/json", body=rows, headers={"access-control-allow-origin": "*"})
        for rule, html in PAGES.items():
            if request.method == "GET" and re.search(rule, request.url):
                return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
        return route.fulfill(status=429 if request.url.startswith("https://slow.test/api/") else 200 if request.method == "POST" else 404, content_type="text/plain", body="")

    context.route("**/*", answer)
