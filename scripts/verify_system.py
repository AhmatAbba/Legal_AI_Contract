"""Reproducible fictional scenario checks of the complete trained audit pipeline.
Run from the project root: python -m scripts.verify_system
These are authored engineering scenarios, not a legal or real-world benchmark.
"""
from __future__ import annotations
import csv
import io
import json
from pathlib import Path
from collections import Counter
import fitz
from docx import Document
from legalguard.documents import process_document
from legalguard.auditor import audit_document_trained
from legalguard.dashboard import matching_types

ROOT = Path(__file__).resolve().parents[1]
# Expectations fixed before executing the evaluation. The policy is illustrative.
# For apparently compliant cases, conservative Review is acceptable; it is not
# counted as proof of compliance. Separate exact High detection is reported.
CASES = [
    ('T01','Termination','High','The distributor may cancel this agreement without giving notice to the manufacturer.'),
    ('T02','Termination','High','Either party may terminate this agreement on 14 days written notice.'),
    ('T03','Termination','High','The purchaser may end this agreement by termination upon notice of 7 days.'),
    ('T04','Termination','Review','The customer may terminate without notice if the supplier is in breach.'),
    ('T05','Termination','Review','Either party may terminate upon 30 days written notice unless otherwise specified in Schedule A.'),
    ('T06','Termination','Low or Review','Either party may terminate this commercial agreement upon 45 days written notice.'),
    ('L01','Liability','High','The service provider shall accept unlimited liability for losses arising from its services.'),
    ('L02','Liability','High','The aggregate liability shall be uncapped under this agreement.'),
    ('L03','Liability','High','There is no financial cap on liability arising from performance of the services.'),
    ('L04','Liability','Review','The supplier liability is limited to [*] for each claim.'),
    ('L05','Liability','Review','The aggregate liability is capped at USD 25000 except for fraud.'),
    ('L06','Liability','Low or Review','The total liability of each party shall not exceed USD 75000.'),
    ('I01','Indemnification','High','The contractor shall hold the purchaser harmless against any and all losses.'),
    ('I02','Indemnification','High','The vendor shall indemnify the buyer for damages regardless of negligence.'),
    ('I03','Indemnification','High','The consultant shall indemnify the client against all claims of any kind.'),
    ('I04','Indemnification','Review','The distributor shall indemnify the retailer pursuant to the indemnification obligations as defined in Section 12.'),
    ('I05','Indemnification','Review','The supplier shall not indemnify the buyer for any and all losses.'),
    ('I06','Indemnification','Low or Review','Both parties shall indemnify the other for third-party claims resulting from its own negligence.'),
    ('O01','Other','Not assessed or Review','The purchaser must pay invoices by bank transfer within twenty calendar days.'),
    ('O02','Other','Not assessed or Review','The goods shall be packed in recyclable cardboard and delivered to the designated warehouse.'),
    ('O03','Other','Not assessed or Review','The parties will meet quarterly to discuss service performance and operational matters.'),
]

def as_document(text, fmt):
    if fmt == 'txt':
        return text.encode('utf-8')
    if fmt == 'docx':
        doc = Document(); doc.add_paragraph(text)
        output = io.BytesIO(); doc.save(output)
        return output.getvalue()
    if fmt == 'pdf':
        with fitz.open() as doc:
            page = doc.new_page()
            remaining = page.insert_textbox(fitz.Rect(50,50,545,750), text, fontsize=12)
            if remaining < 0:
                raise ValueError('Test fixture does not fit on the page')
            return doc.tobytes()
    raise ValueError(fmt)


def verify():
    results = []
    for index,(case_id,category,expected,text) in enumerate(CASES):
        fmt = ['txt','pdf','docx'][index % 3]
        doc = process_document(as_document(text,fmt), f'{case_id}.{fmt}')
        findings = audit_document_trained(doc)
        matched = [r for r in findings if category in matching_types(r)] if category != 'Other' else findings
        # Count only the clause(s) with the desired category. Never treat a missing
        # category as an acceptable risk decision.
        rank = {'Not assessed':0,'Low':1,'Review':2,'High':3}
        row = max(matched,key=lambda r:rank[r['Risk']]) if matched else None
        actual = row['Risk'] if row else 'Missing candidate'
        allowed = expected.split(' or ')
        evidence_ok = bool(row and (actual != 'High' or row['Rule evidence']))
        location_ok = bool(row and (row['Page'] == '1' if fmt == 'pdf' else row['Page'] == 'n/a'))
        detected = bool(matched) if category != 'Other' else not any(matching_types(r).intersection({'Termination','Liability','Indemnification'}) for r in findings)
        passed = detected and actual in allowed and evidence_ok and location_ok
        results.append({'case_id':case_id,'format':fmt,'expected_category':category,'expected_risk':expected,'actual_risk':actual,'candidate_detected':detected,'evidence_ok':evidence_ok,'location_ok':location_ok,'passed':passed,'model_prediction':row['Model prediction'] if row else '', 'rule_ids':row['Rule IDs'] if row else '', 'text':text})
    return results


def main():
    rows = verify()
    out = ROOT / 'docs'; out.mkdir(exist_ok=True)
    with (out/'system_scenario_results.csv').open('w',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    high = [r for r in rows if r['expected_risk']=='High']
    summary = {'scope':'Authored fictional scenarios; not real-world legal accuracy', 'total':len(rows),'passed':sum(r['passed'] for r in rows),'high_cases':len(high),'high_passed':sum(r['passed'] for r in high),'formats':dict(Counter(r['format'] for r in rows)), 'by_category':{k:{'total':sum(r['expected_category']==k for r in rows),'passed':sum(r['passed'] and r['expected_category']==k for r in rows)} for k in ['Termination','Liability','Indemnification','Other']},'failed_cases':[r['case_id'] for r in rows if not r['passed']]}
    (out/'system_scenario_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    for r in rows:
        print(f"{r['case_id']} {r['format']:4} {r['expected_category']:15} expected={r['expected_risk']:23} actual={r['actual_risk']:18} {'PASS' if r['passed'] else 'CHECK'}")
    print(json.dumps(summary,indent=2))
    print('Saved docs/system_scenario_results.csv and docs/system_scenario_summary.json')

if __name__=='__main__':
    main()
