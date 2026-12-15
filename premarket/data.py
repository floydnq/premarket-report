"""Market data fetching (Yahoo Finance via yfinance) with retries.

Every fetch either returns a non-empty DataFrame indexed in America/New_York
or raises DataError -- callers show a "DATA UNAVAILABLE" banner on error,
never stale numbers.
"""
import time

import pandas as pd
import yfinance as yf

ET = "America/New_York"


class DataError(Exception):
    pass


def _fetch(symbol, period, interval, prepost, retries=4):
    last_err = None
    for attempt in range(retries):
        try:
            df = yf.Ticker(symbol).history(period=period, interval=interval,
                                            prepost=prepost, auto_adjust=False)
            if df is not None and not df.empty:
                df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
                if df.index.tz is None:
                    df.index = df.index.tz_localize("UTC")
                df.index = df.index.tz_convert(ET)
                return df
            last_err = "empty response"
        except Exception as e:  # yfinance raises many types; record and retry
            last_err = repr(e)
        time.sleep(5 * (attempt + 1))  # backoff: 5s, 10s, 15s...
    raise DataError(f"{symbol} {interval}: {last_err}")


def intraday(symbol):
    """~60 days of 5-minute bars incl. overnight (Yahoo's max for 5m)."""
    return _fetch(symbol, "60d", "5m", prepost=True)


def daily(symbol):
    """2 years of daily bars (RTH open/close for ETFs)."""
    df = _fetch(symbol, "2y", "1d", prepost=False)
    df.index = df.index.normalize()
    return df
