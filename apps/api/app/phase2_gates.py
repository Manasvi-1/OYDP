"""Phase 2 qualification decisions.

These predicates record whether evidence is synthetic, missing, or only
structurally complete. They do not enroll an identity provider, sign a legal
opinion, or authorize real property records.
"""
from __future__ import annotations

LIVE_IDP_OWNER = 'repository owner'
REVIEW_OWNER = 'independent security reviewer'
COUNSEL_OWNER = 'counsel'
PILOT_GEOGRAPHY = 'Bengaluru Urban'
SYNTHETIC_OIDC_KID = 'dev-1'
_SELF_REVIEW = frozenset({'', 'self', 'oydp', 'repository owner', 'ci', 'dev', 'author', 'agent'})


def assess_live_idp(
    *,
    issuer: str,
    kid: str | None,
    discovery_ok: bool,
    claims_ok: bool,
    revocation_observed: bool,
) -> dict:
    """Classify IdP evidence. DevOidc kid ``dev-1`` never counts as live.

    ``closes_sf_006`` stays false. Provider revocation and live enrollment are
    closed only when a human updates the security status after separate evidence.
    """
    decision = {
        'gate': 'P2-1',
        'owner': LIVE_IDP_OWNER,
        'live_idp': 'BLOCKED',
        'closes_sf_006': False,
        'evidence_class': 'unavailable',
        'reason': 'live IdP discovery or MFA claims are not verified',
    }
    if kid == SYNTHETIC_OIDC_KID:
        decision['evidence_class'] = 'synthetic_dev_oidc'
        decision['reason'] = 'DevOidc kid dev-1 is not live IdP evidence'
        return decision
    if not issuer or not kid or not discovery_ok or not claims_ok:
        return decision
    if not revocation_observed:
        decision['evidence_class'] = 'claims_only'
        decision['reason'] = 'provider revocation was not observed; owner is the repository owner'
        return decision
    decision['live_idp'] = 'OPERATOR_ATTESTED'
    decision['evidence_class'] = 'operator_attested'
    decision['reason'] = (
        'operator attested live claims and provider revocation; SF-006 stays open '
        'until a human updates the security status'
    )
    return decision


def deletion_implemented() -> bool:
    """No deletion, retention expiry, or legal-hold workflow is implemented."""
    return False


def deletion_allowed(*, legal_hold: bool, counsel_signed: bool) -> bool:
    """Deletion stays denied. A legal hold, missing counsel, or missing code all deny."""
    if legal_hold or not counsel_signed or not deletion_implemented():
        return False
    return True


def assess_pilot_review(record: dict | None) -> dict:
    """Check a Bengaluru Urban review record. Real records stay forbidden."""
    decision = {
        'gate': 'P2-6',
        'owner': REVIEW_OWNER,
        'status': 'BLOCKED',
        'geography_gate': PILOT_GEOGRAPHY,
        'real_records_authorized': False,
        'closes_g_review': False,
        'reason': 'no independent review record',
    }
    if not isinstance(record, dict):
        return decision
    name = str(record.get('reviewer_name') or '').strip().lower()
    affiliation = str(record.get('reviewer_affiliation') or '').strip().lower()
    if name in _SELF_REVIEW or affiliation in _SELF_REVIEW or 'oydp' in affiliation:
        decision['status'] = 'REJECTED'
        decision['reason'] = 'self-review is not an independent security review'
        return decision
    if record.get('geography') != PILOT_GEOGRAPHY:
        decision['status'] = 'REJECTED'
        decision['reason'] = 'pilot review geography must be Bengaluru Urban only'
        return decision
    required = ('reviewer_name', 'reviewer_affiliation', 'date', 'scope', 'findings_acknowledged')
    if any(not record.get(field) for field in required) or record.get('findings_acknowledged') is not True:
        decision['reason'] = 'review record is incomplete'
        return decision
    decision['status'] = 'STRUCTURALLY_COMPLETE'
    decision['reason'] = 'structure is complete; this revision does not authorize real records'
    return decision


def pilot_real_records_allowed() -> bool:
    """Hard stop. A later reviewed change is required before any real pilot record."""
    return False
