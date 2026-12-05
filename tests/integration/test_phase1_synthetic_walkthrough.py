"""Phase-1 walkthrough refusal once migrations past 023 are on disk.

The 23-step journey remains the historical proof for a tree that ends at
023_property_dedup_candidates.sql. This branch also has later migrations, and
the script refuses those trees instead of counting them as phase-1 coverage.
"""
import os

import pytest

from scripts.phase1_synthetic_walkthrough import WalkthroughRefused, run_walkthrough

DSN = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not DSN, reason='TEST_DATABASE_URL is required for real PostgreSQL tests')
PASSWORD = 'synthetic-test-only-password-32-chars'


def test_bengaluru_urban_apartment_walkthrough_refuses_past_023():
    with pytest.raises(WalkthroughRefused, match='Migration past ceiling'):
        run_walkthrough(DSN, PASSWORD, allow=True)
