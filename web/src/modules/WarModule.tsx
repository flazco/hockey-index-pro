import type { CanvasFormat } from "../components/CardFrame";
import type { PlayerCardsArtifact } from "../types/artifacts";
import { WarV2Container } from "./war_v2/WarV2Container";

interface WarModuleProps {
  data: PlayerCardsArtifact;
  format: CanvasFormat;
}

export function WarModule({ format }: WarModuleProps) {
  return <WarV2Container format={format} />;
}