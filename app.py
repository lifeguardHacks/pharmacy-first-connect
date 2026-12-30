"""
Pharmacy First Connect — demonstration MVP
------------------------------------------
A connected patient screening + pharmacy referral prototype.

IMPORTANT:
- DEMONSTRATION SOFTWARE ONLY. Not for live patient use.
- Questionnaire content is a draft information-collection scaffold, NOT a validated
  NHS Pharmacy First clinical decision rule, diagnostic tool, or eligibility engine.
- It does not determine clinical eligibility, diagnose, recommend treatment, or
  automatically reject/escalate referrals.
- A pharmacist must review every submission and follow the current NHS England
  service specification, clinical pathway, relevant PGD/protocol and local policy.
- Do not enter real patient information into this demonstration deployment.
"""

from __future__ import annotations

import os
import json
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import (
    Flask, abort, flash, g, redirect, render_template_string,
    request, session, url_for
)
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DATABASE_PATH", APP_DIR / "pharmacy_first_connect.db"))

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-secret-before-deployment"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
)

DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"

# These are intentionally framed as information-collection prompts.
# Clinical content and routing logic must be clinically reviewed and mapped
# question-by-question to the current NHS England pathways and PGDs before use.
PATHWAYS = {
    "uti": {
        "name": "Urinary tract infection (UTI)",
        "short": "UTI",
        "age": "NHS Pharmacy First clinical pathway: women aged 16–64",
        "intro": "Tell us about your urinary symptoms. The pharmacy team will review your answers and confirm the appropriate next step.",
        "icon": "💧",
        "groups": [
            ("Your symptoms", [
                ("main_symptoms", "Which symptoms are you experiencing?", "multi", ["Pain or burning when passing urine", "Needing to pass urine more often", "Sudden urgency to pass urine", "Pain in the lower tummy", "Blood in the urine", "Cloudy or unusual-smelling urine", "Other urinary symptoms", "Not sure"]),
                ("onset", "When did the symptoms start?", "single", ["Today", "1–2 days ago", "3–5 days ago", "6–7 days ago", "More than 7 days ago", "Not sure"]),
                ("progression", "How have the symptoms changed?", "single", ["Getting worse", "Staying about the same", "Starting to improve", "Come and go", "Not sure"]),
                ("fever", "Have you had a fever, shaking chills or felt unusually hot and shivery?", "yesno", []),
                ("loin_pain", "Do you have pain in your back or side, below the ribs?", "yesno", []),
                ("vomiting", "Have you been sick or unable to keep fluids down?", "yesno", []),
                ("very_unwell", "Do you feel seriously unwell, faint, confused or unusually drowsy?", "yesno", []),
            ]),
            ("Relevant health information", [
                ("pregnancy", "Are you pregnant, could you be pregnant, or have you recently given birth?", "single", ["Yes", "No", "Unsure", "Prefer not to say"]),
                ("breastfeeding", "Are you currently breastfeeding?", "yesno", []),
                ("recurrent", "Have you had repeated UTIs or been told you have recurrent UTIs?", "yesno", []),
                ("kidney_history", "Have you been diagnosed with a kidney, bladder or urinary tract condition?", "yesno", []),
                ("catheter", "Do you currently have a urinary catheter, stent or other urinary device?", "yesno", []),
                ("immunosuppressed", "Are you immunosuppressed or receiving treatment that affects your immune system?", "yesno", []),
                ("diabetes", "Have you been diagnosed with diabetes?", "yesno", []),
                ("vaginal_symptoms", "Do you also have vaginal discharge, itching, irritation or genital symptoms?", "yesno", []),
            ]),
            ("Medication and previous treatment", [
                ("antibiotics", "Have you taken antibiotics for this problem recently?", "single", ["Yes, within the last month", "Yes, 1–3 months ago", "Yes, more than 3 months ago", "No", "Not sure"]),
                ("medicines", "Please list your regular medicines and any medicines taken for these symptoms.", "textarea", []),
                ("allergies", "Do you have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
    "sore-throat": {
        "name": "Sore throat",
        "short": "Sore throat",
        "age": "NHS Pharmacy First clinical pathway: age 5 years and over",
        "intro": "Answer a few questions about the sore throat. A pharmacist may need to examine the throat before deciding what care is appropriate.",
        "icon": "🗣️",
        "groups": [
            ("Your symptoms", [
                ("onset", "When did the sore throat start?", "single", ["Today", "1–2 days ago", "3–5 days ago", "6–7 days ago", "More than 7 days ago", "Not sure"]),
                ("fever", "Have you had a fever or felt feverish?", "yesno", []),
                ("cough", "Do you have a cough or a runny nose?", "yesno", []),
                ("swallow", "Are you having difficulty swallowing?", "single", ["No", "Some discomfort", "Significant difficulty", "Unable to swallow fluids or saliva", "Not sure"]),
                ("voice", "Has your voice become muffled or noticeably different?", "yesno", []),
                ("mouth_open", "Are you having difficulty opening your mouth?", "yesno", []),
                ("breathing", "Are you having difficulty breathing?", "yesno", []),
                ("drooling", "Are you drooling or unable to swallow your saliva?", "yesno", []),
                ("symptoms", "What else are you experiencing?", "multi", ["Tonsil swelling", "White patches or spots on tonsils", "Tender/swollen neck glands", "Headache", "Rash", "Earache", "None of these", "Not sure"]),
            ]),
            ("Relevant health information", [
                ("age_context", "Is the patient aged 5 years or over?", "single", ["Yes", "No", "Not sure"]),
                ("immunosuppressed", "Is the patient immunosuppressed or receiving immune-suppressing treatment?", "yesno", []),
                ("recurrent", "Have you had repeated episodes of sore throat recently?", "yesno", []),
                ("medicines", "Please list regular medicines and any treatment already tried.", "textarea", []),
                ("allergies", "Do you have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
    "sinusitis": {
        "name": "Acute sinusitis",
        "short": "Sinusitis",
        "age": "NHS Pharmacy First clinical pathway: age 12 years and over",
        "intro": "Tell us about your nasal and facial symptoms. The pharmacist will review the history and decide whether an examination or another care route is needed.",
        "icon": "🌬️",
        "groups": [
            ("Your symptoms", [
                ("onset", "How long have you had these symptoms?", "single", ["Less than 10 days", "10 days or longer", "More than 3 weeks", "Not sure"]),
                ("nasal", "Which nasal symptoms do you have?", "multi", ["Blocked nose", "Runny nose", "Thick or coloured nasal discharge", "Reduced sense of smell", "None", "Not sure"]),
                ("facial_pain", "Do you have pain, pressure or tenderness around your cheeks, eyes or forehead?", "yesno", []),
                ("unilateral", "Is the facial pain mainly on one side?", "yesno", []),
                ("fever", "Have you had a fever or felt feverish?", "yesno", []),
                ("worsening", "Did symptoms improve and then become worse again?", "yesno", []),
                ("eye_swelling", "Do you have swelling or redness around an eye?", "yesno", []),
                ("vision", "Have you had double vision, reduced vision or other new visual changes?", "yesno", []),
                ("frontal_headache", "Do you have a severe or unusual frontal headache?", "yesno", []),
            ]),
            ("Relevant health information", [
                ("age_context", "Is the patient aged 12 years or over?", "single", ["Yes", "No", "Not sure"]),
                ("immunosuppressed", "Are you immunosuppressed or receiving immune-suppressing treatment?", "yesno", []),
                ("other_conditions", "Do you have any significant long-term conditions or recent sinus surgery?", "textarea", []),
                ("medicines", "Please list regular medicines and treatments tried for these symptoms.", "textarea", []),
                ("allergies", "Do you have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
    "ear-infection": {
        "name": "Acute otitis media (ear infection)",
        "short": "Ear infection",
        "age": "NHS Pharmacy First clinical pathway: age 1–17 years",
        "intro": "A pharmacist will need to assess the ear. Please answer on behalf of the child or young person if appropriate.",
        "icon": "👂",
        "groups": [
            ("Your symptoms", [
                ("ear", "Which ear is affected?", "single", ["Right", "Left", "Both", "Not sure"]),
                ("onset", "When did the ear pain start?", "single", ["Today", "1–2 days ago", "3–5 days ago", "More than 5 days ago", "Not sure"]),
                ("pain", "How would you describe the ear pain?", "single", ["Mild", "Moderate", "Severe", "Unable to tell"]),
                ("fever", "Has the child had a fever or felt feverish?", "yesno", []),
                ("discharge", "Is there fluid or discharge coming from the ear?", "yesno", []),
                ("hearing", "Has there been a change in hearing?", "yesno", []),
                ("behind_ear", "Is there redness, swelling or tenderness behind the ear, or does the ear appear to stick out?", "yesno", []),
                ("very_unwell", "Does the child seem very unwell, unusually sleepy, confused or difficult to wake?", "yesno", []),
                ("vomiting", "Has the child been vomiting, dizzy or had a severe headache?", "yesno", []),
            ]),
            ("Relevant health information", [
                ("age_context", "Is the child aged between 1 and 17 years?", "single", ["Yes", "No", "Not sure"]),
                ("grommets", "Does the child have grommets, a known perforated eardrum or previous ear surgery?", "yesno", []),
                ("recurrent", "Does the child have repeated ear infections?", "yesno", []),
                ("conditions", "Does the child have any significant long-term health conditions or immune problems?", "textarea", []),
                ("medicines", "Please list medicines given for this episode and regular medicines.", "textarea", []),
                ("allergies", "Does the child have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
    "impetigo": {
        "name": "Impetigo",
        "short": "Impetigo",
        "age": "NHS Pharmacy First clinical pathway: age 1 year and over",
        "intro": "Describe the skin changes and where they are. The pharmacist will need to visually assess the affected area.",
        "icon": "🩹",
        "groups": [
            ("Skin symptoms", [
                ("onset", "When did the skin changes first appear?", "single", ["Today", "1–2 days ago", "3–5 days ago", "6–7 days ago", "More than 7 days ago", "Not sure"]),
                ("appearance", "What do the affected areas look like?", "multi", ["Small blisters", "Weeping or moist areas", "Golden or yellow-brown crusts", "Red patches", "Open sores", "Other", "Not sure"]),
                ("location", "Where are the affected areas?", "multi", ["Face or around the nose/mouth", "Arms or hands", "Legs or feet", "Body or trunk", "Skin folds", "Multiple areas", "Other"]),
                ("spread", "Are the affected areas spreading or increasing in number?", "yesno", []),
                ("number", "Approximately how many separate areas or clusters are affected?", "single", ["1–3", "4 or more", "Widespread / difficult to count", "Not sure"]),
                ("pain", "Are the areas painful, very swollen or rapidly worsening?", "yesno", []),
                ("systemic", "Do you have a fever or feel generally unwell?", "yesno", []),
            ]),
            ("Relevant health information", [
                ("age_context", "Is the patient aged 1 year or over?", "single", ["Yes", "No", "Not sure"]),
                ("bullous", "Have you been told this may be bullous impetigo, or are there large fluid-filled blisters?", "yesno", []),
                ("recurrent", "Have you had two or more episodes of impetigo in the last year?", "yesno", []),
                ("pregnancy", "Are you pregnant or breastfeeding?", "yesno", []),
                ("immunosuppressed", "Are you immunosuppressed or receiving immune-suppressing treatment?", "yesno", []),
                ("contacts", "Has anyone close to you had similar skin symptoms?", "yesno", []),
                ("medicines", "Please list treatments already used and regular medicines.", "textarea", []),
                ("allergies", "Do you have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
    "shingles": {
        "name": "Shingles",
        "short": "Shingles",
        "age": "NHS Pharmacy First clinical pathway: age 18 years and over",
        "intro": "Tell us about the rash, pain and when symptoms began. The pharmacist will need to inspect the rash and review your health history.",
        "icon": "🔴",
        "groups": [
            ("Rash and symptoms", [
                ("onset", "When did the rash first appear?", "single", ["Today", "1–2 days ago", "3–5 days ago", "6–7 days ago", "More than 7 days ago", "Not sure"]),
                ("pain", "Do you have pain, tingling, burning or unusual sensitivity in the affected area?", "yesno", []),
                ("location", "Where is the rash?", "multi", ["Chest or abdomen", "Back", "Arm or hand", "Leg or foot", "Face or forehead", "Around an eye", "Ear or around the ear", "Multiple areas", "Other"]),
                ("one_side", "Is the rash mainly on one side of the body?", "single", ["Yes", "No", "Not sure"]),
                ("blisters", "Are there fluid-filled blisters?", "yesno", []),
                ("eye", "Do you have a rash near the eye, eye pain, a red eye or changes to your vision?", "yesno", []),
                ("ear_neuro", "Do you have facial weakness, hearing changes, severe dizziness or new neurological symptoms?", "yesno", []),
                ("widespread", "Is the rash widespread or affecting several separate areas of the body?", "yesno", []),
                ("systemic", "Do you have a fever or feel very unwell?", "yesno", []),
            ]),
            ("Relevant health information", [
                ("age_context", "Is the patient aged 18 years or over?", "single", ["Yes", "No", "Not sure"]),
                ("immunosuppressed", "Are you immunosuppressed or receiving immune-suppressing treatment?", "yesno", []),
                ("pregnancy", "Are you pregnant or breastfeeding?", "yesno", []),
                ("previous", "Have you had shingles before?", "yesno", []),
                ("medicines", "Please list regular medicines and any treatments already used.", "textarea", []),
                ("allergies", "Do you have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
    "insect-bites": {
        "name": "Infected insect bites and stings",
        "short": "Insect bites",
        "age": "NHS Pharmacy First clinical pathway: age 1 year and over",
        "intro": "Tell us what happened and how the affected area has changed. A pharmacist may need to inspect the skin.",
        "icon": "🦟",
        "groups": [
            ("Bite or sting symptoms", [
                ("cause", "What do you think caused the bite or sting?", "single", ["Insect bite", "Insect sting", "Tick bite", "Spider bite", "Not sure", "Other"]),
                ("onset", "When did it happen?", "single", ["Today", "1–2 days ago", "3–5 days ago", "More than 5 days ago", "Not sure"]),
                ("location", "Where is the affected area?", "text", []),
                ("appearance", "What changes have you noticed?", "multi", ["Redness", "Swelling", "Warmth", "Pain or tenderness", "Itching", "Pus or discharge", "Red line spreading from the area", "Other"]),
                ("spread", "Is the redness or swelling getting bigger?", "yesno", []),
                ("fever", "Do you have a fever, chills or feel generally unwell?", "yesno", []),
                ("allergy", "Do you have swelling of the lips, tongue, mouth or throat, or difficulty breathing?", "yesno", []),
                ("multiple", "Are there multiple bites or stings, or is the affected area close to an eye or mouth?", "yesno", []),
            ]),
            ("Relevant health information", [
                ("age_context", "Is the patient aged 1 year or over?", "single", ["Yes", "No", "Not sure"]),
                ("allergy_history", "Have you previously had a severe allergic reaction to a bite or sting?", "yesno", []),
                ("immunosuppressed", "Are you immunosuppressed or receiving immune-suppressing treatment?", "yesno", []),
                ("conditions", "Do you have any significant long-term health conditions?", "textarea", []),
                ("medicines", "Please list medicines or treatments already used.", "textarea", []),
                ("allergies", "Do you have any medicine allergies or previous reactions?", "textarea", []),
            ]),
        ],
    },
}

BASE_STYLE = r"""
:root{--ink:#14243a;--muted:#65758b;--line:#e4eaf1;--bg:#f4f7fb;--brand:#126b65;--brand2:#0d514d;--pale:#e8f5f2;--white:#fff;--amber:#fff5dc;--red:#fff0ef;--shadow:0 14px 38px rgba(21,43,69,.08)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:var(--brand);text-decoration:none}a:hover{text-decoration:underline}.topbar{height:68px;background:#fff;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 max(22px,calc((100vw - 1180px)/2));position:sticky;top:0;z-index:5}
.brand{display:flex;align-items:center;gap:11px;font-weight:800;letter-spacing:-.4px}.logo{width:36px;height:36px;border-radius:12px;background:var(--brand);color:white;display:grid;place-items:center;font-size:19px}.brand small{display:block;color:var(--muted);font-weight:500;font-size:11px;letter-spacing:.2px}
.nav{display:flex;gap:20px;align-items:center;font-size:13px;font-weight:650}.nav a{color:#40536a}.wrap{max-width:1120px;margin:0 auto;padding:34px 22px 70px}.narrow{max-width:760px;margin:0 auto}.hero{background:linear-gradient(120deg,#103d4a,#126b65);color:white;border-radius:25px;padding:42px;display:grid;grid-template-columns:1.4fr .8fr;gap:20px;align-items:center;box-shadow:var(--shadow)}
.hero h1{font-size:clamp(32px,5vw,48px);line-height:1.05;letter-spacing:-1.8px;margin:12px 0}.hero p{color:#d5e9e6;max-width:590px}.hero-art{font-size:104px;text-align:center;filter:drop-shadow(0 12px 12px #072f2d66)}.eyebrow{text-transform:uppercase;letter-spacing:1.5px;font-size:11px;font-weight:800;color:#8ed5c9}.muted{color:var(--muted)}.small{font-size:12px}.section-head{display:flex;justify-content:space-between;align-items:end;margin:32px 0 15px}.section-head h2{margin:0;font-size:22px;letter-spacing:-.6px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:15px}.condition{background:#fff;border:1px solid var(--line);border-radius:17px;padding:20px;transition:.18s;display:flex;flex-direction:column;min-height:178px;box-shadow:0 3px 12px #152b4508}.condition:hover{transform:translateY(-3px);border-color:#9acbc3;box-shadow:var(--shadow);text-decoration:none}.condition .icon{font-size:28px}.condition h3{margin:10px 0 4px;font-size:17px;color:var(--ink)}.condition p{margin:0;color:var(--muted);font-size:12px}.condition .arrow{margin-top:auto;padding-top:14px;font-weight:750;color:var(--brand);font-size:13px}
.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:25px;box-shadow:0 4px 18px #152b4506}.card + .card{margin-top:16px}.card h2,.card h3{margin-top:0;letter-spacing:-.5px}.progress{height:7px;background:#e8eef3;border-radius:20px;overflow:hidden}.progress span{height:100%;display:block;background:#1c8b7e}.pill{display:inline-flex;border-radius:30px;padding:5px 10px;background:var(--pale);color:var(--brand2);font-size:11px;font-weight:800}.notice{padding:14px 16px;border-radius:12px;background:#edf5fb;border:1px solid #d8e7f2;color:#38536b;font-size:13px}.notice.warn{background:var(--amber);border-color:#f2dfad;color:#735719}.notice.danger{background:var(--red);border-color:#f3d0cc;color:#8b342d}
label{display:block;font-weight:700;font-size:13px;margin-bottom:8px}.field{margin:18px 0}.field small{display:block;color:var(--muted);margin-top:5px;font-size:12px}input,select,textarea{width:100%;padding:12px 13px;border:1px solid #d8e1e9;border-radius:10px;background:white;font:inherit;color:var(--ink);outline:none}input:focus,select:focus,textarea:focus{border-color:#31988d;box-shadow:0 0 0 3px #31988d1c}textarea{min-height:86px;resize:vertical}.options{display:grid;grid-template-columns:repeat(2,1fr);gap:9px}.option{border:1px solid var(--line);border-radius:11px;padding:11px 12px;display:flex;gap:9px;align-items:flex-start;font-size:13px;font-weight:550;cursor:pointer;background:white}.option:has(input:checked){border-color:#56a79e;background:#f0f9f7}.option input{width:auto;margin-top:3px;accent-color:var(--brand)}
.btn{border:0;border-radius:11px;padding:12px 18px;background:var(--brand);color:#fff;font-weight:750;font-size:13px;cursor:pointer;display:inline-flex;justify-content:center;align-items:center;gap:8px}.btn:hover{background:var(--brand2);text-decoration:none}.btn.secondary{background:#edf2f6;color:#34475c}.btn.ghost{background:transparent;border:1px solid var(--line);color:#41536a}.btn.danger{background:#a43e37}.actions{display:flex;justify-content:space-between;gap:12px;margin-top:24px;flex-wrap:wrap}.full{width:100%}.formrow{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.tablewrap{overflow:auto;background:#fff;border:1px solid var(--line);border-radius:16px}.table{width:100%;border-collapse:collapse;min-width:680px}.table th{text-align:left;background:#f8fafc;color:#65758b;font-size:11px;text-transform:uppercase;letter-spacing:.7px;padding:13px 16px}.table td{padding:15px 16px;border-top:1px solid var(--line);font-size:13px}.table tr:hover td{background:#fbfdfd}.status{display:inline-block;padding:5px 9px;border-radius:30px;background:#eef2f6;color:#46596e;font-size:11px;font-weight:800}.status.new{background:#e8f1ff;color:#2456a0}.status.review{background:#fff3d9;color:#8a6412}.status.booked{background:#e6f5ef;color:#1b7657}.status.completed{background:#edf0f4;color:#536477}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}.stat{background:#fff;border:1px solid var(--line);border-radius:14px;padding:17px}.stat b{font-size:27px;display:block;letter-spacing:-1px}.stat span{font-size:11px;color:var(--muted);font-weight:650}
.detailgrid{display:grid;grid-template-columns:1fr 320px;gap:18px}.answer{padding:12px 0;border-bottom:1px solid var(--line);display:grid;grid-template-columns:38% 1fr;gap:12px;font-size:13px}.answer:last-child{border:0}.answer b{font-weight:700}.flash{padding:12px 15px;border-radius:10px;background:#e8f5f0;color:#1d674e;margin-bottom:14px;font-size:13px}.footer{text-align:center;color:#8a98a9;font-size:11px;padding:30px 20px}
@media(max-width:760px){.hero{grid-template-columns:1fr;padding:29px}.hero-art{display:none}.grid{grid-template-columns:repeat(2,1fr)}.stats{grid-template-columns:repeat(2,1fr)}.detailgrid{grid-template-columns:1fr}.nav{gap:10px}.formrow{grid-template-columns:1fr}}
@media(max-width:480px){.grid{grid-template-columns:1fr}.wrap{padding:22px 14px 50px}.topbar{padding:0 14px}.brand{font-size:13px}.nav{font-size:11px}.options{grid-template-columns:1fr}.card{padding:19px}}
"""

BASE = r"""
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title or "Pharmacy First Connect" }}</title><style>""" + BASE_STYLE + r"""</style></head><body>
<header class="topbar"><a class="brand" href="{{ url_for('home') }}" style="text-decoration:none;color:inherit"><span class="logo">✚</span><span>Pharmacy First Connect<small>Connected community pharmacy care</small></span></a>
<nav class="nav"><a href="{{ url_for('patient_home') }}">Patient portal</a><a href="{{ url_for('pharmacy_login') }}">Pharmacy portal</a></nav></header>
<main class="wrap">{% with messages=get_flashed_messages() %}{% for m in messages %}<div class="flash">{{m}}</div>{% endfor %}{% endwith %}
{% if demo %}<div class="notice warn" style="margin-bottom:18px"><b>DEMONSTRATION BUILD:</b> Do not enter real patient information. Clinical questions and workflows require clinical validation before any live use.</div>{% endif %}
{{ body|safe }}</main><footer class="footer">Pharmacy First Connect · Demonstration software · Not an NHS website or NHS-endorsed service</footer></body></html>
"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS pharmacies(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, postcode TEXT,
        address TEXT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
        active INTEGER DEFAULT 1)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS referrals(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ref_code TEXT UNIQUE NOT NULL,
        pharmacy_id INTEGER NOT NULL, pathway TEXT NOT NULL, patient_name TEXT NOT NULL,
        dob TEXT NOT NULL, phone TEXT NOT NULL, email TEXT, postcode TEXT,
        preferred_date TEXT, preferred_time TEXT, answers TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'New', pharmacist_notes TEXT DEFAULT '',
        appointment_date TEXT DEFAULT '', appointment_time TEXT DEFAULT '',
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        FOREIGN KEY(pharmacy_id) REFERENCES pharmacies(id))""")
    row = conn.execute("SELECT id FROM pharmacies WHERE username='demo'").fetchone()
    if not row:
        conn.execute("""INSERT INTO pharmacies(name,postcode,address,username,password_hash)
            VALUES(?,?,?,?,?)""", ("Demo Community Pharmacy","SW19 1AA","1 High Street, London","demo",
            generate_password_hash(os.environ.get("DEMO_PHARMACY_PASSWORD","DemoPharmacy123!"))))
    conn.commit()
    conn.close()

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(24)
    return session["_csrf"]

@app.context_processor
def inject_globals():
    return {"csrf_token": csrf_token, "demo": DEMO_MODE, "pathways": PATHWAYS}

@app.before_request
def csrf_protect():
    if request.method == "POST":
        token = request.form.get("_csrf", "")
        if not token or not secrets.compare_digest(token, session.get("_csrf", "")):
            abort(400, "The form security token is missing or expired. Please go back and try again.")

def pharmacy_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("pharmacy_id"):
            return redirect(url_for("pharmacy_login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def render(body, title="Pharmacy First Connect", **kwargs):
    return render_template_string(BASE, body=render_template_string(body, **kwargs), title=title, demo=DEMO_MODE)

@app.route("/")
def home():
    return render("""
    <section class="hero"><div><div class="eyebrow">A simpler route into community pharmacy</div>
    <h1>Get the right pharmacy care, with less waiting around.</h1>
    <p>Choose a Pharmacy First condition, answer a few guided questions and send your information securely to a participating pharmacy for review.</p>
    <a class="btn" href="{{url_for('patient_home')}}">Start a patient referral →</a>
    <p class="small" style="margin-top:14px">For urgent or emergency symptoms, do not wait for an online response. Use NHS 111 or call 999 in an emergency.</p></div><div class="hero-art">✚</div></section>
    <div class="section-head"><div><span class="eyebrow" style="color:#27877d">Two connected portals</span><h2>One straightforward service</h2></div></div>
    <div class="grid"><a class="condition" href="{{url_for('patient_home')}}"><span class="icon">👤</span><h3>I'm a patient</h3><p>Find a condition, complete a screening form and request a pharmacy appointment.</p><span class="arrow">Go to patient portal →</span></a>
    <a class="condition" href="{{url_for('pharmacy_login')}}"><span class="icon">🏥</span><h3>I'm a pharmacy</h3><p>Sign in to review incoming referrals, manage appointments and record outcomes.</p><span class="arrow">Go to pharmacy portal →</span></a>
    <div class="condition"><span class="icon">🔒</span><h3>Privacy-conscious design</h3><p>Patient information is separated from public pages and pharmacy access is authenticated.</p><span class="arrow">Demo environment</span></div></div>
    """, "Home")

@app.route("/patient")
def patient_home():
    return render("""
    <div class="narrow"><div class="eyebrow" style="color:#27877d">Patient portal</div><h1 style="font-size:34px;letter-spacing:-1px;margin:7px 0">What can we help you with?</h1>
    <p class="muted">Select the condition that best matches the reason you are seeking help. The pharmacy will review the information you provide.</p>
    <div class="notice warn">This service is a demonstration. It is not an emergency service and completing a form does not confirm that you are eligible for Pharmacy First.</div>
    <div class="grid" style="margin-top:20px">{% for key,p in pathways.items() %}<a class="condition" href="{{url_for('screening', pathway=key)}}"><span class="icon">{{p.icon}}</span><h3>{{p.name}}</h3><p>{{p.age}}</p><span class="arrow">Start questions →</span></a>{% endfor %}</div>
    </div>
    """, "Patient portal")

@app.route("/patient/screen/<path:pathway>", methods=["GET","POST"])
def screening(pathway):
    if pathway not in PATHWAYS:
        abort(404)
    p = PATHWAYS[pathway]
    if request.method == "POST":
        required = ["patient_name","dob","phone","postcode","pharmacy_id"]
        missing = [x for x in required if not request.form.get(x,"").strip()]
        if missing or request.form.get("consent") != "yes":
            flash("Please complete the required contact and pharmacy fields and confirm the referral-sharing statement.")
            return redirect(url_for("screening", pathway=pathway))
        try:
            pharmacy_id = int(request.form["pharmacy_id"])
        except ValueError:
            abort(400)
        pharmacy = db().execute("SELECT id FROM pharmacies WHERE id=? AND active=1",(pharmacy_id,)).fetchone()
        if not pharmacy:
            abort(400, "Please choose a participating pharmacy.")
        answers = {}
        for group, fields in p["groups"]:
            for field in fields:
                key,label,kind,options = field
                val = request.form.getlist(key) if kind == "multi" else request.form.get(key,"").strip()
                answers[key] = val
        ref = "PFC-" + secrets.token_hex(3).upper()
        created = now_iso()
        db().execute("""INSERT INTO referrals(ref_code,pharmacy_id,pathway,patient_name,dob,phone,email,postcode,
            preferred_date,preferred_time,answers,status,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ref,pharmacy_id,pathway,request.form["patient_name"].strip(),request.form["dob"],
             request.form["phone"].strip(),request.form.get("email","").strip(),
             request.form["postcode"].strip(),request.form.get("preferred_date",""),
             request.form.get("preferred_time",""),json.dumps(answers), "New",created,created))
        db().commit()
        return redirect(url_for("confirmation", ref_code=ref))
    pharmacies = db().execute("SELECT id,name,postcode,address FROM pharmacies WHERE active=1 ORDER BY name").fetchall()
    return render("""
    <div class="narrow"><a href="{{url_for('patient_home')}}" class="small">← All conditions</a>
    <div style="margin:18px 0 10px"><span class="pill">{{p.age}}</span></div>
    <h1 style="font-size:32px;letter-spacing:-1px;margin:8px 0">{{p.icon}} {{p.name}}</h1><p class="muted">{{p.intro}}</p>
    <div class="notice warn">If you have symptoms that may be life-threatening, call 999. If you need urgent medical advice, contact NHS 111. Do not wait for this form or a pharmacy response.</div>
    <form method="post" class="card" style="margin-top:18px"><input type="hidden" name="_csrf" value="{{csrf_token()}}">
    <h2>About the patient</h2><p class="muted small">Please provide accurate information. If completing this for a child or another person, enter their details.</p>
    <div class="formrow"><div class="field"><label>Patient's full name *</label><input name="patient_name" required maxlength="120" autocomplete="name"></div>
    <div class="field"><label>Date of birth *</label><input type="date" name="dob" required></div></div>
    <div class="formrow"><div class="field"><label>Contact telephone *</label><input name="phone" required maxlength="30" autocomplete="tel"></div>
    <div class="field"><label>Email address</label><input type="email" name="email" maxlength="160" autocomplete="email"></div></div>
    <div class="field"><label>Postcode *</label><input name="postcode" required maxlength="12" autocomplete="postal-code"></div>
    {% for group, fields in p.groups %}<hr style="border:0;border-top:1px solid #e8edf2;margin:26px 0"><h2>{{group}}</h2>
      {% for key,label,kind,options in fields %}<div class="field"><label>{{label}}</label>
        {% if kind == "yesno" %}<div class="options">{% for opt in ["Yes","No","Not sure"] %}<label class="option"><input type="radio" name="{{key}}" value="{{opt}}" required> {{opt}}</label>{% endfor %}</div>
        {% elif kind == "single" %}<select name="{{key}}" required><option value="">Choose an answer</option>{% for opt in options %}<option>{{opt}}</option>{% endfor %}</select>
        {% elif kind == "multi" %}<div class="options">{% for opt in options %}<label class="option"><input type="checkbox" name="{{key}}" value="{{opt}}"> {{opt}}</label>{% endfor %}</div><small>Select all that apply.</small>
        {% elif kind == "textarea" %}<textarea name="{{key}}" placeholder="Enter details here (or write 'None')"></textarea>
        {% else %}<input name="{{key}}" required maxlength="200">{% endif %}
      </div>{% endfor %}
    {% endfor %}
    <hr style="border:0;border-top:1px solid #e8edf2;margin:26px 0"><h2>Choose a pharmacy</h2>
    <div class="field"><label>Participating pharmacy *</label><select name="pharmacy_id" required><option value="">Select a pharmacy</option>{% for ph in pharmacies %}<option value="{{ph.id}}">{{ph.name}} — {{ph.postcode}}</option>{% endfor %}</select><small>Only pharmacies registered on this demonstration system appear here.</small></div>
    <h3>Appointment preference</h3><div class="formrow"><div class="field"><label>Preferred date</label><input type="date" name="preferred_date" min="{{today}}"></div><div class="field"><label>Preferred time</label><select name="preferred_time"><option value="">No preference</option><option>Morning</option><option>Afternoon</option><option>Evening</option></select></div></div>
    <div class="notice">Submitting this form sends your answers and contact details to the pharmacy you select. The pharmacy must review the information and confirm whether it can offer an appointment.</div>
    <label class="option" style="margin-top:14px"><input type="checkbox" name="consent" value="yes" required> I confirm that I am authorised to provide these details and agree to send this referral to the selected pharmacy.</label>
    <div class="actions"><a class="btn ghost" href="{{url_for('patient_home')}}">Cancel</a><button class="btn" type="submit">Send referral to pharmacy →</button></div>
    </form></div>
    """, p["name"], p=p, pharmacies=pharmacies, today=datetime.now().date().isoformat())

@app.route("/patient/confirmation/<ref_code>")
def confirmation(ref_code):
    row = db().execute("SELECT ref_code,pathway,status FROM referrals WHERE ref_code=?",(ref_code,)).fetchone()
    if not row:
        abort(404)
    return render("""
    <div class="narrow card" style="text-align:center;padding:38px"><div style="font-size:48px">✓</div><span class="pill">Referral submitted</span>
    <h1 style="font-size:30px">Your information has been sent</h1>
    <p class="muted">Your selected pharmacy can now review your referral. This is a request, not a confirmed appointment or a clinical eligibility decision.</p>
    <div class="notice" style="text-align:left"><b>Reference:</b> {{row.ref_code}}<br><b>Condition:</b> {{pathways[row.pathway].name}}<br><b>Status:</b> {{row.status}}</div>
    <p class="small muted">If your symptoms worsen or you need urgent advice, do not wait for the pharmacy to respond. Contact NHS 111 or call 999 in an emergency.</p>
    <a class="btn" href="{{url_for('patient_home')}}">Return to home</a></div>
    """, "Referral submitted", row=row)

@app.route("/pharmacy/login", methods=["GET","POST"])
def pharmacy_login():
    if request.method == "POST":
        user = db().execute("SELECT * FROM pharmacies WHERE username=? AND active=1",(request.form.get("username","").strip(),)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password","")):
            session.clear()
            session["pharmacy_id"] = user["id"]
            session["pharmacy_name"] = user["name"]
            flash("You are signed in.")
            return redirect(url_for("dashboard"))
        flash("The username or password was not recognised.")
    return render("""
    <div class="narrow card" style="max-width:460px;margin:35px auto"><div class="eyebrow" style="color:#27877d">Pharmacy portal</div><h1 style="font-size:29px;margin:7px 0">Welcome back</h1><p class="muted">Sign in to manage your pharmacy referrals.</p>
    <form method="post"><input type="hidden" name="_csrf" value="{{csrf_token()}}"><div class="field"><label>Username</label><input name="username" required autocomplete="username"></div><div class="field"><label>Password</label><input type="password" name="password" required autocomplete="current-password"></div><button class="btn full">Sign in →</button></form>
    {% if demo %}<div class="notice warn" style="margin-top:18px"><b>Demo credentials</b><br>Username: <code>demo</code><br>Password: <code>DemoPharmacy123!</code><br>Change this before any deployment.</div>{% endif %}</div>
    """, "Pharmacy login")

@app.route("/pharmacy/logout", methods=["POST"])
@pharmacy_required
def pharmacy_logout():
    session.clear()
    flash("You have signed out.")
    return redirect(url_for("pharmacy_login"))

@app.route("/pharmacy")
@pharmacy_required
def dashboard():
    rows = db().execute("""SELECT * FROM referrals WHERE pharmacy_id=? ORDER BY
        CASE status WHEN 'New' THEN 0 WHEN 'Needs review' THEN 1 WHEN 'Booked' THEN 2 ELSE 3 END,
        created_at DESC""",(session["pharmacy_id"],)).fetchall()
    counts = {s: db().execute("SELECT COUNT(*) FROM referrals WHERE pharmacy_id=? AND status=?",
             (session["pharmacy_id"],s)).fetchone()[0] for s in ["New","Needs review","Booked","Completed"]}
    return render("""
    <div style="display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap"><div><div class="eyebrow" style="color:#27877d">Pharmacy workspace</div><h1 style="font-size:32px;margin:5px 0">{{session_name}}</h1><p class="muted" style="margin:0">Referral management and appointment workflow</p></div>
    <form method="post" action="{{url_for('pharmacy_logout')}}"><input type="hidden" name="_csrf" value="{{csrf_token()}}"><button class="btn ghost">Sign out</button></form></div>
    <div class="stats"><div class="stat"><b>{{counts["New"]}}</b><span>New referrals</span></div><div class="stat"><b>{{counts["Needs review"]}}</b><span>Needs review</span></div><div class="stat"><b>{{counts["Booked"]}}</b><span>Booked</span></div><div class="stat"><b>{{counts["Completed"]}}</b><span>Completed</span></div></div>
    <div class="section-head"><div><h2>Referral inbox</h2><p class="muted small">New patient submissions appear here automatically.</p></div></div>
    {% if rows %}<div class="tablewrap"><table class="table"><thead><tr><th>Reference / patient</th><th>Condition</th><th>Received</th><th>Status</th><th></th></tr></thead><tbody>
    {% for r in rows %}<tr><td><b>{{r.ref_code}}</b><br>{{r.patient_name}}</td><td>{{pathways[r.pathway].short}}</td><td>{{r.created_at[:16].replace("T"," ")}} UTC</td><td><span class="status {{r.status|lower|replace(' ','')}}">{{r.status}}</span></td><td><a href="{{url_for('referral_detail', referral_id=r.id)}}">Open referral →</a></td></tr>{% endfor %}
    </tbody></table></div>{% else %}<div class="card" style="text-align:center;padding:45px"><div style="font-size:40px">📥</div><h3>Your referral inbox is empty</h3><p class="muted">When a patient submits a referral to this pharmacy, it will appear here.</p><a class="btn" href="{{url_for('patient_home')}}">Open patient portal</a></div>{% endif %}
    """, "Pharmacy dashboard", rows=rows, counts=counts, session_name=session.get("pharmacy_name"))

@app.route("/pharmacy/referral/<int:referral_id>", methods=["GET","POST"])
@pharmacy_required
def referral_detail(referral_id):
    row = db().execute("SELECT * FROM referrals WHERE id=? AND pharmacy_id=?",
                       (referral_id,session["pharmacy_id"])).fetchone()
    if not row:
        abort(404)
    answers = json.loads(row["answers"])
    p = PATHWAYS[row["pathway"]]
    if request.method == "POST":
        status = request.form.get("status","Needs review")
        allowed = {"New","Needs review","Booked","Completed","Redirected","Unable to contact"}
        if status not in allowed:
            abort(400)
        db().execute("""UPDATE referrals SET status=?, pharmacist_notes=?, appointment_date=?,
            appointment_time=?, updated_at=? WHERE id=? AND pharmacy_id=?""",
            (status,request.form.get("pharmacist_notes","")[:4000],
             request.form.get("appointment_date",""),request.form.get("appointment_time",""),
             now_iso(),referral_id,session["pharmacy_id"]))
        db().commit()
        flash("Referral updated.")
        return redirect(url_for("referral_detail", referral_id=referral_id))
    labels = {}
    for group, fields in p["groups"]:
        for key,label,kind,opts in fields:
            labels[key] = label
    return render("""
    <a href="{{url_for('dashboard')}}" class="small">← Back to referral inbox</a>
    <div style="display:flex;justify-content:space-between;align-items:start;gap:14px;flex-wrap:wrap;margin:18px 0"><div><div class="eyebrow" style="color:#27877d">Patient referral · {{row.ref_code}}</div><h1 style="font-size:30px;margin:4px 0">{{row.patient_name}}</h1><p class="muted">{{p.name}} · Submitted {{row.created_at[:16].replace("T"," ")}} UTC</p></div><span class="status {{row.status|lower|replace(' ','')}}">{{row.status}}</span></div>
    <div class="detailgrid"><div><div class="card"><h2>Patient details</h2>
    <div class="answer"><b>Date of birth</b><span>{{row.dob}}</span></div><div class="answer"><b>Telephone</b><span>{{row.phone}}</span></div><div class="answer"><b>Email</b><span>{{row.email or "Not supplied"}}</span></div><div class="answer"><b>Postcode</b><span>{{row.postcode}}</span></div><div class="answer"><b>Preferred appointment</b><span>{{row.preferred_date or "No date specified"}} · {{row.preferred_time or "No time preference"}}</span></div></div>
    <div class="card"><h2>Screening responses</h2><div class="notice warn">These are patient-reported answers, not verified clinical findings. Review all responses and complete the consultation in line with the current pathway and PGD.</div>
    {% for group, fields in p.groups %}<h3 style="font-size:15px;margin:22px 0 4px">{{group}}</h3>{% for key,label,kind,opts in fields %}<div class="answer"><b>{{label}}</b><span>{% set val=answers.get(key) %}{% if val is sequence and val is not string %}{{val|join(", ") if val else "Not answered"}}{% else %}{{val or "Not answered"}}{% endif %}</span></div>{% endfor %}{% endfor %}</div></div>
    <aside><form method="post" class="card"><input type="hidden" name="_csrf" value="{{csrf_token()}}"><h2>Manage referral</h2><div class="field"><label>Referral status</label><select name="status">{% for s in ["New","Needs review","Booked","Completed","Redirected","Unable to contact"] %}<option {% if row.status==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div>
    <h3>Appointment details</h3><div class="field"><label>Confirmed date</label><input type="date" name="appointment_date" value="{{row.appointment_date}}"></div><div class="field"><label>Confirmed time</label><input type="time" name="appointment_time" value="{{row.appointment_time}}"></div>
    <div class="field"><label>Pharmacist notes</label><textarea name="pharmacist_notes" placeholder="Record review notes, missing information and consultation outcome.">{{row.pharmacist_notes}}</textarea></div>
    <button class="btn full">Save referral update</button></form>
    <div class="notice" style="margin-top:14px"><b>Clinical responsibility</b><br>This dashboard is an administrative handover tool. The pharmacist must independently assess the patient, confirm pathway suitability and document clinical decisions.</div></aside></div>
    """, "Referral " + row["ref_code"], row=row, p=p, answers=answers, labels=labels)

@app.errorhandler(400)
def bad_request(e):
    return render("<div class='narrow card'><h1>Unable to process that request</h1><p>{{message}}</p><a class='btn' href='javascript:history.back()'>Go back</a></div>", "Request error", message=getattr(e,"description","Please try again.")), 400

@app.errorhandler(404)
def not_found(e):
    return render("<div class='narrow card'><h1>Page not found</h1><p class='muted'>The page or referral may no longer be available.</p><a class='btn' href='/'>Return home</a></div>", "Not found"), 404

init_db()

if __name__ == "__main__":
    # Local Replit development only. Use a production WSGI server and hardened
    # deployment configuration before any real-world deployment.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 3000)), debug=False)
