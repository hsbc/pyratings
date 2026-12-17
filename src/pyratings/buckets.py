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

"""Module contains functions to sort long-term ratings into rating buckets.

Two kinds of buckets are supported:

- ``"category"`` groups the notches of a rating category, e.g. 'AA+', 'AA' and 'AA-'
  all belong to the bucket 'AA'. The bucket labels follow the rating scale of the
  respective rating provider, e.g. Moody's 'Aa1', 'Aa2' and 'Aa3' belong to 'Aa'.
- ``"grade"`` distinguishes between "investment grade" (rating score 1 to 10, i.e.
  'BBB-'/'Baa3' or better) and "sub-investment grade" (rating score 11 to 22).

| Score | Category bucket (S&P) | Category bucket (Moody's) | Grade bucket         |
|------:|:---------------------:|:-------------------------:|:--------------------:|
|     1 |          AAA          |            Aaa            | investment grade     |
|  2-4  |           AA          |             Aa            | investment grade     |
|  5-7  |           A           |             A             | investment grade     |
|  8-10 |          BBB          |            Baa            | investment grade     |
| 11-13 |           BB          |             Ba            | sub-investment grade |
| 14-16 |           B           |             B             | sub-investment grade |
| 17-19 |          CCC          |            Caa            | sub-investment grade |
|    20 |           CC          |             Ca            | sub-investment grade |
|    21 |           C           |             C             | sub-investment grade |
|    22 |           D           |             D             | sub-investment grade |

"""

from __future__ import annotations  # required for Python < 3.10

import re
from typing import Literal

import numpy as np
import pandas as pd

from pyratings.get_scores import get_scores_from_ratings
from pyratings.utils import (
    VALUE_ERROR_PROVIDER_MANDATORY,
    _extract_rating_provider,
    _get_translation_dict,
    valid_rtg_agncy,
)

# Middle notch (rating score) of each rating category. Removing the notch modifier
# from the corresponding rating yields the category label.
_CATEGORY_SCORE_RANGES = {
    1: range(1, 2),
    3: range(2, 5),
    6: range(5, 8),
    9: range(8, 11),
    12: range(11, 14),
    15: range(14, 17),
    18: range(17, 20),
    20: range(20, 21),
    21: range(21, 22),
    22: range(22, 23),
}
_MAX_INVESTMENT_GRADE_SCORE = 10


def _get_bucket_dict(
    rating_provider: str, bucket: Literal["category", "grade"]
) -> dict[int, str]:
    """Create dictionary to translate rating scores into rating buckets."""
    if bucket == "grade":
        return {
            score: (
                "investment grade"
                if score <= _MAX_INVESTMENT_GRADE_SCORE
                else "sub-investment grade"
            )
            for score in range(1, 23)
        }

    scores_to_rtg = _get_translation_dict(
        "scores_to_rtg", rating_provider=rating_provider, tenor="long-term"
    )
    bucket_dict = {}
    for mid_score, scores in _CATEGORY_SCORE_RANGES.items():
        label = re.sub(r"\d", "", scores_to_rtg[mid_score]).strip()
        bucket_dict.update(dict.fromkeys(scores, label))
    return bucket_dict


def get_rating_buckets(
    ratings: str | pd.Series | pd.DataFrame,
    rating_provider: str | list[str] | None = None,
    bucket: Literal["category", "grade"] = "category",
) -> str | pd.Series | pd.DataFrame:
    """Sort long-term ratings into rating buckets.

    Parameters
    ----------
    ratings
        Long-term rating(s) to be sorted into buckets.
    rating_provider
        Should contain any valid rating provider out of
        {"Fitch", "Moody's", "S&P", "Bloomberg", "DBRS"}.

        If None, `rating_provider` will be inferred from the series name or dataframe
        column names.
    bucket
        Kind of bucket. Must be in {"category", "grade"}.

        - "category": Main rating category, e.g. 'AA' for 'AA+', 'AA' and 'AA-'.
        - "grade": "investment grade" or "sub-investment grade".

    Returns
    -------
    Union[str, pd.Series, pd.DataFrame]
        Rating bucket(s). Invalid ratings will be returned as NaN.
        If returns a ``pd.Series``, the series name will be `rtg_bucket` suffixed by
        `ratings.name`.
        If returns a ``pd.DataFrame``, the column names will be `rtg_bucket` suffixed
        by the respective `ratings.columns`.

    Raises
    ------
    ValueError
        If providing a single rating and `rating_provider` is None, or if `bucket` is
        invalid.

    Examples
    --------
    Sorting a single rating into its rating category:

    >>> get_rating_buckets(ratings="BBB-", rating_provider="S&P")
    'BBB'

    >>> get_rating_buckets(ratings="Baa3", rating_provider="Moody's", bucket="grade")
    'investment grade'

    Sorting a ``pd.Series`` of ratings:

    >>> import pandas as pd
    >>> ratings_series = pd.Series(
    ...     data=["Aaa", "Aa3", "Baa1", "Ba1", "Caa2", "foo"], name="rtg_Moody"
    ... )
    >>> get_rating_buckets(ratings=ratings_series).to_list()
    ['Aaa', 'Aa', 'Baa', 'Ba', 'Caa', nan]

    Sorting a ``pd.Series`` of ratings into investment grade and sub-investment
    grade:

    >>> grade_series = pd.Series(data=["BBB-", "BB+", "foo"], name="rtg_Fitch")
    >>> get_rating_buckets(ratings=grade_series, bucket="grade").to_list()
    ['investment grade', 'sub-investment grade', nan]

    Sorting a ``pd.DataFrame`` of ratings:

    >>> ratings_df = pd.DataFrame(
    ...     data={
    ...         "rtg_SP": ["AA+", "BBB-", "BB+"],
    ...         "rtg_Fitch": ["A-", "CCC+", "D"],
    ...     }
    ... )
    >>> get_rating_buckets(ratings=ratings_df)
      rtg_bucket_rtg_SP rtg_bucket_rtg_Fitch
    0                AA                    A
    1               BBB                  CCC
    2                BB                    D

    """
    if bucket not in ("category", "grade"):
        raise ValueError("Invalid bucket. Must be in ['category', 'grade'].")

    valid_provider = valid_rtg_agncy["long-term"]

    if isinstance(ratings, str):
        if rating_provider is None:
            raise ValueError(VALUE_ERROR_PROVIDER_MANDATORY)
        rating_provider = _extract_rating_provider(
            rating_provider=rating_provider, valid_rtg_provider=valid_provider
        )
        score = get_scores_from_ratings(
            ratings=ratings, rating_provider=rating_provider, tenor="long-term"
        )
        if pd.isna(score):
            return np.nan
        return _get_bucket_dict(rating_provider, bucket)[int(score)]

    if isinstance(ratings, pd.Series):
        rating_provider = _extract_rating_provider(
            rating_provider=ratings.name
            if rating_provider is None
            else rating_provider,
            valid_rtg_provider=valid_provider,
        )
        scores = get_scores_from_ratings(
            ratings=ratings, rating_provider=rating_provider, tenor="long-term"
        )
        return pd.Series(
            data=scores.map(_get_bucket_dict(rating_provider, bucket)),
            name=f"rtg_bucket_{ratings.name}",
        )

    if isinstance(ratings, pd.DataFrame):
        rating_provider = _extract_rating_provider(
            rating_provider=(
                ratings.columns.to_list()
                if rating_provider is None
                else rating_provider
            ),
            valid_rtg_provider=valid_provider,
        )
        if isinstance(rating_provider, str):
            rating_provider = [rating_provider]

        # Recursive call of `get_rating_buckets` for every column in dataframe
        return pd.concat(
            [
                get_rating_buckets(
                    ratings=ratings[col], rating_provider=provider, bucket=bucket
                )
                for col, provider in zip(ratings.columns, rating_provider, strict=True)
            ],
            axis=1,
        )

    raise TypeError("ratings must be a str, pd.Series or pd.DataFrame.")
