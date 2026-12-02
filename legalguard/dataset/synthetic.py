"""Hand-written synthetic indemnification clauses.

Why this module exists
----------------------
CUAD annotates 41 categories, and **none of them is indemnification** (this is
verified by a test). Indemnification is nevertheless one of the three target
clause types for this assignment, so there is no real labelled data for it.

There are only two honest options:

1. Mislabel some other CUAD category as indemnification - which would corrupt
   the dataset and any result built on it. **Rejected.**
2. Write clearly-marked synthetic examples and keep them flagged and
   separable at every stage. **Chosen.**

Every record produced here has ``is_synthetic=True`` and
``source="synthetic_handwritten"``. They are written to their own CSV file and
are excluded from the real-world validation and test splits, so no reported
score on real contracts can be inflated by them.

Status
------
These clauses are **fictional, written for this assignment, and have not been
reviewed by a lawyer**. They imitate common commercial drafting patterns but
must be treated as illustrative training material requiring manual review -
never as authoritative legal precedent.

Coverage
--------
The set deliberately spans the drafting patterns the Phase 1 risk rules care
about: mutual versus one-way indemnities, broad "regardless of fault" wording,
third-party claim limits, IP infringement indemnities, defence obligations,
procedural requirements, carve-outs, caps and survival.
"""

from __future__ import annotations

from typing import List, Tuple

#: Value written to the ``source`` column for these records.
SYNTHETIC_SOURCE = "synthetic_handwritten"

#: Value written to the ``original_label`` column.
SYNTHETIC_LABEL = "Indemnification (synthetic)"

#: Number of clauses grouped into each pseudo-contract. Grouping lets the
#: synthetic data pass through the same contract-level splitting logic as the
#: real data, instead of needing a special case.
CLAUSES_PER_SYNTHETIC_CONTRACT = 5

# --------------------------------------------------------------------------
# The clauses. All parties and figures are invented.
# --------------------------------------------------------------------------
INDEMNIFICATION_CLAUSES: List[str] = [
    # --- Mutual, fault-based (typically playbook-compliant) ---
    "Each party shall indemnify and hold harmless the other party from and against any third-party claims arising out of its own negligence or wilful misconduct.",
    "Each party agrees to indemnify the other for third-party claims to the extent such claims result from that party's material breach of this Agreement.",
    "Both parties shall indemnify each other against third-party claims for bodily injury or property damage caused by their respective employees.",
    "Either party shall indemnify the other against third-party claims arising from its failure to comply with applicable data protection law.",
    "The parties shall mutually indemnify one another for third-party claims attributable to their own acts or omissions under this Agreement.",
    "Each party shall indemnify the other for losses from third-party claims caused by that party's violation of applicable export control regulations.",
    "Each party shall be responsible for and shall indemnify the other against third-party claims arising from its own fraudulent conduct.",
    "Each party shall indemnify the other against third-party claims resulting from that party's breach of its confidentiality obligations.",

    # --- One-way supplier indemnity ---
    "The Supplier shall indemnify the Customer against all third-party claims arising from defects in the Goods supplied under this Agreement.",
    "Nordvale Systems Limited shall indemnify and hold harmless the Client from third-party claims arising out of the Services performed by its personnel.",
    "The Contractor shall indemnify the Principal against third-party claims for unpaid wages or benefits owed to the Contractor's own staff.",
    "The Vendor shall indemnify the Purchaser against third-party claims arising from the Vendor's failure to obtain any required licence or permit.",
    "The Service Provider shall indemnify the Recipient for third-party claims caused by the Service Provider's gross negligence.",
    "The Licensor shall indemnify the Licensee against third-party claims that the Licensed Software infringes any patent or copyright.",
    "The Manufacturer shall indemnify the Distributor for product liability claims brought by end customers in respect of manufacturing defects.",
    "The Consultant shall indemnify the Company against third-party claims arising from the Consultant's misclassification of its own personnel.",

    # --- One-way customer indemnity ---
    "The Customer shall indemnify the Supplier against third-party claims arising from the Customer's misuse of the Products.",
    "The Client shall indemnify the Agency for third-party claims relating to content or materials supplied by the Client.",
    "The Licensee shall indemnify the Licensor for third-party claims arising from the Licensee's modification of the Software.",
    "The Purchaser shall indemnify the Seller against claims arising from the Purchaser's resale of the Goods outside the permitted territory.",

    # --- Broad / uncapped wording (expected to be flagged High) ---
    "The Contractor shall defend and indemnify the Client for any and all losses regardless of fault or negligence.",
    "The Supplier shall indemnify the Customer against all claims of any kind whatsoever arising in connection with this Agreement.",
    "The Vendor agrees to indemnify the Buyer from any and all losses, however caused, without limitation of any kind.",
    "The Subcontractor shall indemnify the Main Contractor against all claims regardless of fault, including claims caused by the Main Contractor's own negligence.",
    "The Supplier shall hold the Customer harmless from any and all losses arising at any time under or in connection with this Agreement.",
    "The Provider shall indemnify the Recipient for all claims of any kind, whether foreseeable or not, and without any monetary ceiling.",
    "Orwell Freight Services shall indemnify the Shipper against any and all losses regardless of the cause of such losses.",
    "The Operator shall indemnify the Owner against all claims of any kind arising from the operation of the Facility, irrespective of fault.",

    # --- Intellectual property indemnities ---
    "The Licensor shall defend, indemnify and hold harmless the Licensee against third-party claims alleging that the Licensed Technology infringes any intellectual property right.",
    "The Supplier shall indemnify the Customer for third-party claims that the Deliverables infringe a registered trade mark in the Territory.",
    "The Developer shall indemnify the Client against third-party claims that any open-source component incorporated into the Software was used in breach of its licence.",
    "The Licensor's indemnity for intellectual property infringement shall not apply where the claim arises from the Licensee's combination of the Software with third-party products.",
    "The Supplier shall indemnify the Customer for intellectual property claims, provided that the Customer has used the Products strictly in accordance with the documentation.",

    # --- Defence and procedure ---
    "The indemnifying party shall have the right to assume sole control of the defence and settlement of any indemnified claim.",
    "The indemnified party shall give the indemnifying party prompt written notice of any claim for which indemnification is sought.",
    "No settlement of an indemnified claim shall be entered into without the prior written consent of the indemnifying party, such consent not to be unreasonably withheld.",
    "The indemnified party shall provide reasonable cooperation and assistance, at the indemnifying party's expense, in the defence of any indemnified claim.",
    "Failure to provide prompt notice of a claim shall relieve the indemnifying party of its obligations only to the extent it is materially prejudiced by that failure.",
    "The indemnifying party shall defend at its own cost any suit brought against the indemnified party for which indemnification is available under this Article.",

    # --- Carve-outs and exceptions ---
    "The Supplier shall indemnify the Customer against third-party claims, except to the extent such claims arise from the Customer's own negligence.",
    "The indemnity set out in this Clause shall not apply unless the indemnified party has complied with its notification obligations.",
    "The Contractor's indemnity obligations shall not extend to claims arising from designs or specifications mandated by the Employer.",
    "Notwithstanding the foregoing, no indemnity shall be payable in respect of indirect or consequential losses.",
    "The Licensor shall have no indemnification obligation where the alleged infringement results from the Licensee's use of a superseded version of the Software.",
    "The Seller shall indemnify the Buyer for environmental claims, unless such claims arise from conditions created after the Completion Date.",

    # --- Capped indemnities ---
    "The Supplier's total indemnification obligation under this Agreement shall not exceed the fees paid in the twelve months preceding the claim.",
    "The aggregate liability of the Contractor under this indemnity shall be capped at 2,500,000 euro.",
    "Indemnification under this Clause shall be limited to direct damages and shall not exceed the Contract Price.",
    "The Vendor's indemnity obligations are subject to the limitations of liability set out in Clause 14 of this Agreement.",
    "The indemnity granted by the Service Provider shall in no event exceed 1,000,000 United States dollars in the aggregate.",

    # --- Survival, scope and insurance ---
    "The indemnification obligations set out in this Article shall survive the expiry or termination of this Agreement for a period of three years.",
    "The indemnities in this Agreement shall survive termination indefinitely in respect of claims relating to personal injury or death.",
    "The Contractor shall maintain public liability insurance adequate to meet its indemnification obligations under this Agreement.",
    "Each party's indemnification obligations are in addition to, and not in substitution for, any other remedy available at law.",
    "The indemnities granted under this Agreement extend to the officers, employees and agents of the indemnified party.",
    "The Supplier shall indemnify the Customer for fines or penalties imposed by a regulator as a direct result of the Supplier's non-compliance.",
    "This indemnity shall operate for the benefit of each member of the Customer's group of companies.",
    "The indemnifying party shall reimburse all reasonable legal fees and expenses incurred by the indemnified party in connection with an indemnified claim.",
    "Payment under an indemnity shall be made within thirty days of receipt of a valid written demand setting out the amount claimed.",
    "Nothing in this Agreement shall require a party to indemnify the other for losses to the extent caused by that other party's wilful misconduct.",
]


def build_synthetic_indemnification() -> List[Tuple[str, str, str]]:
    """Return the synthetic indemnification records.

    Clauses are grouped into fictional "contracts" so they can pass through the
    same contract-level splitting logic as the real CUAD data.

    Returns:
        A list of ``(contract_id, clause_text, original_label)`` tuples.

    Example:
        >>> records = build_synthetic_indemnification()
        >>> records[0][0]
        'SYNTHETIC_CONTRACT_01'
    """
    records: List[Tuple[str, str, str]] = []

    for index, clause in enumerate(INDEMNIFICATION_CLAUSES):
        contract_number = index // CLAUSES_PER_SYNTHETIC_CONTRACT + 1
        contract_id = f"SYNTHETIC_CONTRACT_{contract_number:02d}"
        records.append((contract_id, clause, SYNTHETIC_LABEL))

    return records
