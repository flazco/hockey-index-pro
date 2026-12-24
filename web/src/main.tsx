import "./design/flazco-tokens.css";
import "./ui/flazco-ui.css";
import "./ui/league-modules.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./design/tokens.css";
import { App } from "./App";
import "./design/bruins-theme.css";
import { PlayerHubDrawer } from "./components/PlayerHubDrawer";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <>
      <App />
      <PlayerHubDrawer />
    </>
  </StrictMode>
);
