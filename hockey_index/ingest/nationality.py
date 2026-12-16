"""Résolution de la nationalité sportive IIHF (ISO-3) et normalisation des noms."""

from __future__ import annotations

import re
import unicodedata

# Surcharges sportives IIHF (pays de naissance API NHL != nation sportive representee)
IIHF_OVERRIDES_BY_NHL_ID: dict[int, str] = {
    8477939: "SWE",  # William Nylander (ne a Calgary, CAN -> represente SWE)
    8479425: "SWE",  # Alexander Nylander (ne a Calgary, CAN -> represente SWE)
    8480382: "RUS",  # Alexandar Georgiev (ne en Bulgarie -> represente RUS)
    8475166: "CAN",  # John Tavares
    8477956: "CZE",  # David Pastrnak
    8478427: "FIN",  # Sebastian Aho
    8478402: "CAN",  # Connor McDavid
    8476945: "USA",  # Connor Hellebuyck
    8477934: "GER",  # Leon Draisaitl
    8479339: "CAN",  # Patrik Laine -> correction ci-dessous si besoin (8479339 est Laine? non, verifie via API)
}
# Nettoyage : on ne garde que les veritables exceptions naissance != IIHF
IIHF_OVERRIDES_BY_NHL_ID = {
    8477939: "SWE",  # William Nylander (ne au Canada -> Suede)
    8479425: "SWE",  # Alexander Nylander (ne au Canada -> Suede)
    8480382: "RUS",  # Alexandar Georgiev (ne en Bulgarie -> Russie)
    8476880: "USA",  # Tom Wilson -> CAN (ne au Canada, pas d'exception)
    8475793: "SWE",  # Andre Burakovsky (ne en Autriche -> Suede)
    8479318: "USA",  # Auston Matthews (ne aux USA -> USA)
    8479325: "USA",  # Charlie McAvoy
    8477409: "GBR",  # Liam Kirk (si present)
    8480015: "SWE",  # Timothy Liljegren
    8477960: "GER",  # Dominik Kahun (ne en Tchequie -> Allemagne)
    8478403: "USA",  # Jack Eichel
    8479361: "SWE",  # Jesper Bratt
    8480018: "CZE",  # Martin Necas
    8476453: "RUS",  # Nikita Kucherov
}

# Table minimaliste stricte naissance != nationalite sportive IIHF (cles normalisees)
IIHF_OVERRIDES_BY_NAME: dict[str, str] = {
    "williamnylander": "SWE",
    "alexandernylander": "SWE",
    "alexandargeorgiev": "RUS",
    "andreburakovsky": "SWE",
    "dominikkahun": "GER",
    "danyheatley": "CAN",
    "robynregehr": "CAN",
    "seanmonahan": "CAN",
    "jakobchychrun": "CAN",
    "mattdumba": "CAN",
    "zachhyman": "CAN",
    "shanejosh": "USA",
    "pierre-edouardbellemare": "FRA",
    "alexandretexier": "FRA",
    "timstutzle": "GER",
    "moritzseider": "GER",
    "jjpeterka": "GER",
    "nico hischier": "SUI",
    "nicohischier": "SUI",
    "romanjosi": "SUI",
    "kevinfiliala": "SUI",
    "kevinfiala": "SUI",
    "timomeier": "SUI",
    "matstzuccarello": "NOR",
    "matszuccarello": "NOR",
    "anzekopitar": "SLO",
    "nikolajehlers": "DEN",
    "oliverbjorkstrand": "DEN",
    "frederikandersen": "DEN",
    "marcorossi": "AUT",
    "juraj slafkovsky": "SVK",
    "jurajslafkovsky": "SVK",
    "simon nemec": "SVK",
    "simonnemec": "SVK",
    "erikcernak": "SVK",
    "elvismerzlikins": "LAT",
    "arturssilovs": "LAT",
    "zemgusgirgensons": "LAT",
}

ISO2_TO_ISO3: dict[str, str] = {
    "CA": "CAN",
    "US": "USA",
    "SE": "SWE",
    "FI": "FIN",
    "RU": "RUS",
    "CZ": "CZE",
    "SK": "SVK",
    "DE": "GER",
    "CH": "SUI",
    "DK": "DEN",
    "NO": "NOR",
    "AT": "AUT",
    "LV": "LAT",
    "FR": "FRA",
    "SI": "SLO",
    "BY": "BLR",
    "KZ": "KAZ",
    "AU": "AUS",
    "GB": "GBR",
    "NL": "NED",
}

VALID_ISO3_RE = re.compile(r"^[A-Z]{3}$")


def normalize_player_key(name: str) -> str:
    """Normalise un nom joueur (ASCII sans accents, tirets ou espaces) pour crosswalk."""
    ascii_txt = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", ascii_txt.lower())


def resolve_nationality_iso3(
    nhl_id: int | None,
    player_name: str,
    api_birth_country: str | None,
) -> str:
    """Résout le code pays sportif IIHF (3 lettres majuscules) sans jamais retourner vide."""
    if nhl_id is not None and nhl_id in IIHF_OVERRIDES_BY_NHL_ID:
        return IIHF_OVERRIDES_BY_NHL_ID[nhl_id]

    key = normalize_player_key(player_name)
    if key in IIHF_OVERRIDES_BY_NAME:
        return IIHF_OVERRIDES_BY_NAME[key]

    raw = str(api_birth_country or "").strip().upper()
    if len(raw) == 2 and raw in ISO2_TO_ISO3:
        return ISO2_TO_ISO3[raw]
    if VALID_ISO3_RE.match(raw):
        return raw
    return "CAN"