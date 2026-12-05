#!/usr/bin/env python3
"""Phase 2 live identity gate.

DevOidc (kid ``dev-1``) and an unreachable provider are BLOCKED. The named
person is UNASSIGNED. ``OYDP_IDP_REVOCATION_OBSERVED`` is ignored so an
environment flag cannot stand in for provider revocation.

A manifest outside this repository can be classified, and a live token can
still be checked by ``scripts/verify_live_keycloak_mfa.py``. This revision
has no success exit. Exit 0 is not used. SF-006 stays open.
``pilot_real_records_allowed`` stays false.

Exit codes:
  2  BLOCKED. This is the only non-claim-failure exit in this revision.
  3  a token was present and failed the MFA claim contract
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import jwt

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
API = ROOT / 'apps' / 'api'
if str(API) not in sys.path:
    sys.path.insert(0, str(API))

from app.phase2_gates import assess_live_idp, load_idp_evidence, manifest_path_allowed, pilot_real_records_allowed
from scripts.verify_live_keycloak_mfa import main as live_claims_main


def _kid_from_token_file() -> str | None:
    token_path = os.getenv('OYDP_LIVE_ACCESS_TOKEN_PATH', '').strip()
    if not token_path:
        return None
    path = Path(token_path)
    if not manifest_path_allowed(path, ROOT):
        return None
    token = path.read_text(encoding='utf-8').strip()
    if not token or any(ch.isspace() for ch in token):
        return None
    try:
        return jwt.get_unverified_header(token).get('kid')
    except Exception:
        return None


def _manifest() -> tuple[dict | None, str]:
    raw = os.getenv('OYDP_PHASE2_IDP_EVIDENCE', '').strip()
    if not raw:
        return None, 'absent'
    path = Path(raw)
    if not manifest_path_allowed(path, ROOT):
        return None, 'rejected'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return None, 'rejected'
    if not isinstance(data, dict):
        return None, 'rejected'
    return data, 'loaded'


def main() -> int:
    issuer = os.getenv('OIDC_ISSUER', 'http://127.0.0.1:8080/realms/oydp').rstrip('/')
    claims_code = live_claims_main()
    kid = _kid_from_token_file() if claims_code == 0 else None
    if kid is None and claims_code == 0:
        kid = ''
    manifest, manifest_state = _manifest()
    evidence = load_idp_evidence(manifest)
    decision = assess_live_idp(
        issuer=issuer,
        kid=kid,
        discovery_ok=claims_code != 2,
        claims_ok=claims_code == 0,
        revocation_observed=evidence['revocation_observed'],
        enrollment_observed=evidence['enrollment_observed'],
        key_rotation_observed=evidence['key_rotation_observed'],
        stale_session_rejected=evidence['stale_session_rejected'],
    )
    env_ignored = bool(os.getenv('OYDP_IDP_REVOCATION_OBSERVED', '').strip())
    print(f"gate={decision['gate']}")
    print(f"live_idp={decision['live_idp']}")
    print(f"owner={decision['owner']}")
    print(f"named_person={decision['named_person']}")
    print(f"evidence_class={decision['evidence_class']}")
    print(f"idp_manifest={manifest_state}")
    print(f"revocation_env_ignored={'true' if env_ignored else 'false'}")
    print('closes_sf_006=false')
    print(f"pilot_real_records_allowed={str(pilot_real_records_allowed()).lower()}")
    print(decision['reason'])
    if claims_code == 3 and decision['evidence_class'] != 'synthetic_dev_oidc':
        return 3
    return 2


if __name__ == '__main__':
    sys.exit(main())
