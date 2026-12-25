"""Plain indicator maths on lists ordered oldest to newest."""


def sma(values, n, end=None):
    end = len(values) if end is None else end
    if end < n:
        return None
    return sum(values[end - n:end]) / n


def atr(candles, n=14):
    """Simple average of true range over the last n sessions."""
    if len(candles) < n + 1:
        return None
    ranges = [
        max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close))
        for p, c in zip(candles[-n - 1:-1], candles[-n:])
    ]
    return sum(ranges) / n


def change(values, n):
    if len(values) <= n:
        return None
    return values[-1] / values[-1 - n] - 1
