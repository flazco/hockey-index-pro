export type CohortV2 = "C" | "W" | "D" | "G";
export type SlideKeyV2 = "overview" | "role_dna" | "full_log";
export type RatioV2 = "4:5" | "4:3";

export interface TeamThemeV2 {
  team_code: string;
  full_name: string;
  header_bg: string;
  header_accent: string;
  header_text: string;
  header_muted: string;
}

export interface GoalieScatterV2 {
  pid: number;
  name: string;
  team: string;
  env_xga_60: number;
  gsax_60: number;
  xga: number;
  ovr: number;
}

export interface IdentityV2 {
  player_uid: string;
  nhl_id: number;
  first_name: string;
  last_name: string;
  jersey_number: number;
  team_code: string;
  prev_team_code?: string | null;
  nationality_iso3: string;
  effective_pos: string;
  cohort: CohortV2;
  age: number;
  height_weight: string;
  shoots_catches: string;
  line_tags: string[];
  archetype: string;
  deployment_tag: string;
  headshot_url: string;
}

export interface SampleGuardV2 {
  toi_5v5_min: number;
  games_played: number;
  goalie_starts: number;
  goalie_xga_faced: number;
  confidence_score: number;
  low_sample_flag: boolean;
}

export interface GradeItemV2 {
  key: string;
  label: string;
  pct: number | null;
  detail: string;
}

export interface GradeDomainV2 {
  key: string;
  title: string;
  avg_pct: number | null;
  vs_avg_goals: number | null;
  vs_avg_label: string | null;
  items: GradeItemV2[];
}

export interface TrajectoryPointV2 {
  season: string;
  war: number | null;
  p10?: number | null;
  p90?: number | null;
  projected: boolean;
}

export interface WithVsBenchV2 {
  on_xgf_60: number;
  off_xgf_60: number;
  on_xga_60: number;
  off_xga_60: number;
  on_xgf_pct: number;
  off_xgf_pct: number;
  rel_xgf_60: number;
  rel_xga_60: number;
  rel_xgf_pct: number;
}

export interface YearlyValV2 {
  season: string;
  fair_value_m: number;
  cap_hit_m: number;
  surplus_m: number | null;
  signed: boolean;
}

export interface Valuation3YV2 {
  cap_hit_m: number;
  cap_hit_net_m: number;
  cap_pct: number;
  fair_value_m: number;
  surplus_m: number;
  value_3y_m: number;
  years_left: number;
  expiry_year: number;
  expiry_status: string;
  clause: string;
  is_elc: boolean;
  yearly: YearlyValV2[];
}

export interface EdgeSummaryV2 {
  top_speed_mph: number | null;
  top_speed_pct: number | null;
  bursts_20: number | null;
  bursts_20_pct: number | null;
  hardest_shot_mph: number | null;
  hardest_shot_pct: number | null;
  oz_time_pct: number | null;
  oz_time_rank_pct: number | null;
  goalie_above_900_pct: number | null;
}

export interface OverviewV2 {
  headline_kpis: Record<string, string | number>;
  pace_84gp: string;
  index_ovr: number;
  ovr_ci: number;
  cohort_pct: number;
  true_war_3y: number;
  season_war: number;
  gradeboard_12d: GradeDomainV2[];
  war_trajectory_5y: TrajectoryPointV2[];
  irs_dynamics: { z_score: number; status: "DUE FOR REBOUND" | "SUSTAINABLE" | "RUNNING HOT"; note: string };
  its_dynamics: { z_score: number; mode: "STANDARD" | "YEAR 1 (AGE CURVE)"; label: string };
  with_vs_bench: WithVsBenchV2 | null;
  valuation_3y: Valuation3YV2;
  edge_summary: EdgeSummaryV2;
}

export interface RapmRowV2 {
  key: string;
  label: string;
  value: number;
  se: number;
  positive_is_good: boolean;
}

export interface WowyDumbbellV2 {
  mate_name: string;
  tog_min: number;
  tog_xgf_pct: number;
  player_wo_xgf_pct: number | null;
  mate_wo_xgf_pct: number | null;
  tog_x_px: number;
  player_wo_x_px: number | null;
  mate_wo_x_px: number | null;
  player_wo_offset_y: number;
  mate_wo_offset_y: number;
}

export interface RoleDnaV2 {
  shot_geography_or_6zone: Record<string, unknown>;
  bayesian_rapm: RapmRowV2[];
  wowy_dumbbells: WowyDumbbellV2[];
  usage_quadrant_or_landscape: Record<string, unknown>;
  position_specific_module: Record<string, unknown>;
}

export interface StyleCompV2 {
  nhl_id: number;
  name: string;
  team_code: string;
  ovr: number;
  true_war_3y: number;
  cap_hit_m: number;
  similarity_pct: number;
}

export interface FullLogV2 {
  production_table: Record<string, number | string>;
  onice_sva_table: Record<string, number | string>;
  score_state_splits: { label: string; xgf_pct: number }[];
  micro_finishing_table: Record<string, unknown>;
  edge_full_table: Record<string, number | null>;
  contract_full_table: Record<string, unknown>;
  rolling_10g: { games: [number, number, number, number][]; l10_ixg_pg: number; sea_ixg_pg: number; delta_pg: number };
  style_comps: StyleCompV2[];
  scouting_dna_text: string;
}

export interface PlayerCardV2 {
  identity: IdentityV2;
  sample_guard: SampleGuardV2;
  overview: OverviewV2;
  role_dna: RoleDnaV2;
  full_log: FullLogV2;
  meta: { season_id: string; snapshot_utc: string; format_ratio: RatioV2; version: string };
}

export interface PlayerCardsV2Artifact {
  season: string;
  summary: {
    version: string;
    updated_utc: string;
    total_players: number;
    cohorts: Record<CohortV2, number>;
    salary_cap_m: number;
    qa_passed: number;
  };
  team_themes: Record<string, TeamThemeV2>;
  goalie_scatter: GoalieScatterV2[];
  players: PlayerCardV2[];
}