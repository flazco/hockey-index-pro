export interface TeamMeta {
  code: string;
  name: string;
  color: string;
}

export const NHL_TEAM_META: Record<string, TeamMeta> = {
  ANA: { code: "ANA", name: "Anaheim Ducks", color: "#CF4520" },
  BOS: { code: "BOS", name: "Boston Bruins", color: "#111827" },
  BUF: { code: "BUF", name: "Buffalo Sabres", color: "#003087" },
  CAR: { code: "CAR", name: "Carolina Hurricanes", color: "#CE1126" },
  CBJ: { code: "CBJ", name: "Columbus Blue Jackets", color: "#002654" },
  CGY: { code: "CGY", name: "Calgary Flames", color: "#C8102E" },
  CHI: { code: "CHI", name: "Chicago Blackhawks", color: "#CF0A2C" },
  COL: { code: "COL", name: "Colorado Avalanche", color: "#6F263D" },
  DAL: { code: "DAL", name: "Dallas Stars", color: "#006847" },
  DET: { code: "DET", name: "Detroit Red Wings", color: "#CE1126" },
  EDM: { code: "EDM", name: "Edmonton Oilers", color: "#041E42" },
  FLA: { code: "FLA", name: "Florida Panthers", color: "#C8102E" },
  LAK: { code: "LAK", name: "Los Angeles Kings", color: "#1E293B" },
  MIN: { code: "MIN", name: "Minnesota Wild", color: "#154734" },
  MTL: { code: "MTL", name: "Montréal Canadiens", color: "#AF1E2D" },
  NJD: { code: "NJD", name: "New Jersey Devils", color: "#CE1126" },
  NSH: { code: "NSH", name: "Nashville Predators", color: "#041E42" },
  NYI: { code: "NYI", name: "New York Islanders", color: "#00539B" },
  NYR: { code: "NYR", name: "New York Rangers", color: "#0038A8" },
  OTT: { code: "OTT", name: "Ottawa Senators", color: "#C52032" },
  PHI: { code: "PHI", name: "Philadelphia Flyers", color: "#EA580C" },
  PIT: { code: "PIT", name: "Pittsburgh Penguins", color: "#111827" },
  SEA: { code: "SEA", name: "Seattle Kraken", color: "#0F4C5C" },
  SJS: { code: "SJS", name: "San Jose Sharks", color: "#006D75" },
  STL: { code: "STL", name: "St. Louis Blues", color: "#002F87" },
  TBL: { code: "TBL", name: "Tampa Bay Lightning", color: "#002868" },
  TOR: { code: "TOR", name: "Toronto Maple Leafs", color: "#00205B" },
  UTA: { code: "UTA", name: "Utah Mammoth", color: "#0F172A" },
  VAN: { code: "VAN", name: "Vancouver Canucks", color: "#00205B" },
  VGK: { code: "VGK", name: "Vegas Golden Knights", color: "#8C6D1F" },
  WPG: { code: "WPG", name: "Winnipeg Jets", color: "#041E42" },
  WSH: { code: "WSH", name: "Washington Capitals", color: "#C8102E" },
};

export function getTeamColor(code: string): string {
  return NHL_TEAM_META[code]?.color ?? "#0F172A";
}

export function getTeamBrightColor(code: string): string {
  return getTeamColor(code);
}

export function getTeamLogoUrl(code: string): string {
  return `https://assets.nhle.com/logos/nhl/svg/${code}_light.svg`;
}