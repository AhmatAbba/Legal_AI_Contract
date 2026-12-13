"""LegalGuard AI dashboard. Run: python -m streamlit run app.py."""
from __future__ import annotations

import hashlib
import json
import pandas as pd
import plotly.express as px
import streamlit as st

from legalguard import __version__
from legalguard.auditor import audit_document_trained
from legalguard.config import PLAYBOOK, SAMPLE_CONTRACT, SUPPORTED_FORMATS, PROJECT_ROOT
from legalguard.dashboard import RISKS, TARGETS, filter_findings, matching_types, safe_csv, target_counts
from legalguard.documents import DocumentExtractionError, DocumentValidationError, process_document
from legalguard.documents.validation import max_upload_bytes
from legalguard.playbook import VERSION
from legalguard.ui_style import BRAND, CSS, EMPTY, HERO, card, section

st.set_page_config(page_title="LegalGuard AI", page_icon="⚖️", layout="wide")
COLORS = {"High": "#B42335", "Review": "#B7791F", "Low": "#237B61", "Not assessed": "#8795A8"}

st.markdown(CSS, unsafe_allow_html=True)
st.markdown(HERO, unsafe_allow_html=True)
st.caption(f"Project 12 · NLP information extraction · Prototype v{__version__} · Playbook v{VERSION}")
st.info("Educational screening of English-language commercial contracts. Findings indicate possible deviations from an illustrative playbook, not legal violations or legal advice. Use fictional or public documents.")

with st.sidebar:
    st.markdown(BRAND, unsafe_allow_html=True)
    st.header("Review playbook")
    st.caption(f"Illustrative commercial policy · v{VERSION}")
    for category, rule in PLAYBOOK.items():
        st.markdown(f"**{category}**")
        st.write(rule)
    st.divider()
    st.caption("TF-IDF + Logistic Regression, with linguistic candidate rules. The model score is not a calibrated probability of correctness or risk. Below 60%, classification abstains (provisional threshold). Indemnification requires human verification.")
    st.caption(f"PDF, DOCX, TXT · Maximum {max_upload_bytes() // 1024**2} MB · Scanned PDFs are not supported.")
    st.caption("Documents are processed in the app's server memory, not sent to an external model. Results remain in this browser session until cleared or replaced.")
    clear = st.button("Clear analysis", use_container_width=True)

if clear:
    st.session_state.pop("audit_result", None)
    st.session_state["upload_generation"] = st.session_state.get("upload_generation", 0) + 1

st.markdown(section("01", "Select a contract"), unsafe_allow_html=True)
with st.container(border=True):
    upload_col, sample_col = st.columns([1.6, 1])
    with upload_col:
        uploaded = st.file_uploader(
            "Upload your own PDF, DOCX or TXT contract",
            type=list(SUPPORTED_FORMATS),
            key=f"contract_{st.session_state.get('upload_generation', 0)}",
            help=f"Text-based files only; application limit {max_upload_bytes() // 1024**2} MB. Scanned PDFs require OCR.",
        )
        st.caption("Uploaded files take priority. Remove the file to use a sample instead.")
    with sample_col:
        st.markdown("**Try a demonstration**")
        st.caption("Explore a fictional contract containing all three target clause categories.")
        source = st.selectbox("Or try a fictional sample", ["No sample", "High-risk demo (all three types)", "Original sample contract"], key=f"sample_{st.session_state.get('upload_generation', 0)}")
data = None
filename = ""
if uploaded is not None:
    filename = uploaded.name
    data = uploaded.getvalue()
    if len(data) > max_upload_bytes():
        st.session_state.pop("audit_result", None)
        st.error(f"File exceeds the {max_upload_bytes() // 1024**2} MB application limit.")
        st.stop()
elif source != "No sample":
    path = SAMPLE_CONTRACT if source == "Original sample contract" else SAMPLE_CONTRACT.parent / "three_clause_demo.txt"
    if path.exists():
        data, filename = path.read_bytes(), path.name
    else:
        st.error("The sample file is missing. Reapply the dashboard update.")

if data is None:
    st.session_state.pop("audit_result", None)
    st.markdown(EMPTY, unsafe_allow_html=True)
    st.stop()
key = hashlib.sha256(data).hexdigest() + ":" + filename
saved = st.session_state.get("audit_result")
if saved and saved["key"] != key:
    st.session_state.pop("audit_result", None)
    saved = None
st.caption(f"Selected: {filename} · {len(data)/1024:.1f} KB")
if st.button("Analyze contract", type="primary", use_container_width=True):
    st.session_state.pop("audit_result", None)
    try:
        with st.spinner("Extracting clauses and comparing with the playbook..."):
            document = process_document(data, filename)
            if not document.has_text_layer or not document.clauses:
                st.error("No usable text or clauses extracted. No risk conclusion can be drawn.")
                st.stop()
            findings = audit_document_trained(document)
            if not findings:
                st.warning("No findings available. This does not establish safety.")
                st.stop()
            saved = {"key": key, "document": document, "findings": findings}
            st.session_state["audit_result"] = saved
    except (DocumentValidationError, DocumentExtractionError) as error:
        st.error(f"Document processing failed: {error}")
        st.stop()
    except FileNotFoundError:
        st.error("Trained model missing. Run scripts/train_baseline.py first.")
        st.stop()
    except Exception:
        st.error("Analysis failed. Verify local dependencies and model artifact.")
        st.stop()
if not saved:
    st.caption("Choose the high-risk demo and click Analyze contract to test all three required clause categories.")
    st.stop()

document = saved["document"]
findings = saved["findings"]
df = pd.DataFrame(findings)
counts = df["Risk"].value_counts().reindex(RISKS, fill_value=0)

st.divider()
st.markdown(section("02", "Analysis overview"), unsafe_allow_html=True)
for warning in document.warnings:
    st.warning(warning)
summary = document.summary()
cols = st.columns(4)
for col, label, value in zip(cols, ["File format", "Pages", "Words", "Clauses extracted"], [summary["Format"], summary["Pages"], f"{summary['Words']:,}", len(df)]):
    col.markdown(card(label, value, accent="#245B85"), unsafe_allow_html=True)
cols = st.columns(4)
for col, risk in zip(cols, RISKS):
    notes = {"High": "Potential deviation", "Review": "Needs human review", "Low": "Matches example policy", "Not assessed": "Outside scope"}
    col.markdown(card(risk, int(counts[risk]), notes[risk], COLORS[risk]), unsafe_allow_html=True)
if counts["High"]:
    st.error(f"{counts['High']} clause(s) flagged as high deviation risk. Review the original wording and evidence.")
else:
    st.info("No high-risk flags were generated. This does not establish the contract is safe.")

chart_left, chart_right = st.columns([1, 1])
with chart_left, st.container(border=True):
    st.subheader("Risk distribution")
    chart_data = counts.rename_axis("Risk").reset_index(name="Clauses")
    fig = px.pie(chart_data, names="Risk", values="Clauses", color="Risk", color_discrete_map=COLORS, hole=.55)
    fig.update_traces(textposition="inside", textinfo="percent", sort=False, marker=dict(line=dict(color="#FFFFFF", width=2)))
    fig.update_layout(height=300, margin=dict(l=10,r=10,t=10,b=36), legend=dict(orientation="h", y=-.12), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#334D62"), annotations=[dict(text=f"<b>{len(df)}</b><br>clauses", x=.5, y=.5, showarrow=False, font=dict(size=18, color="#10273B"))])
    st.plotly_chart(fig, use_container_width=True)
with chart_right, st.container(border=True):
    st.subheader("Target clause coverage")
    coverage = target_counts(df)
    chart_data = pd.DataFrame({"Category": list(coverage), "Candidates": list(coverage.values())})
    fig = px.bar(chart_data, x="Candidates", y="Category", orientation="h", text="Candidates", color_discrete_sequence=["#245B85"])
    fig.update_traces(marker_color="#087D78", textposition="outside", cliponaxis=False)
    fig.update_layout(height=300, margin=dict(l=10,r=25,t=10,b=10), yaxis_title=None, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#334D62"), xaxis=dict(dtick=1 if max(coverage.values()) < 10 else None, gridcolor="#E3EAF0", range=[0, max(1, max(coverage.values()) * 1.22)]))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Counts include model predictions and linguistic candidates; one clause may match multiple categories.")
    missing = [kind for kind, n in coverage.items() if not n]
    if missing:
        st.warning("No candidates detected for: " + ", ".join(missing) + ". Absence is not established.")

st.divider()
st.markdown(section("03", "Findings and supporting evidence"), unsafe_allow_html=True)
options = sorted(set().union(*(matching_types(row) for row in findings)))
filter_key = key[:24] + str(st.session_state.get("upload_generation", 0))
left, right = st.columns(2)
with left:
    risks = st.multiselect("Risk levels", RISKS, default=list(RISKS), key="risks_" + filter_key)
with right:
    categories = st.multiselect("Predicted or candidate clause types", options, default=options, key="types_" + filter_key)
search = st.text_input("Search clause wording, evidence or rule ID", key="search_" + filter_key)
filtered = filter_findings(df, risks, categories, search)
st.caption(f"Showing {len(filtered)} of {len(df)} clauses")
columns = ["Clause ID", "Page", "Section", "Clause type", "Candidate types", "Risk", "Model score (%)", "Rule IDs", "Reason"]
st.dataframe(filtered[columns], hide_index=True, use_container_width=True, column_config={"Model score (%)": st.column_config.ProgressColumn("Model score (%)", min_value=0, max_value=100, format="%.1f%%"), "Reason": st.column_config.TextColumn("Reason", width="large"), "Rule IDs": st.column_config.TextColumn("Rule IDs", width="medium")})
left, right = st.columns(2)
left.download_button("Download full findings (CSV)", safe_csv(df), "legalguard_findings.csv", "text/csv", on_click="ignore")
right.download_button("Download filtered findings (CSV)", safe_csv(filtered), "legalguard_filtered.csv", "text/csv", on_click="ignore")
for row in filtered.to_dict("records"):
    with st.expander(f"{row['Risk']} · {row['Clause ID']} · {row['Clause type']} · Page {row['Page']}"):
        st.text(row["Original text"])
        st.write(f"Model prediction: {row['Model prediction']} | Score: {row['Model score (%)']}%")
        st.write(f"Candidate types: {row['Candidate types'] or 'None'}")
        if row["Indemnification candidate"]:
            st.warning("Potential indemnification wording: " + row["Evidence"])
        st.write("Finding: " + row["Reason"])
        st.write("Playbook: " + row["Playbook"])
        st.write("Rule IDs: " + (row["Rule IDs"] or "Not applicable"))
        st.text("Rule evidence: " + (row["Rule evidence"] or "No decisive wording detected"))
        st.write("Suggested review: " + row["Suggested review"])
        if row["Warnings"]:
            st.warning(row["Warnings"])

with st.expander("Document extraction and source preview"):
    st.caption("Page numbers are not invented for TXT or DOCX documents.")
    st.text(document.full_text[:3000])
    st.dataframe(pd.DataFrame([{"Clause ID": c.clause_id, "Page": c.page_label, "Section": c.heading, "Text": c.normalized_text} for c in document.clauses]), hide_index=True, use_container_width=True)

with st.expander("Model evaluation and limitations"):
    metrics_path = PROJECT_ROOT / "docs" / "final_evaluation_results.json"
    if metrics_path.exists():
        try:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8-sig"))
            a, b, c = st.columns(3)
            a.metric("Test accuracy", f"{metrics['accuracy']:.2%}")
            b.metric("Real-category macro F1", f"{metrics['macro_f1_real_categories']:.2%}")
            c.metric("Real test examples", metrics["real_test_examples"])
            st.write("Synthetic indemnification test:", metrics.get("synthetic_indemnification", {}))
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("Evaluation metrics could not be loaded.")
    else:
        st.caption("Run scripts/evaluate_final.py to generate measured classifier metrics.")
    st.caption("Metrics refer to the original trained classifier on held-out annotated spans, not the hybrid auditor or legal risk accuracy. The hybrid rules still require independent real-world evaluation.")

st.caption("LegalGuard AI · Educational prototype · Human review required for all legal decisions.")
