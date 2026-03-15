from dataclasses import dataclass
from typing import List

import numpy as np
import pandas as pd


@dataclass
class ParityReport:
    compared_rows: int
    matched_rows: int
    parity_ratio: float
    mismatch_count: int

    def to_dict(self):
        return {
            "compared_rows": self.compared_rows,
            "matched_rows": self.matched_rows,
            "parity_ratio": self.parity_ratio,
            "mismatch_count": self.mismatch_count,
        }


def _normalize_types(df: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col in out.columns:
            try:
                out[col] = pd.to_numeric(out[col])
            except (TypeError, ValueError):
                pass
    return out


def _canonicalize_keys(df: pd.DataFrame, key_columns: List[str]) -> pd.DataFrame:
    out = df.copy()
    for col in key_columns:
        if col in out.columns:
            out[col] = out[col].astype(str)
    return out


def _datetime_match(left: pd.Series, right: pd.Series) -> np.ndarray:
    left_dt = pd.to_datetime(left, utc=True, errors="coerce")
    right_dt = pd.to_datetime(right, utc=True, errors="coerce")
    parseable = left_dt.notna() | right_dt.notna()
    if not parseable.any():
        return np.array([], dtype=bool)
    return ((left_dt == right_dt) | (left_dt.isna() & right_dt.isna())).to_numpy()


def compute_parity(
    offline_df: pd.DataFrame,
    online_df: pd.DataFrame,
    key_columns: List[str],
    value_columns: List[str],
    numeric_tolerance: float = 1e-6,
) -> ParityReport:
    if offline_df.empty or online_df.empty:
        return ParityReport(compared_rows=0, matched_rows=0, parity_ratio=0.0, mismatch_count=0)

    offline_df = _canonicalize_keys(offline_df, key_columns)
    online_df = _canonicalize_keys(online_df, key_columns)

    merged = offline_df.merge(
        online_df,
        how="inner",
        on=key_columns,
        suffixes=("_offline", "_online"),
    )
    if merged.empty:
        return ParityReport(compared_rows=0, matched_rows=0, parity_ratio=0.0, mismatch_count=0)

    merged = _normalize_types(merged, [f"{c}_offline" for c in value_columns] + [f"{c}_online" for c in value_columns])
    match_mask = np.ones(len(merged), dtype=bool)
    for column in value_columns:
        left = merged[f"{column}_offline"]
        right = merged[f"{column}_online"]
        if pd.api.types.is_numeric_dtype(left) and pd.api.types.is_numeric_dtype(right):
            this_mask = np.isclose(left.astype(float), right.astype(float), atol=numeric_tolerance, equal_nan=True)
        else:
            dt_mask = _datetime_match(left, right)
            if dt_mask.size:
                this_mask = dt_mask
            else:
                this_mask = (
                    left.astype(str).where(left.notna(), "__NULL__")
                    == right.astype(str).where(right.notna(), "__NULL__")
                )
        match_mask = match_mask & this_mask

    matched_rows = int(match_mask.sum())
    compared_rows = int(len(merged))
    mismatch_count = compared_rows - matched_rows
    parity_ratio = matched_rows / compared_rows if compared_rows else 0.0
    return ParityReport(
        compared_rows=compared_rows,
        matched_rows=matched_rows,
        parity_ratio=float(parity_ratio),
        mismatch_count=mismatch_count,
    )

