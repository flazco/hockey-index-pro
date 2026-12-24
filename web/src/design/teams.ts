export interface TeamMeta {
  code: string;
  name: string;
  color: string;
  secondary: string;
  heroStart: string;
  heroEnd: string;
  isLightHero?: boolean;
}

export const NHL_TEAM_META: Record<string, TeamMeta> = {
  ANA: { code: "ANA", name: "Anaheim Ducks", color: "#CF4520", secondary: "#F3D397", heroStart: "#E85222", heroEnd: "#8F260B" },
  BOS: { code: "BOS", name: "Boston Bruins", color: "#111827", secondary: "#FFB81C", heroStart: "#FFC41F", heroEnd: "#C96A00", isLightHero: true },
  BUF: { code: "BUF", name: "Buffalo Sabres", color: "#003087", secondary: "#FFB81C", heroStart: "#0055C4", heroEnd: "#001C52" },
  CAR: { code: "CAR", name: "Carolina Hurricanes", color: "#CE1126", secondary: "#F8FAFC", heroStart: "#EC1630", heroEnd: "#8A0818" },
  CBJ: { code: "CBJ", name: "Columbus Blue Jackets", color: "#002654", secondary: "#F8FAFC", heroStart: "#0A468F", heroEnd: "#001736" },
  CGY: { code: "CGY", name: "Calgary Flames", color: "#C8102E", secondary: "#F1BE48", heroStart: "#E31937", heroEnd: "#8A081C" },
  CHI: { code: "CHI", name: "Chicago Blackhawks", color: "#CF0A2C", secondary: "#F8FAFC", heroStart: "#E51236", heroEnd: "#87051B" },
  COL: { code: "COL", name: "Colorado Avalanche", color: "#6F263D", secondary: "#7DD3FC", heroStart: "#8C2D4A", heroEnd: "#3E1120" },
  DAL: { code: "DAL", name: "Dallas Stars", color: "#006847", secondary: "#CBD5E1", heroStart: "#008E5B", heroEnd: "#003D27" },
  DET: { code: "DET", name: "Detroit Red Wings", color: "#CE1126", secondary: "#F8FAFC", heroStart: "#E6142B", heroEnd: "#8A0816" },
  EDM: { code: "EDM", name: "Edmonton Oilers", color: "#041E42", secondary: "#FF4C00", heroStart: "#0A4296", heroEnd: "#041633" },
  FLA: { code: "FLA", name: "Florida Panthers", color: "#C8102E", secondary: "#E8C780", heroStart: "#E01635", heroEnd: "#7E091B" },
  LAK: { code: "LAK", name: "Los Angeles Kings", color: "#111827", secondary: "#E2E8F0", heroStart: "#334155", heroEnd: "#090D16" },
  MIN: { code: "MIN", name: "Minnesota Wild", color: "#154734", secondary: "#E5D3B3", heroStart: "#1B6348", heroEnd: "#0B291E" },
  MTL: { code: "MTL", name: "Montréal Canadiens", color: "#AF1E2D", secondary: "#F1F5F9", heroStart: "#D12032", heroEnd: "#6E0E18" },
  NJD: { code: "NJD", name: "New Jersey Devils", color: "#CE1126", secondary: "#F8FAFC", heroStart: "#E8152C", heroEnd: "#820816" },
  NSH: { code: "NSH", name: "Nashville Predators", color: "#041E42", secondary: "#FFB81C", heroStart: "#FFC41F", heroEnd: "#C27803", isLightHero: true },
  NYI: { code: "NYI", name: "New York Islanders", color: "#00539B", secondary: "#F47D30", heroStart: "#0072CE", heroEnd: "#002B5C" },
  NYR: { code: "NYR", name: "New York Rangers", color: "#0038A8", secondary: "#F8FAFC", heroStart: "#0073E6", heroEnd: "#00236B" },
  OTT: { code: "OTT", name: "Ottawa Senators", color: "#C52032", secondary: "#E8C780", heroStart: "#DC1E35", heroEnd: "#7D0D1B" },
  PHI: { code: "PHI", name: "Philadelphia Flyers", color: "#F74902", secondary: "#F8FAFC", heroStart: "#FF5E14", heroEnd: "#A82E00" },
  PIT: { code: "PIT", name: "Pittsburgh Penguins", color: "#111827", secondary: "#FCB514", heroStart: "#27272A", heroEnd: "#09090B" },
  SEA: { code: "SEA", name: "Seattle Kraken", color: "#001628", secondary: "#99D9D9", heroStart: "#0C3A54", heroEnd: "#03121F" },
  SJS: { code: "SJS", name: "San Jose Sharks", color: "#006D75", secondary: "#FB923C", heroStart: "#008E97", heroEnd: "#003D42" },
  STL: { code: "STL", name: "St. Louis Blues", color: "#002F87", secondary: "#FCB514", heroStart: "#0055C4", heroEnd: "#001B52" },
  TBL: { code: "TBL", name: "Tampa Bay Lightning", color: "#002868", secondary: "#E2E8F0", heroStart: "#0050B8", heroEnd: "#001A47" },
  TOR: { code: "TOR", name: "Toronto Maple Leafs", color: "#00205B", secondary: "#F1F5F9", heroStart: "#0064C8", heroEnd: "#00194A" },
  UTA: { code: "UTA", name: "Utah Mammoth", color: "#0F172A", secondary: "#7DD3FC", heroStart: "#1D4E7A", heroEnd: "#091729" },
  VAN: { code: "VAN", name: "Vancouver Canucks", color: "#00205B", secondary: "#6EE7B7", heroStart: "#0052B4", heroEnd: "#001A47" },
  VGK: { code: "VGK", name: "Vegas Golden Knights", color: "#333F42", secondary: "#E5C989", heroStart: "#525D61", heroEnd: "#1E2528" },
  WPG: { code: "WPG", name: "Winnipeg Jets", color: "#041E42", secondary: "#93C5FD", heroStart: "#0D478A", heroEnd: "#041630" },
  WSH: { code: "WSH", name: "Washington Capitals", color: "#C8102E", secondary: "#F8FAFC", heroStart: "#E01434", heroEnd: "#7D081B" },
};

export function getTeamColor(code: string): string {
  return NHL_TEAM_META[code]?.color ?? "#0F172A";
}

export function getTeamSecondaryColor(code: string): string {
  return NHL_TEAM_META[code]?.secondary ?? "#3B82F6";
}

export function getTeamHeroColors(code: string): { start: string; end: string; isLight: boolean } {
  const m = NHL_TEAM_META[code];
  return {
    start: m?.heroStart ?? "#0F172A",
    end: m?.heroEnd ?? "#020617",
    isLight: Boolean(m?.isLightHero),
  };
}

export function getTeamBrightColor(code: string): string {
  return getTeamColor(code);
}

export function getTeamLogoUrl(code: string, variant: "light" | "dark" = "light"): string {
  return `https://assets.nhle.com/logos/nhl/svg/${code}_${variant}.svg`;
}