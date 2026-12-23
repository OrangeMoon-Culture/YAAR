"""Shared factory, station and operator identifiers. A signed board TLV is exactly eight bytes."""
MODELS = {1: "AK50", 2: "EF47", 3: "AK50D", 4: "EF47D", 5: "AK50E", 6: "EF47E"}
IDS = {name: number for number, name in MODELS.items()}
HARDWARE = {"AK50": "C", "EF47": "C", "AK50D": "D", "EF47D": "D", "AK50E": "E", "EF47E": "E"}
IMAGE_TAGS = {name: name[:4] + "REV" + rev for name, rev in HARDWARE.items()}


def key_name(model):
    return f"{model}-rev{HARDWARE[model]}.pem"
