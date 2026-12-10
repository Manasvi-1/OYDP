from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.market_comparables import MarketRangeRequest, calculate_market_range


SUBJECT = {
    'region': 'bengaluru_urban', 'market_area': 'Bengaluru Urban / Indiranagar',
    'property_type': 'apartment', 'area': '100', 'area_unit': 'sqm', 'area_basis': 'carpet',
}


def observation(reference, **changes):
    return SUBJECT | {
        'record_reference': reference,
        'observed_on': '2026-01-01',
        'consideration_paise': 10_000_000,
        'observation_type': 'closed_sale',
        'source_kind': 'manual_authorized',
        'authorized_use': True,
    } | changes


def analyze(*records):
    return MarketRangeRequest(
        subject=SUBJECT, comparables=list(records), as_of='2026-03-01',
        observation_type='closed_sale', lookback_days=365,
    )


def test_filters_region_market_date_area_basis_and_observation_type():
    report = calculate_market_range(analyze(
        observation('a', area='1000', area_unit='sqft', consideration_paise=9_290_304),
        observation('b', consideration_paise=20_000_000, source_kind='licensed'),
        observation('c', consideration_paise=30_000_000, market_area=SUBJECT['market_area'].upper()),
        observation('outside-region', region='hyderabad'),
        observation('outside-area', market_area='Bengaluru Urban / Whitefield'),
        observation('outside-date', observed_on='2024-01-01'),
        observation('future', observed_on='2026-03-02'),
        observation('oversized', area='201'),
        observation('asking', observation_type='asking_price'),
        observation('different-basis', area_basis='built_up'),
        observation('different-type', property_type='house'),
    ))
    assert report.excluded_count == 8
    assert report.sparse is True
    assert [record.record_reference for record in report.matched] == ['a', 'b', 'c']
    assert report.matched[0].area_sqm == Decimal('92.90304')
    assert report.matched[0].price_per_sqm_paise == 100_000
    assert report.matched[1].source_kind == 'licensed'
    assert report.range.model_dump() == {
        'low_paise': 15_000_000, 'median_paise': 20_000_000, 'high_paise': 25_000_000,
    }


def test_sparse_sample_abstains_and_sufficient_sample_reports_no_sparse_flag():
    assert calculate_market_range(analyze(observation('one'), observation('two'))).range is None
    report = calculate_market_range(analyze(*(observation(str(index)) for index in range(5))))
    assert report.sparse is False
    assert report.range.low_paise == report.range.high_paise == 10_000_000


@pytest.mark.parametrize('changes', [
    {'authorized_use': False},
    {'authorized_use': 1},
    {'source_kind': 'unknown'},
    {'region': 'karnataka_all'},
    {'area': '0.0001'},
    {'area_basis': 'plot'},
    {'consideration_paise': '1000000'},
    {'consideration_paise': 10**13 + 1},
])
def test_rejects_missing_rights_and_ambiguous_or_unbounded_inputs(changes):
    with pytest.raises(ValidationError):
        analyze(observation('one', **changes))


def test_duplicate_references_cannot_inflate_the_sample():
    with pytest.raises(ValidationError, match='distinct source record reference'):
        analyze(observation('Feed:A'), observation('feed:a'))
