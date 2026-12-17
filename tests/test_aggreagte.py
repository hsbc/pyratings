# Copyright 2023 HSBC Global Asset Management (Deutschland) GmbH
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

"""Module contains unit tests for aggregation functions."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import pyratings as rtg


def test_get_weighted_average() -> None:
    """It returns a weighted avaergae."""
    rating_scores = pd.Series(
        data=[1, 5, 7, 9, np.nan, 12, 15, np.nan, 22], name="rating_scores"
    )
    weights = pd.Series(
        data=[0.1, 0.2, 0.15, 0.05, 0.1, 0.25, 0.05, 0.05, 0.05], name="weights"
    )
    actual = rtg.get_weighted_average(data=rating_scores, weights=weights)
    expectations = (
        1 * 0.1 + 5 * 0.2 + 7 * 0.15 + 9 * 0.05 + 12 * 0.25 + 15 * 0.05 + 22 * 0.05
    ) / 0.85

    np.testing.assert_almost_equal(actual, expectations)


PORT_RATINGS = pd.DataFrame(
    data={
        "rtg_SP": ["AAA", "AA- *-", "BBB+", "BB-"],
        "rtg_Moody": ["Aa1", "A1", "Baa3", "B1 (CwNegative)"],
        "rtg_Fitch": ["AA", "AA-", "BBB", "BB"],
    }
)
PORT_WEIGHTS = pd.Series(data=[0.4, 0.3, 0.2, 0.1])


@pytest.mark.parametrize(
    ("method", "rating_provider_output", "exp"),
    [
        # worst scores 3, 5, 10, 14 -> 6.1 -> 6
        ("worst", "S&P", "A"),
        ("worst", "Moody", "A2"),
        # best scores 1, 4, 8, 12 -> 4.4 -> 4
        ("best", "Fitch", "AA-"),
        # second best scores 2, 4, 9, 13 -> 5.1 -> 5
        ("second_best", "S&P", "A+"),
    ],
)
def test_get_port_avg_rating_df(
    method: str, rating_provider_output: str, exp: str
) -> None:
    """It cleans, consolidates and averages the ratings of a dataframe."""
    act = rtg.get_port_avg_rating(
        ratings=PORT_RATINGS,
        weights=PORT_WEIGHTS,
        method=method,
        rating_provider_output=rating_provider_output,
    )
    assert act == exp


def test_get_port_avg_rating_does_not_modify_input() -> None:
    """It leaves the input ratings untouched."""
    ratings = PORT_RATINGS.copy()
    rtg.get_port_avg_rating(ratings=ratings, weights=PORT_WEIGHTS)
    pd.testing.assert_frame_equal(ratings, PORT_RATINGS)


def test_get_port_avg_rating_series_with_unrated_and_percentages() -> None:
    """It excludes unrated securities and rescales percentage weights."""
    act = rtg.get_port_avg_rating(
        ratings=pd.Series(data=["A", "BBB", "NR", np.nan], name="Fitch"),
        weights=pd.Series(data=[50, 25, 15, 10]),
    )
    # (6 * 50 + 9 * 25) / 75 = 7
    assert act == "A-"


def test_get_port_avg_rating_explicit_provider_without_clean() -> None:
    """It uses explicit rating providers and skips cleaning if requested."""
    ratings = pd.DataFrame(data=[["AA", "Aa2"], ["AA *-", "Aa2"]])
    act = rtg.get_port_avg_rating(
        ratings=ratings,
        weights=pd.Series(data=[0.5, 0.5]),
        rating_provider_input=["S&P", "Moody"],
        clean=False,
    )
    # without cleaning "AA *-" is not a valid rating -> only Moody's counts in row 2
    assert act == "AA"


def test_get_port_avg_rating_matches_case_study() -> None:
    """It reproduces the documented portfolio average rating (AA-)."""
    port_df = pd.read_excel(
        Path(__file__).parents[1] / "docs" / "case_studies" / "portfolio.xlsx",
        sheet_name="long_term_ratings",
    )
    act = rtg.get_port_avg_rating(
        ratings=port_df[["BB Comp", "SP", "Moody", "Fitch"]],
        weights=port_df["weight"],
        rating_provider_input=["Bloomberg", "S&P", "Moody", "Fitch"],
    )
    assert act == "AA-"


def test_get_port_avg_rating_short_term() -> None:
    """It returns a short-term rating if tenor is short-term."""
    ratings = pd.DataFrame(data={"rtg_SP": ["A-1+", "A-2"], "rtg_Fitch": ["F1", "F2"]})
    act = rtg.get_port_avg_rating(
        ratings=ratings,
        weights=pd.Series(data=[0.5, 0.5]),
        tenor="short-term",
        rating_provider_output="S&P",
    )
    # worst equivalent LT scores (base strategy): 6.5 and 8 -> 7.25 -> 7 -> A-2
    assert act == "A-2"


def test_get_port_avg_rating_invalid_method() -> None:
    """It raises an error for an unknown consolidation method."""
    with pytest.raises(ValueError, match="Invalid method"):
        rtg.get_port_avg_rating(
            ratings=PORT_RATINGS, weights=PORT_WEIGHTS, method="foo"
        )


def test_get_port_avg_rating_no_valid_rating() -> None:
    """It raises an error if no security has a valid rating."""
    with pytest.raises(ValueError, match="valid rating"):
        rtg.get_port_avg_rating(
            ratings=pd.Series(data=["NR", np.nan], name="S&P"),
            weights=pd.Series(data=[0.5, 0.5]),
        )
