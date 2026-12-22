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

export interface SeasonOption {
  id: string;
  label: string;
  is_current?: boolean;
  bruins_games?: number;
}

export interface ManifestArtifact {
  available_seasons?: SeasonOption[];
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

export interface GoalieZoneStat {
  sog: number;
  goals: number;
  sv_pct: number;
  lg_sv_pct: number;
  delta: number;
}

export interface LinemateStat {
  name: string;
  toi_min: number;
  xgf_pct: number;
}

export interface WowyRow {
  name: string;
  tog_min: number;
  tog_xgf: number;
  p_wo_min: number;
  p_wo_xgf: number | null;
  m_wo_min: number;
  m_wo_xgf: number | null;
}

export interface WithVsWithout {
  on_xgf_60: number;
  off_xgf_60: number;
  on_xga_60: number;
  off_xga_60: number;
  on_xgf_pct: number;
  off_xgf_pct: number;
  rel_xgf_60: number;
  rel_xga_60: number;
}

export interface YearlyContractRow {
  season: string;
  fair_m: number;
  cap_m: number;
  surplus_m: number | null;
  signed: boolean;
}

export interface PlayerPillar {
  key: string;
  short: string;
  label: string;
  pct: number | null;
  metric_line: string;
}

export interface DomainItem {
  key: string;
  label: string;
  pct: number | null;
  detail: string;
}

export interface PlayerDomain {
  key: string;
  title: string;
  avg_pct: number | null;
  vs_avg_goals?: number | null;
  vs_avg_label?: string | null;
  items: DomainItem[];
}

export interface StyleComp {
  name: string;
  team: string;
  sim: number;
}

export interface ShotTypeSplit {
  wrist: number;
  snap: number;
  slap: number;
  other: number;
}

export interface ZoneFinStat {
  shots: number;
  goals: number;
  xg: number;
  g_minus_xg: number;
}

export interface GoalieScatterPoint {
  pid: number;
  name: string;
  team: string;
  env_xga_60: number;
  gsax_60: number;
  xga: number;
  ovr: number;
}

export interface PlayerCardProfile {
  player_id: number;
  name: string;
  team: string;
  pos: "C" | "LW" | "RW" | "D" | "G";
  bio: {
    sweater: number;
    age: number;
    shoots: string;
    height: string;
    weight: number;
    country: string;
    headshot: string;
  };
  war_84: number;
  talent_war_84: number;
  season_war_84: number;
  war_pct: number;
  ovr: number;
  ovr_ci: number;
  market_value_m: number;
  cap_hit_m: number;
  surplus_m: number;
  contract: {
    cap_hit_m: number;
    fair_value_m: number;
    surplus_m: number;
    value_3y_m: number;
    cap_3y_m: number;
    surplus_3y_m: number;
    years_left: number;
    expiry_year: number;
    expiry_status: string;
    clause: string;
    yearly?: YearlyContractRow[];
  };
  archetype: string;
  breakdown: WarBreakdown;
  rapm: {
    off_60: number | null;
    def_60: number | null;
    net_60: number | null;
    se_off: number | null;
    se_def: number | null;
    se_net: number | null;
    cf_net_60: number | null;
    cf_off_60?: number | null;
    cf_def_60?: number | null;
    se_cf_off?: number | null;
    se_cf_def?: number | null;
    xg_per_cf?: number | null;
    xg_per_ca?: number | null;
  };
  box: {
    gp: number;
    goals: number;
    non_en_goals: number;
    en_goals: number;
    assists: number;
    points: number;
    plus_minus: number;
    shots: number;
    sh_pct: number;
    xsh_pct: number;
    pp_goals: number;
    pim: number;
    toi_pg: number;
    p60: number;
    p1_60?: number;
    ixg: number;
    g_minus_xg: number;
    ixg60: number;
    ihdcf60: number;
    iscf60: number;
    pace_g: number;
    pace_pts: number;
  };
  micro: {
    pen_drawn: number;
    pen_taken: number;
    pen_net: number;
    a1: number;
    a2: number;
    a1_share: number;
    takeaways: number;
    giveaways: number;
    dz_giveaways: number;
    rebounds_created: number;
    fo_pct: number;
    blk_hit_60: number;
  };
  edge: {
    max_speed_mph: number | null;
    max_speed_pct: number | null;
    bursts_20: number | null;
    bursts_20_pct: number | null;
    bursts_22?: number | null;
    shot_speed_mph: number | null;
    shot_speed_pct: number | null;
    shots_90?: number | null;
    oz_pct: number | null;
    oz_pct_rank: number | null;
    nz_pct?: number | null;
    dz_pct: number | null;
    distance_mi: number | null;
    distance_pct: number | null;
    dist_per_60?: number | null;
    g_above_900: number | null;
  };
  on_ice: {
    toi_5v5: number;
    toi_pp: number;
    toi_pk: number;
    xgf_pct: number;
    rel_xgf_pct: number;
    close_xgf_pct: number;
    lead_xgf_pct?: number;
    tied_xgf_pct?: number;
    trail_xgf_pct?: number;
    hdcf_pct: number;
    scf_pct: number;
    pdo: number;
    has_nst: boolean;
    cf_60?: number;
    ca_60?: number;
    xgf_60?: number;
    xga_60: number;
    hdca_60?: number;
    nst_irush_60?: number;
    nst_ireb_60?: number;
    pp_xgf_60?: number;
    pk_xga_60?: number;
    cf_pct: number;
    gf_pct: number;
    oz_pct: number;
    qoc_pct: number;
    qot_pct: number;
    usage_label: string;
    top_linemates: LinemateStat[];
    wowy?: WowyRow[];
    with_vs_without?: WithVsWithout;
  };
  progression: {
    y24: number | null;
    y25: number | null;
    y26: number;
    p27: number;
    p27_lo?: number;
    p27_hi?: number;
    p28: number;
    p28_lo?: number;
    p28_hi?: number;
    trend_delta: number;
  };
  rolling_10gp?: {
    games: [number, number, number, number][];
    l10_ixg_pg: number;
    sea_ixg_pg: number;
    delta_pg: number;
  };
  spatial: {
    slot_pct: number;
    avg_dist: number;
    hd_shots: number;
    fenwick: number;
    shot_types: ShotTypeSplit;
    danger_dna?: {
      royal_road_pct: number;
      rush_pct: number;
      rebound_pct: number;
    };
    zone_finishing?: Record<string, ZoneFinStat>;
    shots: [number, number, number, number, number][];
    goalie_zones: Record<string, GoalieZoneStat>;
  };
  goalie: {
    wins: number;
    losses: number;
    otl: number;
    shutouts: number;
    sv_pct: number;
    gaa: number;
    gsax_raw: number;
    gsax_60?: number;
    xga: number;
    hd_sv_pct: number;
    hd_lg_sv_pct: number;
    md_sv_pct: number;
    md_lg_sv_pct: number;
    perim_sv_pct: number;
    perim_lg_sv_pct: number;
    ld_sv_pct: number;
    rebound_ctrl: number;
    qs_pct: number;
    env_xga_60: number;
    hd_sa_60: number;
    ev_sv_pct: number;
    ev_gsax: number;
    ev_sa: number;
    pk_sv_pct: number;
    pk_gsax: number;
    pk_sa: number;
    slot_ga: number;
    outside_ga: number;
    rush_sv_pct?: number;
    reb_sv_pct?: number;
    close_sv_pct?: number;
    last5_gsax?: number;
    has_nst_g?: boolean;
    nst_gsaa?: number | null;
    nst_rush_against?: number | null;
    nst_reb_against?: number | null;
    ga_shot_types: ShotTypeSplit;
    cum_gsax: [number, number][];
  };
  percentiles: Record<string, number | null>;
  pillars: PlayerPillar[];
  domains?: PlayerDomain[];
  radar_benchmark?: number[];
  style_comps: StyleComp[];
  sustainability: {
    status: string;
    tone: "ok" | "warn" | "up";
    note: string;
  };
  dna: {
    strengths: string[];
    watchouts: string[];
    verdict: string;
  };
}

export interface PlayerCardsArtifact {
  season: string;
  summary: {
    version?: string;
    updated_utc: string;
    total_players: number;
    skaters: number;
    goalies: number;
    salary_cap_m: number;
    has_edge: boolean;
    has_history_3y: boolean;
    has_contracts: boolean;
    has_nst: boolean;
    has_nst_goalies?: boolean;
    top_skater: string | null;
    top_goalie: string | null;
  };
  goalie_scatter?: GoalieScatterPoint[];
  players: PlayerCardProfile[];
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