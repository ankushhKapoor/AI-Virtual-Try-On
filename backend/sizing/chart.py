"""Indian (IND) sizes. General guides, not any brand's own chart.

Women: body measurement chart from https://labeldc.com/pages/size-guide
Men: shirt and trouser chart from https://mfwonline.co.in/blogs/news/size-chart
"""

# Per size: (letter, IND number, largest body measurement in cm that it fits)
WOMEN = {
    "chest": [("XS", 32, 81), ("S", 34, 86), ("M", 36, 91), ("L", 38, 97),
              ("XL", 40, 102), ("XXL", 42, 107), ("3XL", 44, 112)],
    "waist": [("XS", 26, 66), ("S", 28, 71), ("M", 30, 76), ("L", 32, 81),
              ("XL", 34, 86), ("XXL", 36, 91), ("3XL", 38, 97)],
    "hip": [("XS", 35, 89), ("S", 37, 94), ("M", 39, 99), ("L", 41, 104),
            ("XL", 43, 109), ("XXL", 45, 114), ("3XL", 47, 119)],
}
MEN_CHEST = [("S", 38, 96), ("M", 40, 101), ("L", 42, 106), ("XL", 44, 111),
             ("XXL", 46, 116), ("3XL", 48, 122)]
# Men's trousers are sold by waist number, without a letter
MEN_WAIST = [(None, 28, 74), (None, 30, 79), (None, 32, 84), (None, 34, 89),
             (None, 36, 94), (None, 38, 99), (None, 40, 104)]


def scale_to_height(measurements: dict, height_cm: float) -> dict:
    """Rescale the estimated body to the shopper's real height.

    One photo has no true scale: every length on the estimated body is in
    proportion to the height the model guessed.
    """
    factor = height_cm / measurements["height_cm"]
    return {name: round(value * factor, 1) for name, value in measurements.items()}


def _index(rows: list, value: float) -> int:
    """First size that fits; the largest one if none does."""
    return next((i for i, row in enumerate(rows) if value <= row[2]), len(rows) - 1)


def _size(rows: list, index: int) -> dict:
    letter, number, _ = rows[index]
    return {"letter": letter, "ind": number}


def recommend_sizes(measurements: dict, chart: str) -> dict:
    """Size per garment type from the "women" or "men" chart.

    If body parts disagree, the larger size wins.
    """
    if chart == "men":
        chest = _size(MEN_CHEST, _index(MEN_CHEST, measurements["chest_cm"]))
        waist = _size(MEN_WAIST, _index(MEN_WAIST, measurements["waist_cm"]))
        return {"upper": chest, "lower": waist, "overall": chest}

    index = {part: _index(rows, measurements[f"{part}_cm"]) for part, rows in WOMEN.items()}
    lower = max(index["waist"], index["hip"])
    return {
        "upper": _size(WOMEN["chest"], index["chest"]),
        # Bottoms are numbered by waist, dresses and sets by bust
        "lower": _size(WOMEN["waist"], lower),
        "overall": _size(WOMEN["chest"], max(index["chest"], lower)),
    }
