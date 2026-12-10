"""Rights-attributed comparable filtering and deterministic indicative ranges."""
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Region = Literal['bengaluru_urban', 'bengaluru_rural', 'other_karnataka', 'hyderabad']
PropertyType = Literal['apartment', 'house', 'plot', 'commercial']
AreaBasis = Literal['carpet', 'built_up', 'plot']
Area = Annotated[Decimal, Field(ge=1, le=10_000_000, max_digits=12, decimal_places=4, allow_inf_nan=False)]
Money = Annotated[int, Field(strict=True, gt=0, le=10**13)]
Label = Annotated[str, Field(min_length=1, max_length=100)]
SQM_PER_SQFT = Decimal('0.09290304')
MIN_COMPARABLES = 3


class MarketProperty(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    region: Region
    market_area: Label
    property_type: PropertyType
    area: Area
    area_unit: Literal['sqm', 'sqft']
    area_basis: AreaBasis

    @model_validator(mode='after')
    def consistent_area_basis(self):
        if (self.property_type == 'plot') != (self.area_basis == 'plot'):
            raise ValueError('Use plot area for plots and a building area basis for buildings')
        return self

    def square_metres(self) -> Decimal:
        return self.area if self.area_unit == 'sqm' else self.area * SQM_PER_SQFT


class MarketComparable(MarketProperty):
    observed_on: date
    consideration_paise: Money
    observation_type: Literal['closed_sale', 'asking_price']
    source_kind: Literal['manual_authorized', 'licensed']
    record_reference: Annotated[str, Field(min_length=1, max_length=160)]
    authorized_use: Literal[True]

    @field_validator('authorized_use', mode='before')
    @classmethod
    def require_explicit_authorization(cls, value):
        if value is not True:
            raise ValueError('Authorized use must be explicitly confirmed')
        return value


class MarketRangeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    subject: MarketProperty
    as_of: date
    lookback_days: Annotated[int, Field(strict=True, ge=1, le=1095)]
    observation_type: Literal['closed_sale', 'asking_price']
    comparables: list[MarketComparable] = Field(min_length=1, max_length=100)

    @model_validator(mode='after')
    def unique_source_records(self):
        references = [item.record_reference.casefold() for item in self.comparables]
        if len(set(references)) != len(references):
            raise ValueError('Each observation must have a distinct source record reference')
        return self


class ComparableMatch(BaseModel):
    record_reference: str
    source_kind: Literal['manual_authorized', 'licensed']
    observed_on: date
    area_sqm: Decimal
    consideration_paise: int
    price_per_sqm_paise: int


class IndicativeRange(BaseModel):
    low_paise: int
    median_paise: int
    high_paise: int


class MarketRangeReport(BaseModel):
    currency: Literal['INR'] = 'INR'
    observation_type: Literal['closed_sale', 'asking_price']
    matched: list[ComparableMatch]
    excluded_count: int
    sparse: bool
    range: IndicativeRange | None


def _quantile(values: list[Decimal], quartile: int) -> Decimal:
    index, fraction = divmod((len(values) - 1) * quartile, 4)
    lower = values[index]
    return lower if fraction == 0 else lower + (values[index + 1] - lower) * fraction / 4


def calculate_market_range(request: MarketRangeRequest) -> MarketRangeReport:
    subject = request.subject
    with localcontext(prec=48, rounding=ROUND_HALF_EVEN):
        subject_sqm = subject.square_metres()
        market_area = subject.market_area.casefold()
        prices: list[Decimal] = []
        matches: list[ComparableMatch] = []
        for record in request.comparables:
            if (
                record.region != subject.region
                or record.market_area.casefold() != market_area
                or record.property_type != subject.property_type
                or record.area_basis != subject.area_basis
                or record.observation_type != request.observation_type
                or not 0 <= (request.as_of - record.observed_on).days <= request.lookback_days
            ):
                continue
            comparable_sqm = record.square_metres()
            if not subject_sqm / 2 <= comparable_sqm <= subject_sqm * 2:
                continue
            rate = Decimal(record.consideration_paise) / comparable_sqm
            prices.append(rate)
            matches.append(ComparableMatch(
                record_reference=record.record_reference,
                source_kind=record.source_kind,
                observed_on=record.observed_on,
                area_sqm=round(comparable_sqm, 8),
                consideration_paise=record.consideration_paise,
                price_per_sqm_paise=round(rate),
            ))
        prices.sort()
        value_range = None
        if len(prices) >= MIN_COMPARABLES:
            value_range = IndicativeRange(
                low_paise=round(_quantile(prices, 1) * subject_sqm),
                median_paise=round(_quantile(prices, 2) * subject_sqm),
                high_paise=round(_quantile(prices, 3) * subject_sqm),
            )
        return MarketRangeReport(
            observation_type=request.observation_type,
            matched=matches,
            excluded_count=len(request.comparables) - len(matches),
            sparse=len(matches) < 5,
            range=value_range,
        )
