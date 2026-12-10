"""Synthetic sample data in the same shape as real NTSB and ASRS exports.

Used by the tests and by `avsafe demo-data` so the whole pipeline runs before
you download anything. The text is generated from templates, so model
accuracy on it says nothing about accuracy on real reports.
"""

from __future__ import annotations

import csv
import random
from datetime import date
from pathlib import Path

CAUSES: dict[str, dict] = {
    "Aircraft-Aircraft power plant": {
        "finding": "Aircraft-Aircraft power plant-Engine (reciprocating)-{part}-Fatigue/wear/corrosion - C",
        "parts": ["Crankshaft", "Cylinder assembly", "Connecting rod", "Turbine blade", "Oil pump"],
        "phrases": [
            "the engine lost power during the climb",
            "oil pressure dropped to zero and the engine seized",
            "a cylinder head separated from the engine case",
            "the pilot heard a loud bang followed by a partial loss of engine power",
            "examination revealed a fractured crankshaft",
            "metal debris was found in the oil filter",
            "the turbine section showed a liberated blade",
        ],
    },
    "Aircraft-Aircraft systems": {
        "finding": "Aircraft-Aircraft systems-{part}-Malfunction - C",
        "parts": ["Landing gear system", "Hydraulic system", "Electrical power system", "Flight control system"],
        "phrases": [
            "the landing gear failed to extend and the airplane landed gear up",
            "the hydraulic pressure indication dropped and the brakes were lost",
            "the alternator failed and the electrical system lost power",
            "the elevator trim cable was found disconnected",
            "the main gear actuator was corroded",
            "the flaps would not retract after takeoff",
        ],
    },
    "Personnel issues-Task performance": {
        "finding": "Personnel issues-Task performance-Use of equip/info-{part}-Pilot - C",
        "parts": ["Aircraft control", "Airspeed", "Directional control", "Altitude"],
        "phrases": [
            "the pilot failed to maintain adequate airspeed and the airplane stalled",
            "the pilot misjudged the flare and the airplane bounced on landing",
            "the student pilot lost directional control during the landing roll",
            "the airplane veered off the runway after touchdown",
            "the pilot did not maintain clearance from trees on approach",
            "the airplane exceeded its critical angle of attack",
        ],
    },
    "Personnel issues-Action/decision": {
        "finding": "Personnel issues-Action/decision-Info processing/decision-{part}-Pilot - C",
        "parts": ["Fuel planning", "Decision making/judgment", "Preflight inspection"],
        "phrases": [
            "both fuel tanks were found empty consistent with fuel exhaustion",
            "the pilot continued visual flight into instrument conditions",
            "the pilot did not perform an adequate preflight inspection",
            "the pilot chose to depart despite a forecast of deteriorating weather",
            "the pilot did not refuel at the previous stop",
            "the pilot elected to take off overweight",
        ],
    },
    "Environmental issues-Conditions/weather/phenomena": {
        "finding": "Environmental issues-Conditions/weather/phenomena-{part}-Effect on operation - F",
        "parts": ["Wind", "Icing", "Convective weather", "Density altitude"],
        "phrases": [
            "a strong gusting crosswind pushed the airplane off the runway",
            "the airplane accumulated structural icing in cloud",
            "the flight encountered a thunderstorm with severe turbulence",
            "a high density altitude degraded climb performance",
            "a sudden tailwind gust occurred during the landing flare",
            "low visibility in fog obscured the runway",
        ],
    },
}

FILLER = [
    "The private pilot was conducting a personal flight.",
    "Visual meteorological conditions prevailed at the time of the accident.",
    "The airplane sustained substantial damage to the left wing.",
    "The pilot reported no injuries.",
    "The flight originated from a local airport about one hour earlier.",
    "A postaccident examination was conducted by the FAA.",
]
AIRCRAFT = [("CESSNA", "172S"), ("PIPER", "PA-28-181"), ("BEECH", "A36"),
            ("CIRRUS", "SR22"), ("BOEING", "737-800")]


def _narrative(rng: random.Random, cause: str) -> str:
    own = rng.sample(CAUSES[cause]["phrases"], 2)
    # Mix in a phrase from another cause now and then, so the task is not trivially separable.
    if rng.random() < 0.25:
        other = rng.choice([c for c in CAUSES if c != cause])
        own.append(rng.choice(CAUSES[other]["phrases"]))
    sentences = [s[0].upper() + s[1:] + "." for s in own] + rng.sample(FILLER, 2)
    rng.shuffle(sentences)
    return " ".join(sentences)


def _month(rng: random.Random, start: int = 2015, end: int = 2024) -> date:
    return date(rng.randint(start, end), rng.randint(1, 12), rng.randint(1, 28))


def write_ntsb(directory: Path, n_events: int = 600, seed: int = 7) -> None:
    """Write events/narratives/Findings/aircraft CSVs like `mdb-export` produces."""
    rng = random.Random(seed)
    directory.mkdir(parents=True, exist_ok=True)
    causes = list(CAUSES)
    events, narrs, finds, acft = [], [], [], []

    for i in range(n_events):
        ev_id = f"2015{i:06d}"
        when = _month(rng)
        cause = rng.choice(causes)
        # Inject a spike: power plant failures surge in summer 2023 (for trend tests).
        if when.year == 2023 and when.month in (6, 7, 8) and rng.random() < 0.7:
            cause = "Aircraft-Aircraft power plant"
        events.append({"ev_id": ev_id, "ev_date": when.strftime("%m/%d/%y 00:00:00"), "ev_type": "ACC"})
        narrs.append({"ev_id": ev_id, "Aircraft_Key": "1", "narr_accp": _narrative(rng, cause),
                      "narr_accf": "", "narr_cause": f"The probable cause was related to {cause.lower()}."})
        if rng.random() < 0.4:  # a contributing finding that is NOT in the probable cause
            other = rng.choice([c for c in causes if c != cause])
            finds.append({"ev_id": ev_id, "Aircraft_Key": "1", "finding_no": "1",
                          "finding_description": CAUSES[other]["finding"].format(part=CAUSES[other]["parts"][0]),
                          "Cm_inPC": "0"})
        finds.append({"ev_id": ev_id, "Aircraft_Key": "1", "finding_no": "2",
                      "finding_description": CAUSES[cause]["finding"].format(part=rng.choice(CAUSES[cause]["parts"])),
                      "Cm_inPC": "1"})
        make, model = rng.choice(AIRCRAFT)
        acft.append({"ev_id": ev_id, "Aircraft_Key": "1", "acft_make": make, "acft_model": model})

    # Rows that must be rejected by quality checks.
    events.append({"ev_id": "BADDATE01", "ev_date": "13/45/99 00:00:00", "ev_type": "ACC"})
    narrs.append({"ev_id": "BADDATE01", "Aircraft_Key": "1", "narr_accp": _narrative(rng, causes[0]),
                  "narr_accf": "", "narr_cause": ""})
    events.append({"ev_id": "SHORT0001", "ev_date": "01/02/20 00:00:00", "ev_type": "INC"})
    narrs.append({"ev_id": "SHORT0001", "Aircraft_Key": "1", "narr_accp": "Too short.",
                  "narr_accf": "", "narr_cause": ""})

    for name, rows in [("events.csv", events), ("narratives.csv", narrs),
                       ("Findings.csv", finds), ("aircraft.csv", acft)]:
        with (directory / name).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)


def write_asrs(path: Path, n_reports: int = 150, seed: int = 11) -> None:
    """Write an ASRS-style CSV with the two-row grouped header."""
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    groups = ["", "Time", "Aircraft 1", "Report 1", "Report 1"]
    names = ["ACN", "Date", "Make Model Name", "Narrative", "Synopsis"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(groups)
        writer.writerow(names)
        for i in range(n_reports):
            cause = rng.choice(list(CAUSES))
            when = _month(rng, 2018, 2024)
            make, model = rng.choice(AIRCRAFT)
            narrative = _narrative(rng, cause).replace("The pilot", "I").replace("the pilot", "I")
            synopsis = f"{make} {model} pilot reported: {narrative.split('.')[0].lower()}."
            writer.writerow([str(1500000 + i), when.strftime("%Y%m"), f"{make} {model}",
                             narrative, synopsis])
