"""Phase 2 qualification decisions.

These predicates record whether a harness exists and whether external evidence
is missing. They do not enroll an identity provider, sign a legal opinion,
assign a named owner, or authorize real property records.
"""
from __future__ import annotations

from pathlib import Path

LIVE_IDP_OWNER = 'repository owner'
REVIEW_OWNER = 'independent security reviewer'
COUNSEL_OWNER = 'counsel'
PILOT_GEOGRAPHY = 'Bengaluru Urban'
SYNTHETIC_OIDC_KID = 'dev-1'
UNASSIGNED = 'UNASSIGNED'
_SELF_REVIEW = frozenset({'', 'self', 'oydp', 'repository owner', 'ci', 'dev', 'author', 'agent'})

EXIT_C_BLOCKERS = (
    'Live IdP enrollment, MFA claims, provider revocation, signing-key rotation, and stale-session rejection have no named evidence',
    'No malware product is configured; storage-key rotation has not been operated',
    'Counsel has not signed retention, consent, legal hold, deletion, export, or restore',
    'Rate limiting is process-local; monitoring and a named incident owner are absent',
    'Bengaluru Urban source rights, jurisdiction polygons, and an independent security review are absent',
    'pilot_real_records_allowed is false; no named reviewer has approved a scoped pilot',
)

_OWNER_ASSIGNMENTS = (
    {
        'id': 'idp-mfa',
        'grandchild': 'IdP/MFA',
        'gate': 'P2-1',
        'accountable_role': LIVE_IDP_OWNER,
        'named_person': UNASSIGNED,
        'harness': 'READY',
        'status': 'BLOCKED',
        'evidence_required': (
            'Live enrollment, MFA amr and auth_time from that provider, provider revocation, '
            'signing-key rotation, and stale-session rejection'
        ),
    },
    {
        'id': 'scanner',
        'grandchild': 'Scanner',
        'gate': 'P2-2',
        'accountable_role': 'repository owner',
        'named_person': UNASSIGNED,
        'harness': 'READY',
        'status': 'BLOCKED',
        'evidence_required': (
            'A named malware product on the quarantine path, and an operated storage-key rotation. '
            'FakeScanner is not that product'
        ),
    },
    {
        'id': 'retention-counsel',
        'grandchild': 'Retention/counsel',
        'gate': 'P2-5',
        'accountable_role': COUNSEL_OWNER,
        'named_person': UNASSIGNED,
        'harness': 'READY',
        'status': 'BLOCKED',
        'evidence_required': (
            'A signed counsel decision for retention, consent, legal hold, deletion, export, and restore, '
            'followed by tested workflows'
        ),
    },
    {
        'id': 'rate-limit-ops',
        'grandchild': 'Rate-limit/ops',
        'gate': 'P2-3',
        'accountable_role': 'repository owner',
        'named_person': UNASSIGNED,
        'harness': 'READY',
        'status': 'BLOCKED',
        'evidence_required': (
            'A shared multi-worker or edge limiter, monitoring, and a named incident owner for the pilot window'
        ),
    },
    {
        'id': 'bengaluru-urban-review',
        'grandchild': 'Bengaluru Urban + security review',
        'gate': 'P2-6',
        'accountable_role': REVIEW_OWNER,
        'named_person': UNASSIGNED,
        'harness': 'READY',
        'status': 'BLOCKED',
        'evidence_required': (
            'Source rights, an authoritative jurisdiction polygon, and a named independent review. '
            'Real records stay forbidden'
        ),
    },
)


def owner_assignments() -> tuple[dict, ...]:
    """Accountable roles for Track C. Named people are unassigned in this revision."""
    return tuple(dict(row) for row in _OWNER_ASSIGNMENTS)


def pilot_real_records_allowed() -> bool:
    """Hard stop. A later reviewed change is required before any real pilot record."""
    return False


def counsel_signed() -> bool:
    """No counsel decision is recorded in this revision."""
    return False


def _dim(flag: bool) -> str:
    return 'INPUT_ONLY' if flag else 'BLOCKED'


def assess_live_idp(
    *,
    issuer: str,
    kid: str | None,
    discovery_ok: bool,
    claims_ok: bool,
    revocation_observed: bool,
    enrollment_observed: bool = False,
    key_rotation_observed: bool = False,
    stale_session_rejected: bool = False,
) -> dict:
    """Classify IdP evidence. DevOidc kid ``dev-1`` never counts as live.

    ``closes_sf_006`` stays false. A full set of caller-supplied inputs is
    ``OPERATOR_ATTESTED`` only. It does not assign a named person and it does
    not make the gate READY.
    """
    decision = {
        'gate': 'P2-1',
        'owner': LIVE_IDP_OWNER,
        'named_person': UNASSIGNED,
        'live_idp': 'BLOCKED',
        'closes_sf_006': False,
        'evidence_class': 'unavailable',
        'dimensions': {
            'enrollment': _dim(enrollment_observed),
            'mfa_claims': _dim(claims_ok),
            'provider_revocation': _dim(revocation_observed),
            'signing_key_rotation': _dim(key_rotation_observed),
            'stale_session_rejection': _dim(stale_session_rejected),
        },
        'reason': 'live IdP discovery or MFA claims are not verified',
    }
    if kid == SYNTHETIC_OIDC_KID:
        decision['evidence_class'] = 'synthetic_dev_oidc'
        decision['dimensions'] = {name: 'BLOCKED' for name in decision['dimensions']}
        decision['reason'] = 'DevOidc kid dev-1 is not live IdP evidence'
        return decision
    if not issuer or not kid or not discovery_ok or not claims_ok:
        return decision
    supplied = (
        enrollment_observed, revocation_observed, key_rotation_observed, stale_session_rejected,
    )
    if not all(supplied):
        if any(supplied):
            decision['evidence_class'] = 'partial_live_evidence'
            decision['reason'] = (
                'live IdP evidence is incomplete; enrollment, revocation, signing-key rotation, '
                'and stale-session rejection are all required'
            )
        else:
            decision['evidence_class'] = 'claims_only'
            decision['reason'] = 'provider revocation was not observed; named IdP owner is UNASSIGNED'
        return decision
    decision['live_idp'] = 'OPERATOR_ATTESTED'
    decision['evidence_class'] = 'operator_attested'
    decision['reason'] = (
        'operator inputs cover enrollment, MFA claims, revocation, signing-key rotation, '
        'and stale-session rejection; SF-006 stays open and the named person stays UNASSIGNED'
    )
    return decision


def _rejected_name(value: str) -> bool:
    text = value.strip().lower()
    return text in _SELF_REVIEW or 'oydp' in text


def load_idp_evidence(manifest: dict | None) -> dict:
    """Read a caller-supplied manifest. A manifest is not an owner assignment.

    Flags count only when they are JSON true and the named owner is outside
    the implementing team. This function does not contact an identity provider.
    """
    blank = {
        'accepted': False,
        'named_owner': UNASSIGNED,
        'enrollment_observed': False,
        'revocation_observed': False,
        'key_rotation_observed': False,
        'stale_session_rejected': False,
        'reason': 'no IdP evidence manifest',
    }
    if not isinstance(manifest, dict):
        return blank
    name = str(manifest.get('named_owner') or '').strip()
    affiliation = str(manifest.get('owner_affiliation') or '').strip()
    if not name or _rejected_name(name) or _rejected_name(affiliation):
        blank['reason'] = 'IdP evidence needs a named owner outside the implementing team'
        return blank
    flags = {
        key: manifest.get(key) is True
        for key in (
            'enrollment_observed', 'revocation_observed',
            'key_rotation_observed', 'stale_session_rejected',
        )
    }
    blank.update(flags)
    blank['named_owner'] = name
    blank['accepted'] = all(flags.values())
    blank['reason'] = 'manifest inputs are not SF-006 closure and do not assign the gate owner'
    return blank


def manifest_path_allowed(path: Path, root: Path) -> bool:
    """Evidence files inside the repository are not live IdP proof."""
    try:
        resolved = path.resolve()
        root_resolved = root.resolve()
    except OSError:
        return False
    if not resolved.is_file():
        return False
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        return True
    return False


def deletion_implemented() -> bool:
    """No deletion, retention expiry, or legal-hold workflow is implemented."""
    return False


def deletion_allowed(*, legal_hold: bool, counsel_signed: bool) -> bool:
    """Deletion stays denied. A legal hold, missing counsel, or missing code all deny."""
    if legal_hold or not counsel_signed or not deletion_implemented():
        return False
    return True


def retention_counsel_status() -> dict:
    """Counsel checklist harness. Sign-off is absent."""
    return {
        'gate': 'P2-5',
        'owner': COUNSEL_OWNER,
        'named_person': UNASSIGNED,
        'harness': 'READY',
        'status': 'BLOCKED',
        'deletion_implemented': deletion_implemented(),
        'counsel_signed': counsel_signed(),
        'closes_g_privacy': False,
        'pilot_real_records_allowed': pilot_real_records_allowed(),
        'reason': 'Checklist and fail-closed deletion predicate only. Counsel has not signed',
    }


def rate_limit_ops_status() -> dict:
    """Process-local limiter harness. Shared enforcement and monitoring are absent."""
    return {
        'gate': 'P2-3',
        'owner': 'repository owner',
        'named_person': UNASSIGNED,
        'process_local_harness': 'READY',
        'shared_limiter': 'BLOCKED',
        'monitoring': 'BLOCKED',
        'incident_rota': 'BLOCKED',
        'status': 'BLOCKED',
        'pilot_real_records_allowed': pilot_real_records_allowed(),
        'reason': 'Process-local limiter tests exist. No shared counter, metrics pipeline, or named incident owner',
    }


def assess_bengaluru_sources() -> dict:
    """Source rights and jurisdiction polygons are not in this repository."""
    return {
        'gate': 'P2-6',
        'geography': PILOT_GEOGRAPHY,
        'source_rights': 'BLOCKED',
        'jurisdiction_polygons': 'BLOCKED',
        'independent_review': 'BLOCKED',
        'named_person': UNASSIGNED,
        'pilot_real_records_allowed': False,
        'status': 'BLOCKED',
        'reason': (
            'No source-rights grant, no authoritative Bengaluru Urban polygon, '
            'and no independent reviewer are in this revision'
        ),
    }


def assess_pilot_review(record: dict | None) -> dict:
    """Check a Bengaluru Urban review record. Real records stay forbidden."""
    decision = {
        'gate': 'P2-6',
        'owner': REVIEW_OWNER,
        'named_person': UNASSIGNED,
        'status': 'BLOCKED',
        'geography_gate': PILOT_GEOGRAPHY,
        'source_rights': 'BLOCKED',
        'jurisdiction_polygons': 'BLOCKED',
        'real_records_authorized': False,
        'pilot_real_records_allowed': False,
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
    decision['reason'] = 'structure is complete; this revision does not authorize real records or assign a reviewer'
    return decision


def assess_exit_c() -> dict:
    """Exit C requires named reviewers to approve a scoped pilot. They have not."""
    rows = owner_assignments()
    return {
        'exit': 'C',
        'status': 'BLOCKED',
        'pilot_real_records_allowed': pilot_real_records_allowed(),
        'named_reviewers': UNASSIGNED,
        'grandchildren': tuple(
            {
                'id': row['id'],
                'harness': row['harness'],
                'status': row['status'],
                'named_person': row['named_person'],
            }
            for row in rows
        ),
        'blockers': EXIT_C_BLOCKERS,
        'reason': 'Named reviewers have not approved a scoped Bengaluru Urban pilot',
    }
