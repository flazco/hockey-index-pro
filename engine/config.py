from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_LAKE_DIR = ROOT_DIR / "data_lake"
PUBLIC_DATA_DIR = ROOT_DIR / "web" / "public" / "data"

SEASON_ID = "20262027"
SEASON_LABEL = "2026–27"
HISTORICAL_SEASONS = ("20242025", "20252026", "20262027")
GAMES_PER_SEASON = 84
SALARY_CAP_MILLIONS = 104.0
MONTE_CARLO_SIMS = 10_000

NHL_API_WEB = "https://api-web.nhle.com/v1"
NHL_API_STATS = "https://api.nhle.com/stats/rest/en"
NHL_HTML_REPORTS = "https://www.nhl.com/scores/htmlreports"

# Référentiel officiel des 32 franchises NHL (Conférence, Division, Nom complet)
NHL_TEAMS: dict[str, dict[str, str]] = {
    # Eastern — Atlantic (8)
    "BOS": {"conf": "E", "div": "A", "name": "Boston Bruins"},
    "BUF": {"conf": "E", "div": "A", "name": "Buffalo Sabres"},
    "DET": {"conf": "E", "div": "A", "name": "Detroit Red Wings"},
    "FLA": {"conf": "E", "div": "A", "name": "Florida Panthers"},
    "MTL": {"conf": "E", "div": "A", "name": "Montréal Canadiens"},
    "OTT": {"conf": "E", "div": "A", "name": "Ottawa Senators"},
    "TBL": {"conf": "E", "div": "A", "name": "Tampa Bay Lightning"},
    "TOR": {"conf": "E", "div": "A", "name": "Toronto Maple Leafs"},
    # Eastern — Metropolitan (8)
    "CAR": {"conf": "E", "div": "M", "name": "Carolina Hurricanes"},
    "CBJ": {"conf": "E", "div": "M", "name": "Columbus Blue Jackets"},
    "NJD": {"conf": "E", "div": "M", "name": "New Jersey Devils"},
    "NYI": {"conf": "E", "div": "M", "name": "New York Islanders"},
    "NYR": {"conf": "E", "div": "M", "name": "New York Rangers"},
    "PHI": {"conf": "E", "div": "M", "name": "Philadelphia Flyers"},
    "PIT": {"conf": "E", "div": "M", "name": "Pittsburgh Penguins"},
    "WSH": {"conf": "E", "div": "M", "name": "Washington Capitals"},
    # Western — Central (8)
    "CHI": {"conf": "W", "div": "C", "name": "Chicago Blackhawks"},
    "COL": {"conf": "W", "div": "C", "name": "Colorado Avalanche"},
    "DAL": {"conf": "W", "div": "C", "name": "Dallas Stars"},
    "MIN": {"conf": "W", "div": "C", "name": "Minnesota Wild"},
    "NSH": {"conf": "W", "div": "C", "name": "Nashville Predators"},
    "STL": {"conf": "W", "div": "C", "name": "St. Louis Blues"},
    "UTA": {"conf": "W", "div": "C", "name": "Utah Mammoth"},
    "WPG": {"conf": "W", "div": "C", "name": "Winnipeg Jets"},
    # Western — Pacific (8)
    "ANA": {"conf": "W", "div": "P", "name": "Anaheim Ducks"},
    "CGY": {"conf": "W", "div": "P", "name": "Calgary Flames"},
    "EDM": {"conf": "W", "div": "P", "name": "Edmonton Oilers"},
    "LAK": {"conf": "W", "div": "P", "name": "Los Angeles Kings"},
    "SJS": {"conf": "W", "div": "P", "name": "San Jose Sharks"},
    "SEA": {"conf": "W", "div": "P", "name": "Seattle Kraken"},
    "VAN": {"conf": "W", "div": "P", "name": "Vancouver Canucks"},
    "VGK": {"conf": "W", "div": "P", "name": "Vegas Golden Knights"},
}