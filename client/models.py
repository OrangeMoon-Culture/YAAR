"""Shared factory, station and operator identifiers. A signed board TLV is exactly eight bytes."""
MODELS = {1: "AK50", 2: "EF47", 3: "AK50D", 4: "EF47D"}
IDS = {name: number for number, name in MODELS.items()}
HARDWARE = {"AK50": "C", "EF47": "C", "AK50D": "D", "EF47D": "D"}
IMAGE_TAGS = {name: name[:4] + "REV" + rev for name, rev in HARDWARE.items()}


def key_name(model):
    return f"{model}-rev{HARDWARE[model]}.pem"
