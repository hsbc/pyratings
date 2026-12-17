# Copyright 2026 HSBC Global Asset Management (Deutschland) GmbH
#
#    Licensed under the Apache License, Version 2.0 (the "License");
#    you may not use this file except in compliance with the License.
#    You may obtain a copy of the License at
#
#        https://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS,
#    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#    See the License for the specific language governing permissions and
#    limitations under the License.

"""Module contains unit tests for sorting ratings into rating buckets."""

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal, assert_series_equal

import pyratings as rtg
from pyratings.utils import _get_translation_dict

SP_CATEGORIES = (
    ["AAA"]
    + ["AA"] * 3
    + ["A"] * 3
    + ["BBB"] * 3
    + ["BB"] * 3
    + ["B"] * 3
    + ["CCC"] * 3
    + ["CC", "C", "D"]
)
MOODY_CATEGORIES = (
    ["Aaa"]
    + ["Aa"] * 3
    + ["A"] * 3
    + ["Baa"] * 3
    + ["Ba"] * 3
    + ["B"] * 3
    + ["Caa"] * 3
    + ["Ca", "C", "D"]
)
GRADES = ["investment grade"] * 10 + ["sub-investment grade"] * 12


def _all_ratings(provider: str) -> list[str]:
    """Return all long-term ratings of `provider`, ordered from best to worst."""
    scores_to_rtg = _get_translation_dict(
        "scores_to_rtg", rating_provider=provider, tenor="long-term"
    )
    return [scores_to_rtg[score] for score in range(1, 23)]


@pytest.mark.parametrize(
    ("provider", "exp"),
    [
        ("SP", SP_CATEGORIES),
        ("Fitch", SP_CATEGORIES),
        ("DBRS", SP_CATEGORIES),
        ("Bloomberg", [*SP_CATEGORIES[:-1], "DDD"]),
        ("Moody", MOODY_CATEGORIES),
    ],
)
def test_get_rating_buckets_category_all_ratings(provider: str, exp: list) -> None:
    """It sorts every notch of every rating provider into its rating category."""
    act = [
        rtg.get_rating_buckets(ratings=rating, rating_provider=provider)
        for rating in _all_ratings(provider)
    ]
    assert act == exp


@pytest.mark.parametrize("provider", ["SP", "Fitch", "DBRS", "Bloomberg", "Moody"])
def test_get_rating_buckets_grade_all_ratings(provider: str) -> None:
    """It splits ratings at BBB-/Baa3 into investment and sub-investment grade."""
    act = [
        rtg.get_rating_buckets(ratings=rating, rating_provider=provider, bucket="grade")
        for rating in _all_ratings(provider)
    ]
    assert act == GRADES


def test_get_rating_buckets_single_invalid_rating() -> None:
    """It returns NaN for an unknown rating."""
    assert np.isnan(rtg.get_rating_buckets(ratings="foo", rating_provider="Fitch"))


def test_get_rating_buckets_single_rating_without_provider() -> None:
    """It raises an error if the rating provider is missing for a single rating."""
    with pytest.raises(ValueError):
        rtg.get_rating_buckets(ratings="AA")


def test_get_rating_buckets_invalid_bucket() -> None:
    """It raises an error for an unknown bucket."""
    with pytest.raises(ValueError, match="Invalid bucket"):
        rtg.get_rating_buckets(ratings="AA", rating_provider="SP", bucket="foo")


def test_get_rating_buckets_series_infers_provider() -> None:
    """It infers the rating provider from the series name and keeps NaNs."""
    ratings = pd.Series(data=["Aa1", "Baa3", np.nan, "Ca", "foo"], name="Moody's")
    act = rtg.get_rating_buckets(ratings=ratings)
    exp = pd.Series(data=["Aa", "Baa", np.nan, "Ca", np.nan], name="rtg_bucket_Moody's")
    assert_series_equal(act, exp, check_dtype=False)


def test_get_rating_buckets_series_grade() -> None:
    """It returns investment grade / sub-investment grade for a series."""
    ratings = pd.Series(data=["BBB-", "BB+", "AAA"], name="rating")
    act = rtg.get_rating_buckets(ratings=ratings, rating_provider="S&P", bucket="grade")
    exp = pd.Series(
        data=["investment grade", "sub-investment grade", "investment grade"],
        name="rtg_bucket_rating",
    )
    assert_series_equal(act, exp, check_dtype=False)


def test_get_rating_buckets_df() -> None:
    """It sorts every column of a dataframe into rating buckets."""
    ratings = pd.DataFrame(
        data={
            "rtg_SP": ["AA+", "BBB-", "BB+", "foo"],
            "Moody's rating": ["A3", "Caa1", "C", "Aaa"],
        }
    )
    act = rtg.get_rating_buckets(ratings=ratings)
    exp = pd.DataFrame(
        data={
            "rtg_bucket_rtg_SP": ["AA", "BBB", "BB", np.nan],
            "rtg_bucket_Moody's rating": ["A", "Caa", "C", "Aaa"],
        }
    )
    assert_frame_equal(act, exp, check_dtype=False)


def test_get_rating_buckets_df_explicit_providers() -> None:
    """It uses explicitly given rating providers for a dataframe."""
    ratings = pd.DataFrame(data=[["AA-", "Ba2"], ["B+", "Aa1"]])
    act = rtg.get_rating_buckets(
        ratings=ratings, rating_provider=["Fitch", "Moody"], bucket="grade"
    )
    exp = pd.DataFrame(
        data={
            "rtg_bucket_0": ["investment grade", "sub-investment grade"],
            "rtg_bucket_1": ["sub-investment grade", "investment grade"],
        }
    )
    assert_frame_equal(act, exp, check_dtype=False)
