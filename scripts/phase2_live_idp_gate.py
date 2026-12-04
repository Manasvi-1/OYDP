#!/usr/bin/env python3
"""Phase 2 live identity gate.

DevOidc (kid ``dev-1``) and an unreachable provider are BLOCKED. The owner is
the repository owner. Exit 0 means an operator attested live MFA claims and
provider revocation. That attestation does not close SF-006 by itself.

Exit codes:
  0  operator attestation inputs are present; SF-006 still open in code
  2  BLOCKED (missing provider, synthetic DevOidc, or revocation not observed)
  3  a token was present and failed the MFA claim contract
"""
from __future__ import annotations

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

from app.phase2_gates import assess_live_idp
from scripts.verify_live_keycloak_mfa import main as live_claims_main


def _kid_from_token_file() -> str | None:
    token_path = os.getenv('OYDP_LIVE_ACCESS_TOKEN_PATH', '').strip()
    if not token_path:
        return None
    path = Path(token_path)
    if not path.is_file():
        return None
    token = path.read_text(encoding='utf-8').strip()
    if not token or any(ch.isspace() for ch in token):
        return None
    try:
        return jwt.get_unverified_header(token).get('kid')
    except Exception:
        return None


def main() -> int:
    issuer = os.getenv('OIDC_ISSUER', 'http://127.0.0.1:8080/realms/oydp').rstrip('/')
    claims_code = live_claims_main()
    kid = _kid_from_token_file() if claims_code == 0 else None
    if kid is None and claims_code == 0:
        kid = ''
    decision = assess_live_idp(
        issuer=issuer,
        kid=kid,
        discovery_ok=claims_code != 2,
        claims_ok=claims_code == 0,
        revocation_observed=os.getenv('OYDP_IDP_REVOCATION_OBSERVED', '') == '1',
    )
    print(f"gate={decision['gate']}")
    print(f"live_idp={decision['live_idp']}")
    print(f"owner={decision['owner']}")
    print(f"evidence_class={decision['evidence_class']}")
    print('closes_sf_006=false')
    print(decision['reason'])
    if decision['evidence_class'] == 'synthetic_dev_oidc' or decision['live_idp'] == 'BLOCKED':
        if claims_code == 3 and decision['evidence_class'] != 'synthetic_dev_oidc':
            return 3
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
