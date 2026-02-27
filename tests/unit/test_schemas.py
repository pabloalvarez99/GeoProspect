"""Tests for JobCreate Pydantic validation (schemas.py)."""
from datetime import date, timedelta

import pytest

from geoprospect.api.schemas import JobCreate

VALID = dict(
    name="Test",
    tile="19JCH",
    date="2023-10-15",
    bbox=[-71.5, -31.5, -70.0, -29.5],
    weight_iron=0.40,
    weight_clay=0.35,
    weight_density=0.25,
)


def make(**overrides):
    return {**VALID, **overrides}


# --- tile ---

def test_tile_valid():
    assert JobCreate(**make()).tile == "19JCH"


def test_tile_lowercase_upcased():
    j = JobCreate(**make(tile="19jch"))
    assert j.tile == "19JCH"


@pytest.mark.parametrize("bad_tile", ["9JCH", "19JC", "19jch1", "ABJCH", "19JC1"])
def test_tile_invalid_format(bad_tile):
    with pytest.raises(Exception, match="tile"):
        JobCreate(**make(tile=bad_tile))


# --- date ---

def test_date_valid():
    assert JobCreate(**make()).date == "2023-10-15"


def test_date_before_sentinel_launch_rejected():
    with pytest.raises(Exception, match="2015"):
        JobCreate(**make(date="2010-01-01"))


def test_date_future_rejected():
    future = (date.today() + timedelta(days=1)).isoformat()
    with pytest.raises(Exception, match="future"):
        JobCreate(**make(date=future))


def test_date_sentinel_launch_day_accepted():
    j = JobCreate(**make(date="2015-06-23"))
    assert j.date == "2015-06-23"


def test_date_invalid_format_rejected():
    with pytest.raises(Exception, match="YYYY-MM-DD"):
        JobCreate(**make(date="15/10/2023"))


# --- bbox ---

def test_bbox_valid():
    assert JobCreate(**make()).bbox == [-71.5, -31.5, -70.0, -29.5]


def test_bbox_wrong_length():
    with pytest.raises(Exception, match="4 values"):
        JobCreate(**make(bbox=[-71.5, -31.5, -70.0]))


def test_bbox_inverted_lon():
    with pytest.raises(Exception, match="lon"):
        JobCreate(**make(bbox=[-70.0, -31.5, -71.5, -29.5]))


def test_bbox_inverted_lat():
    with pytest.raises(Exception, match="lat"):
        JobCreate(**make(bbox=[-71.5, -29.5, -70.0, -31.5]))


def test_bbox_too_large():
    with pytest.raises(Exception, match="5°"):
        JobCreate(**make(bbox=[-80.0, -40.0, -70.0, -30.0]))


# --- weights ---

def test_weights_sum_ok():
    j = JobCreate(**make(weight_iron=0.5, weight_clay=0.3, weight_density=0.2))
    assert j.weight_iron == 0.5


def test_weights_sum_off_rejected():
    with pytest.raises(Exception, match="[Ww]eight"):
        JobCreate(**make(weight_iron=0.5, weight_clay=0.5, weight_density=0.5))


# --- name ---

def test_name_empty_rejected():
    with pytest.raises(Exception, match="empty"):
        JobCreate(**make(name=""))


def test_name_whitespace_only_rejected():
    with pytest.raises(Exception, match="empty"):
        JobCreate(**make(name="   "))


# --- ndvi_threshold / score_threshold ---

def test_ndvi_threshold_above_one_rejected():
    with pytest.raises(Exception, match="0 and 1"):
        JobCreate(**make(ndvi_threshold=1.5))


def test_score_threshold_negative_rejected():
    with pytest.raises(Exception, match="0 and 1"):
        JobCreate(**make(score_threshold=-0.1))


# --- top_n ---

def test_top_n_too_large_rejected():
    with pytest.raises(Exception, match="top_n"):
        JobCreate(**make(top_n=101))


def test_top_n_zero_rejected():
    with pytest.raises(Exception, match="top_n"):
        JobCreate(**make(top_n=0))


# --- min_area_ha ---

def test_min_area_ha_zero_rejected():
    with pytest.raises(Exception, match="positive"):
        JobCreate(**make(min_area_ha=0.0))


def test_min_area_ha_negative_rejected():
    with pytest.raises(Exception, match="positive"):
        JobCreate(**make(min_area_ha=-1.0))
