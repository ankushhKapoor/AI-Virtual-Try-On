"""A general adult size guide. These are not any brand's own chart."""

SIZES = ["XS", "S", "M", "L", "XL", "XXL", "3XL"]

# Upper limit in cm of each size except the last
LIMITS = {
    "chest": [86, 91, 97, 102, 107, 117],
    "waist": [71, 76, 81, 86, 91, 102],
    "hip": [89, 94, 99, 104, 109, 117],
}

# Body parts that decide the fit of each garment type
PARTS = {
    "upper": ["chest"],
    "lower": ["waist", "hip"],
    "overall": ["chest", "waist", "hip"],
}


def _index(part: str, value: float) -> int:
    return next((i for i, limit in enumerate(LIMITS[part]) if value < limit), len(SIZES) - 1)


def recommend_sizes(measurements: dict) -> dict:
    """Size per garment type. If body parts disagree, the larger size wins."""
    return {
        garment: SIZES[max(_index(part, measurements[f"{part}_cm"]) for part in parts)]
        for garment, parts in PARTS.items()
    }


def waist_inches(measurements: dict) -> int:
    """Nearest even waist size, as used for jeans and trousers."""
    return 2 * round(measurements["waist_cm"] / 2.54 / 2)
