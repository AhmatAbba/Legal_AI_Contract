"""Presentation-only styling for LegalGuard AI. No external assets or scripts."""
from html import escape

CSS = """
<style>
:root { --lg-navy:#10273B; --lg-teal:#087D78; --lg-muted:#526579; --lg-border:#DCE5EC; }
.stApp { background:#F3F6FA; }
[data-testid="stHeader"] { background:rgba(243,246,250,.96); }
[data-testid="stMainBlockContainer"], .block-container { max-width:1320px; padding-top:2.5rem; padding-bottom:3rem; }
[data-testid="stSidebar"] { background:#E8EEF4; border-right:1px solid #DCE5EC; }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top:1rem; }
h1,h2,h3 { color:#10273B; letter-spacing:-.025em; }
.lg-brand { display:flex; align-items:center; gap:12px; margin:0 0 1.25rem; }
.lg-mark { width:42px; height:42px; border-radius:12px; display:grid; place-items:center; background:#12334B; color:#A9E6DA; font-size:21px; font-weight:700; }
.lg-brand strong { display:block; font-size:18px; color:#10273B; line-height:1.15; }
.lg-brand small { color:#526579; font-size:11px; letter-spacing:.09em; text-transform:uppercase; }
.lg-hero { position:relative; overflow:hidden; border-radius:22px; padding:clamp(1.4rem, 4vw, 3rem); background:linear-gradient(112deg,#10273B 0%,#17475A 62%,#087D78 100%); color:#fff; box-shadow:0 12px 28px rgba(16,39,59,.13); margin-bottom:.9rem; }
.lg-hero::after { content:''; position:absolute; width:340px; height:340px; border:1px solid rgba(188,241,231,.17); border-radius:50%; right:-95px; top:-140px; box-shadow:0 0 0 38px rgba(188,241,231,.055),0 0 0 78px rgba(188,241,231,.035); pointer-events:none; }
.lg-hero-inner { position:relative; z-index:1; max-width:760px; }
.lg-kicker { font-size:11px; text-transform:uppercase; letter-spacing:.14em; font-weight:700; color:#A9E6DA; }
.lg-hero h1 { font-size:clamp(1.85rem,4vw,3.1rem); line-height:1.08; color:#fff; font-weight:760; margin:.65rem 0 .7rem; padding:0; }
.lg-hero p { color:#E0EDF1; font-size:1rem; line-height:1.6; max-width:630px; margin:0; }
.lg-tags { display:flex; flex-wrap:wrap; gap:8px; margin-top:1.25rem; }
.lg-tags span { border:1px solid rgba(255,255,255,.26); background:rgba(255,255,255,.08); padding:5px 12px; border-radius:99px; color:#F3FBFB; font-size:12px; font-weight:600; }
.lg-section { display:flex; align-items:center; gap:12px; margin:1.05rem 0 .1rem; }
.lg-step { color:#087D78; font-size:12px; font-weight:800; letter-spacing:.09em; border:1px solid #AFD8D5; background:#E8F5F3; border-radius:9px; padding:7px 10px; }
.lg-section h2 { margin:0; padding:0; font-size:1.45rem; }
.lg-card { background:#fff; border:1px solid #DCE5EC; border-top:3px solid var(--accent,#087D78); border-radius:14px; padding:17px 18px; min-height:108px; box-shadow:0 3px 9px rgba(22,44,66,.035); }
.lg-card-label { color:#526579; font-size:12px; font-weight:700; letter-spacing:.035em; text-transform:uppercase; }
.lg-card-value { color:#10273B; font-size:2rem; font-weight:750; letter-spacing:-.045em; line-height:1.25; margin-top:.25rem; overflow-wrap:anywhere; }
.lg-card-note { font-size:12px; color:#526579; margin-top:.25rem; }
[data-testid="stFileUploaderDropzone"] { background:#F8FBFD; border:1px dashed #80A4AD; border-radius:12px; padding:1rem; }
[data-testid="stVerticalBlockBorderWrapper"] { background:#fff; border-color:#DCE5EC !important; border-radius:16px !important; }
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button { border-radius:10px; font-weight:650; min-height:42px; }
[data-testid="stDataFrame"] { border-radius:10px; overflow:hidden; }
[data-testid="stExpander"] { background:#fff; border-radius:12px; }
[data-testid="stAlert"] { border-radius:10px; }
.lg-empty { background:white; border:1px solid #DCE5EC; border-radius:16px; padding:1.3rem 1.5rem; margin-top:.5rem; }
.lg-empty strong { color:#10273B; font-size:1.05rem; }
.lg-empty p { color:#526579; margin:.35rem 0 .8rem; }
.lg-flow { display:flex; flex-wrap:wrap; gap:7px; color:#087D78; font-size:13px; font-weight:650; }
.lg-flow span { padding:6px 9px; border:1px solid #DCE5EC; border-radius:8px; background:#F6FAFC; }
@media(max-width:650px) { .lg-hero {border-radius:15px;} .lg-card {min-height:90px;padding:13px;} .lg-card-value {font-size:1.65rem;} }
</style>
"""

HERO = """
<div class="lg-hero"><div class="lg-hero-inner">
<div class="lg-kicker">LEGALGUARD AI &nbsp; / &nbsp; CONTRACT INTELLIGENCE</div>
<h1>Know what you sign.</h1>
<p>Review contractual clauses, uncover potential deviations and trace every finding back to the source.</p>
<div class="lg-tags"><span>Termination</span><span>Liability</span><span>Indemnification</span></div>
</div></div>
"""

BRAND = '<div class="lg-brand"><div class="lg-mark" aria-hidden="true">LG</div><div><strong>LegalGuard AI</strong><small>Contract review workspace</small></div></div>'
EMPTY = '<div class="lg-empty"><strong>Your analysis workspace is ready.</strong><p>Upload a text-based contract or explore the fictional high-risk demo to see the complete workflow.</p><div class="lg-flow"><span>01 Extract text</span><span>02 Identify clauses</span><span>03 Compare playbook</span><span>04 Review evidence</span></div></div>'


def section(number, title):
    return f'<div class="lg-section"><span class="lg-step">{escape(str(number))}</span><h2>{escape(str(title))}</h2></div>'


def card(label, value, note='', accent='#087D78'):
    # The only permitted accent values are fixed UI palette colors.
    palette = {'#087D78', '#B42335', '#B7791F', '#237B61', '#8795A8', '#245B85'}
    color = accent if accent in palette else '#087D78'
    return (f'<div class="lg-card" style="--accent:{color}"><div class="lg-card-label">{escape(str(label))}</div>'
            f'<div class="lg-card-value">{escape(str(value))}</div><div class="lg-card-note">{escape(str(note))}</div></div>')
