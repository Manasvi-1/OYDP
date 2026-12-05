"""Guards for the synthetic walkthrough. These do not open a database."""
import json
from urllib.parse import urlsplit

import jwt
import pytest

from app.auth import jwks_client, require_mfa, verified_subject
from scripts.phase1_synthetic_walkthrough import (
    CEILING_NAME,
    CEILING_VERSION,
    OWNER,
    WalkthroughRefused,
    assert_disposable,
    assert_migration_ceiling,
    migration_names,
    script_sha256,
    sign_in,
    start_issuer,
)


def test_walkthrough_refuses_migrations_past_023():
    """024 stays in infra/db. The phase-1 proof still stops at 023 and refuses to run."""
    names = migration_names()
    assert CEILING_NAME in names
    later = [
        name for name in names
        if name.split('_', 1)[0].isdigit() and int(name.split('_', 1)[0]) > CEILING_VERSION
    ]
    assert any(name.startswith('024_') for name in later)
    with pytest.raises(WalkthroughRefused, match='Migration past ceiling: 024_'):
        assert_migration_ceiling(names)


def test_ceiling_rejects_a_later_migration(tmp_path):
    (tmp_path / CEILING_NAME).write_text('-- synthetic ceiling\n', encoding='utf-8')
    (tmp_path / '024_not_in_this_walkthrough.sql').write_text('-- synthetic\n', encoding='utf-8')
    with pytest.raises(WalkthroughRefused, match='024_not_in_this_walkthrough'):
        assert_migration_ceiling(migration_names(tmp_path))


def test_refuses_an_unmarked_database_name():
    with pytest.raises(WalkthroughRefused):
        assert_disposable('postgresql://postgres@127.0.0.1:55432/oydp')


def test_database_name_drops_userinfo():
    assert assert_disposable('postgresql://postgres:not-a-secret@127.0.0.1:55432/oydp_walkthrough_test') == 'oydp_walkthrough_test'


def test_script_hash_is_stable_sha256():
    digest = script_sha256()
    assert len(digest) == 64
    int(digest, 16)


def test_sign_in_matches_api_access_token_profile(monkeypatch):
    server = start_issuer()
    try:
        token = sign_in(server, OWNER)
        monkeypatch.setenv('OYDP_OIDC_DEV_HTTP', '1')
        monkeypatch.setenv('OIDC_ISSUER', server.issuer)
        monkeypatch.setenv('OIDC_AUDIENCE', 'oydp-api')
        monkeypatch.setenv('OIDC_JWKS_URL', server.issuer + '/.well-known/jwks.json')
        jwks_client.cache_clear()
        header = jwt.get_unverified_header(token)
        assert header['typ'] == 'at+jwt' and header['alg'] == 'RS256'
        assert urlsplit(server.issuer).hostname == '127.0.0.1'
        assert verified_subject('Bearer ' + token) == OWNER
        assert require_mfa('Bearer ' + token) is True
        assert 'access_token' not in json.dumps({'subject': OWNER})
    finally:
        server.stop()
        jwks_client.cache_clear()
