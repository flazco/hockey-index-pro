export type FlazcoWorkspace = "bruins" | "league";
export type BruinsViewId = "pulse" | "roster" | "chemistry" | "trade" | "vault" | "goalies";
export type PlayerHubTab = "profile" | "scouting" | "career" | "comps";

export interface OpenPlayerHubDetail {
  playerId: number;
  name?: string;
  team?: string;
  tab?: PlayerHubTab;
}

export interface StageTradeTargetDetail {
  playerId: number;
  name?: string;
  team?: string;
}

export interface InjectChemistryDetail {
  playerId: number;
  name?: string;
  team?: string;
  pos?: string;
  shoots?: string;
  ovr?: number;
  archetype?: string;
  gp?: number;
  g?: number;
  a?: number;
  pts?: number;
  headshot?: string;
  xgf60?: number;
  xga60?: number;
  xgf_pct?: number;
  cf_pct?: number;
  ozs_pct?: number;
}

export const FLAZCO_EVENTS = {
  openPlayer: "flazco:open-player-hub",
  openScouting32: "flazco:open-scouting-32",
  stageTrade: "flazco:stage-trade-target",
  injectChemistry: "flazco:inject-chemistry",
} as const;

let pendingChemTarget: InjectChemistryDetail | null = null;

export function openPlayerHub(detail: OpenPlayerHubDetail): void {
  window.dispatchEvent(new CustomEvent<OpenPlayerHubDetail>(FLAZCO_EVENTS.openPlayer, { detail }));
}

export function openScouting32(playerId: number): void {
  window.dispatchEvent(new CustomEvent<{ playerId: number }>(FLAZCO_EVENTS.openScouting32, { detail: { playerId } }));
}

export function stageTradeTarget(detail: StageTradeTargetDetail): void {
  window.dispatchEvent(new CustomEvent<StageTradeTargetDetail>(FLAZCO_EVENTS.stageTrade, { detail }));
}

export function injectChemistryTarget(detail: InjectChemistryDetail): void {
  pendingChemTarget = detail;
  window.dispatchEvent(new CustomEvent<InjectChemistryDetail>(FLAZCO_EVENTS.injectChemistry, { detail }));
}

export function consumePendingChemTarget(): InjectChemistryDetail | null {
  const cur = pendingChemTarget;
  pendingChemTarget = null;
  return cur;
}
