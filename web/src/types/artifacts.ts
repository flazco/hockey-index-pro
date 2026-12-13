export interface TeamProjection {
  team: string;
  name: string;
  conf: "E" | "W";
  div: "A" | "M" | "C" | "P";
  seed: string;
  in_playoffs: boolean;
  gp: number;
  rec: string;
  pts: number;
  proj_pts: number;
  pts_p10: number;
  pts_p90: number;
  xgf_pct: number;
  po_pct: number;
  div_pct: number;
  cf_pct: number;
  cup_pct: number;
  lotto1_pct: number;
  sos_rank: number;
}

export interface BracketSeries {
  conf: "E" | "W";
  pod: string;
  matchup_tag: string;
  high_team: string;
  high_seed: string;
  low_team: string;
  low_seed: string;
  high_win_pct: number;
  exp_games: number;
}

export interface PlayoffArtifact {
  season: string;
  updated_utc: string;
  simulations: number;
  east_cutoff_pts: number;
  west_cutoff_pts: number;
  teams: TeamProjection[];
  round1_bracket: BracketSeries[];
}

export interface CalibrationSnapshot {
  updated_utc: string;
  graded_games: number;
  accuracy_pct: number | null;
  brier_score: number | null;
  brier_skill_score: number | null;
  log_loss: number | null;
  xg_oof_auc: number;
  xg_oof_brier: number;
}

export interface ManifestArtifact {
  version: string;
  season: string;
  season_label: string;
  updated_utc: string;
  calibration: CalibrationSnapshot;
  artifacts_bytes: Record<string, number>;
}

export interface SlateGame {
  game_id: number;
  game_date: string;
  start_time_utc: string;
  away_team: string;
  home_team: string;
  away_b2b: boolean;
  home_b2b: boolean;
  home_win_prob: number;
  away_win_prob: number;
  home_po_pct: number;
  home_po_if_w: number;
  away_po_pct: number;
  away_po_if_w: number;
  leverage_swing_pct: number;
}

export interface SlateArtifact {
  season: string;
  updated_utc: string;
  games: SlateGame[];
}

export interface EdgeMetric {
  value: number;
  rank: number;
  pct: number;
}

export interface ContourLevel {
  level: number;
  paths: [number, number][][];
}

export interface TeamSpatialProfile {
  team: string;
  gp: number;
  off_index: number;
  off_rank: number;
  def_index: number;
  def_rank: number;
  net_rank: number;
  archetype: string;
  edge_max_mph: EdgeMetric;
  edge_bursts_20: EdgeMetric;
  edge_shot_mph: EdgeMetric;
  edge_oz_pct: EdgeMetric;
  off_contours: ContourLevel[];
  def_contours: ContourLevel[];
}

export interface SpatialArtifact {
  season: string;
  summary: {
    updated_utc: string;
    teams: number;
    league_5v5_xgf_60: number;
    grid_shape: [number, number];
    kde_sigma_ft: number;
  };
  teams: TeamSpatialProfile[];
}

export interface WarBreakdown {
  evo: number;
  evd: number;
  finishing: number;
  pp: number;
  pk: number;
  penalties: number;
  gsax: number;
}

export interface PlayerValuation {
  player_id: number;
  name: string;
  team: string;
  pos: "C" | "LW" | "RW" | "D" | "G";
  age: number;
  war_84: number;
  war_pct: number;
  ovr: number;
  ovr_ci: number;
  breakdown: WarBreakdown;
  rapm_net_60: number | null;
  rapm_off_60: number | null;
  rapm_def_60: number | null;
  rapm_toi_5v5: number;
  cap_hit_m: number;
  market_value_m: number;
  surplus_m: number;
  archetype: string;
}

export interface WarBoardArtifact {
  season: string;
  summary: {
    updated_utc: string;
    total_players: number;
    skaters: number;
    goalies: number;
    salary_cap_m: number;
    dollars_per_war_m: number;
    top_skater: string | null;
    top_goalie: string | null;
  };
  players: PlayerValuation[];
}

export interface ShotEvent {
  sec: number;
  per: number;
  team: string;
  is_home: boolean;
  is_goal: boolean;
  sog: boolean;
  state: string;
  shot_type: string;
  x: number;
  y: number;
  xg: number;
  shooter: string;
}

export interface RecentGame {
  game_id: number;
  game_date: string;
  away_team: string;
  home_team: string;
  away_score: number;
  home_score: number;
  period_type: string;
  away_xg: number;
  home_xg: number;
  away_xg_5v5: number;
  home_xg_5v5: number;
  away_sog: number;
  home_sog: number;
  shots: ShotEvent[];
}

export interface RecentGamesArtifact {
  season: string;
  updated_utc: string;
  games: RecentGame[];
}