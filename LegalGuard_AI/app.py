from pathlib import Path
import pandas as pd
import streamlit as st
from auditor import audit, extract_pages, PLAYBOOK

st.set_page_config(page_title='LegalGuard AI', page_icon='⚖️', layout='wide')
st.title('⚖️ LegalGuard AI')
st.subheader('Contract clause & risk auditor')
st.caption('Educational prototype | English-language commercial contracts')
st.info('Flags deviations from an illustrative playbook, not legal violations. Use fictional or public documents only; verify every result manually.')
with st.sidebar:
    st.header('Example review playbook')
    for label, rule in PLAYBOOK.items():
        st.markdown(f'**{label}**')
        st.write(rule)
    st.caption('Similarity is a text-matching score, not a calibrated confidence or risk probability.')
file = st.file_uploader('Upload a text-based PDF or UTF-8 text contract', type=['pdf', 'txt'])
use_demo = st.checkbox('Use the fictional sample contract', value=file is None)
if use_demo:
    path = Path(__file__).with_name('sample_contract.txt')
    data, name = path.read_bytes(), path.name
elif file is not None:
    data, name = file.getvalue(), file.name
else:
    st.stop()
if st.button('Analyze contract', type='primary'):
    try:
        pages = extract_pages(data, name)
        empty_pages = [str(n) for n, t in pages if not t.strip()]
        rows = audit(pages)
    except Exception as exc:
        st.error(f'Could not process the document: {exc}')
        st.stop()
    if empty_pages:
        st.warning('No extractable text on page(s): ' + ', '.join(empty_pages) + '. OCR is not implemented.')
    if not rows:
        st.warning('No usable text blocks found. No risk conclusion can be drawn.')
        st.stop()
    df = pd.DataFrame(rows)
    counts = df['Risk'].value_counts().reindex(['High', 'Review', 'Low'], fill_value=0)
    a, b, c, d = st.columns(4)
    a.metric('Text blocks', len(df)); b.metric('High risk', int(counts['High']))
    c.metric('Needs review', int(counts['Review'])); d.metric('Low risk flags', int(counts['Low']))
    st.bar_chart(counts.rename('Count'))
    missing = set(PLAYBOOK) - set(df['Clause type'])
    if missing:
        st.warning('Target clauses not detected: ' + ', '.join(sorted(missing)) + '. This does not prove they are absent.')
    st.subheader('Evidence and risk findings')
    st.dataframe(df, hide_index=True, use_container_width=True)
    for row in rows:
        with st.expander(f"{row['Risk']} | {row['Clause type']} | Page {row['Page']}"):
            st.write(row['Original text'])
            st.write('Finding: ' + row['Reason'])
            st.write('Playbook: ' + row['Playbook'])
    st.caption('Low flags do not establish that a contract is safe. The prototype may miss clauses or exceptions, especially across pages.')
