import type { CanvasFormat } from "../components/CardFrame";
import { WarV2Container } from "./war_v2/WarV2Container";

interface WarModuleProps {
  format: CanvasFormat;
  focusPlayerId?: number | null;
  onSendToTrade?: (nhlId: number) => void;
}

export function WarModule({ format, focusPlayerId, onSendToTrade }: WarModuleProps) {
  return <WarV2Container format={format} focusPlayerId={focusPlayerId} onSendToTrade={onSendToTrade} />;
}
