"""Educational contract review baseline; not a legal opinion."""
import re
from pathlib import Path
import pymupdf
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Hand-written examples are reference phrases, not a benchmark dataset.
EXAMPLES = {
    'Termination': [
        'Either party may terminate this agreement with written notice.',
        'The customer may cancel the contract without prior notice.',
        'Termination for convenience requires a notice period.',
        'The supplier may end this agreement immediately without notice.'
    ],
    'Liability': [
        'The total aggregate liability for damages is limited to a fixed amount.',
        'The supplier shall have unlimited liability for all losses.',
        'Limitation of liability shall not exceed fees paid under this agreement.',
        'There is no cap on financial liability for damages.'
    ],
    'Indemnification': [
        'Each party shall indemnify the other for third-party claims caused by its negligence.',
        'The supplier shall indemnify and hold harmless the customer against all claims.',
        'The contractor shall defend and indemnify the client for losses regardless of fault.',
        'Indemnification obligations cover third-party claims arising from breach.'
    ],
}
LABELS = [label for label, examples in EXAMPLES.items() for _ in examples]
VECTORIZER = TfidfVectorizer(ngram_range=(1, 2), strip_accents='unicode')
REFERENCE = VECTORIZER.fit_transform([s for examples in EXAMPLES.values() for s in examples])
PLAYBOOK = {
    'Termination': 'At least 30 days of notice for ordinary termination; exceptions require review.',
    'Liability': 'An explicit financial cap for ordinary liability; exceptions require review.',
    'Indemnification': 'Mutual obligations limited to specified third-party claims and fault or breach.'
}


def classify(text):
    scores = cosine_similarity(VECTORIZER.transform([text]), REFERENCE)[0]
    best = int(scores.argmax())
    score = float(scores[best])
    if score < 0.38:
        return 'Unclassified', score
    return LABELS[best], score


def assess(kind, text):
    t = ' '.join(text.lower().split())
    if kind == 'Termination':
        if re.search(r'without (?:any |prior |written )*notice|no notice (?:is )?required|without (?:giving|providing) notice', t):
            return 'High', 'Termination without notice detected; check whether a valid exception applies.'
        days = re.search(r'\b(\d+)\s*[- ]?\s*days?\b', t)
        if days and 'notice' in t:
            if int(days.group(1)) < 30:
                return 'High', 'Notice period is below the illustrative 30-day threshold.'
            if re.search(r'either party|each party|both parties', t) and not re.search(r'except|unless|immediate|breach|subject to|notwithstanding', t):
                return 'Low', 'Mutual notice period appears to meet the example playbook.'
        return 'Review', 'Notice period, mutuality or exceptions need manual verification.'
    if kind == 'Liability':
        if re.search(r'(?<!not )\bunlimited liability\b|\bliability (?:is|shall be) unlimited\b|\bno (?:financial )?(?:cap|limit) on (?:financial )?liability\b|\bliability (?:is|shall) not be limited\b', t):
            return 'High', 'Possible uncapped liability; compare against the liability-cap rule.'
        if re.search(r'not exceed|limited to|capped at|maximum liability', t) and re.search(r'\d|fees paid|contract value', t) and not re.search(r'except|unless|notwithstanding|subject to', t):
            return 'Low', 'An explicit cap appears present; verify scope and exceptions.'
        return 'Review', 'A clear financial cap could not be confirmed by the baseline rules.'
    if kind == 'Indemnification':
        if re.search(r'regardless of fault|regardless of negligence|all claims of any kind|any and all losses', t):
            return 'High', 'Broad indemnity wording detected; review scope and allocation of responsibility.'
        if re.search(r'each party|either party|both parties', t) and re.search(r'third[- ]party claims', t) and re.search(r'negligence|breach|fault', t) and not re.search(r'except|unless|notwithstanding|subject to', t):
            return 'Low', 'Mutual, limited indemnity appears consistent with the example rule.'
        return 'Review', 'Scope, fault and mutuality require manual verification.'
    return 'Review', 'No reliable target-clause match; inspect this text manually.'


def extract_pages(data, filename):
    if Path(filename).suffix.lower() == '.txt':
        return [(1, data.decode('utf-8-sig'))]
    with pymupdf.open(stream=data, filetype='pdf') as doc:
        if doc.needs_pass:
            raise ValueError('Password-protected PDFs are not supported.')
        return [(i + 1, page.get_text(sort=True)) for i, page in enumerate(doc)]


def split_clauses(text):
    # Blank lines and numbered headings are simple boundaries; complex layouts need review.
    chunks = re.split(r'\n\s*\n|\n(?=\s*\d{1,3}[.)]\s+)', text)
    for chunk in chunks:
        chunk = ' '.join(chunk.split())
        if len(chunk.split()) >= 5:
            # Avoid treating an entire unstructured page as one clause.
            if len(chunk.split()) > 90:
                yield from (s for s in re.split(r'(?<=[.!?])\s+', chunk) if len(s.split()) >= 5)
            else:
                yield chunk


def audit(pages):
    rows = []
    for page, text in pages:
        for clause in split_clauses(text):
            kind, score = classify(clause)
            risk, reason = assess(kind, clause)
            rows.append({'Page': page, 'Clause type': kind, 'Risk': risk,
                         'Similarity': round(score, 3), 'Original text': clause,
                         'Reason': reason, 'Playbook': PLAYBOOK.get(kind, 'Manual review')})
    return rows
