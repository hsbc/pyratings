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

"""Module contains aggregation functions."""

from __future__ import annotations  # required for Python < 3.10

from typing import Literal

import pandas as pd

from pyratings.clean import get_pure_ratings
from pyratings.consolidate import (
    get_best_scores,
    get_second_best_scores,
    get_worst_scores,
)
from pyratings.get_ratings import get_ratings_from_scores
from pyratings.get_scores import get_scores_from_ratings


def get_weighted_average(data: pd.Series, weights: pd.Series) -> float:
    """Compute weighted average.

    Parameters
    ----------
    data
        Contains numerical values.
    weights
        Contains weights (between 0 and 1) with respect to `data`.

    Returns
    -------
    float
        Weighted average data.

    Notes
    -----
    Computing the weighted average is simply the sumproduct of `data` and `weights`.
    ``nan`` in `data` will be excluded from calculating the weighted average. All
    corresponding weights will be ignored. As a matter of fact, the remaining
    weights will be upscaled so that the weights of all ``non-nan`` rows in `data` will
    sum up to 1 (100%).

    Examples
    --------
    >>> import numpy as np
    >>> import pandas as pd

    >>> rtg_scores = pd.Series(data=[5, 7, 9])
    >>> wgt = pd.Series(data=[0.5, 0.3, 0.2])
    >>> get_weighted_average(data=rtg_scores, weights=wgt)
    np.float64(6.4)

    >>> warf = pd.Series(data=[500, 735, np.nan, 93, np.nan])
    >>> wgt = pd.Series(data=[0.4, 0.1, 0.1, 0.2, 0.2])
    >>> get_weighted_average(data=warf, weights=wgt).round(2)
    np.float64(417.29)
    """
    # find indices in warf that correspond to np.nan
    idx_nan = data[pd.isna(data)].index

    # sum weights of securities with an actual rating, i.e. rating is not NaN
    weights_non_nan = 1 - sum(weights.loc[idx_nan])

    # upscale to 100%
    weights_upscaled = weights / weights_non_nan

    return data.fillna(0).dot(weights_upscaled)


def get_port_avg_rating(
    ratings: pd.Series | pd.DataFrame,
    weights: pd.Series,
    rating_provider_input: str | list[str] | None = None,
    rating_provider_output: str = "S&P",
    method: Literal["best", "second_best", "worst"] = "worst",
    tenor: Literal["long-term", "short-term"] = "long-term",
    short_term_strategy: Literal["best", "base", "worst"] | None = None,
    clean: bool = True,
) -> str:
    """Compute the average rating of a portfolio in one step.

    The function pipes all steps that are usually needed to compute a portfolio
    average rating:

    1. Clean the ratings, i.e. remove watches/outlooks (optional, see `clean`).
    2. Translate the ratings into numerical rating scores. If `ratings` contains
       ratings from several rating providers, consolidate them on a security level
       according to `method`.
    3. Compute the weighted average rating score.
    4. Translate the average rating score back into a rating.

    Parameters
    ----------
    ratings
        Ratings of the securities in the portfolio. Either a ``pd.Series`` with
        ratings of one rating provider, or a ``pd.DataFrame`` with one column per
        rating provider.
    weights
        Portfolio weights of the securities, aligned with `ratings` by index.
        The weights don't need to sum up to 1 (e.g. percentages are fine): they will
        be rescaled. Securities without a valid rating will be excluded, and the
        weights of the remaining securities will be upscaled accordingly.
    rating_provider_input
        Rating provider(s) of `ratings`. Should contain any valid rating provider out
        of {"Fitch", "Moody's", "S&P", "Bloomberg", "DBRS"}.

        If None, `rating_provider_input` will be inferred from the series name or
        dataframe column names.
    rating_provider_output
        Rating scale of the returned average rating. Should contain any valid rating
        provider out of {"Fitch", "Moody's", "S&P", "Bloomberg", "DBRS"}.
    method
        How to consolidate several ratings of one security, if `ratings` is a
        ``pd.DataFrame``. Must be in {"best", "second_best", "worst"}.
    tenor
        Should contain any valid tenor out of {"long-term", "short-term"}.
    short_term_strategy
        Will only be used, if `tenor` is "short-term". Strategy to translate the
        average rating score back into a short-term rating. Must be in
        {"best", "base", "worst"}. Defaults to "base".
    clean
        If True, remove watches/outlooks from `ratings` before translating them.

    Returns
    -------
    str
        Portfolio average rating according to `rating_provider_output`'s rating
        scale.

    Raises
    ------
    ValueError
        If `method` is invalid or `ratings` contains no valid rating at all.

    Examples
    --------
    >>> import pandas as pd

    >>> ratings_df = pd.DataFrame(
    ...     data={
    ...         "rtg_SP": ["AAA", "AA- *-", "BBB+", "BB-"],
    ...         "rtg_Moody": ["Aa1", "A1", "Baa3", "B1 (CwNegative)"],
    ...         "rtg_Fitch": ["AA", "AA-", "BBB", "BB"],
    ...     }
    ... )
    >>> weights = pd.Series(data=[0.4, 0.3, 0.2, 0.1])
    >>> get_port_avg_rating(ratings=ratings_df, weights=weights)
    'A'

    >>> get_port_avg_rating(
    ...     ratings=ratings_df,
    ...     weights=weights,
    ...     method="best",
    ...     rating_provider_output="Moody",
    ... )
    'Aa3'

    Using a single rating column and percentage weights:

    >>> get_port_avg_rating(
    ...     ratings=pd.Series(data=["A", "BBB", "NR"], name="Fitch"),
    ...     weights=pd.Series(data=[50, 25, 25]),
    ... )
    'A-'

    """
    consolidate_func = {
        "best": get_best_scores,
        "second_best": get_second_best_scores,
        "worst": get_worst_scores,
    }
    if method not in consolidate_func:
        raise ValueError("Invalid method. Must be in ['best', 'second_best', 'worst'].")

    if clean:
        # keep the original names, so that rating providers can still be inferred
        if isinstance(ratings, pd.Series):
            ratings = get_pure_ratings(ratings.copy()).rename(ratings.name)
        else:
            cleaned = get_pure_ratings(ratings.copy())
            cleaned.columns = ratings.columns
            ratings = cleaned

    if isinstance(ratings, pd.Series):
        scores = get_scores_from_ratings(
            ratings=ratings, rating_provider=rating_provider_input, tenor=tenor
        )
    else:
        scores = consolidate_func[method](
            ratings=ratings, rating_provider_input=rating_provider_input, tenor=tenor
        )
    scores = pd.to_numeric(scores, errors="coerce")

    if scores.isna().all():
        raise ValueError("ratings does not contain any valid rating.")

    avg_score = get_weighted_average(data=scores, weights=weights / weights.sum())

    return get_ratings_from_scores(
        rating_scores=avg_score,
        rating_provider=rating_provider_output,
        tenor=tenor,
        short_term_strategy=short_term_strategy,
    )
