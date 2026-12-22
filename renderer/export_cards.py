"""Export batch Playwright V2.2 — génère les 3 slides PNG @2x (4:5 ou 4:3) sans erreur d'onglet."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from hockey_index.config.constants import DATA_LAKE_DIR, EXPORTS_DIR, SEASON_ID

SLIDE_ORDER = ("overview", "role_dna", "full_log")
SLIDE_FILENAMES = {
    "overview": "01_overview.png",
    "role_dna": "02_role_dna.png",
    "full_log": "03_full_log.png",
}
SLIDE_MARKERS = {
    "overview": "01 / 03",
    "role_dna": "02 / 03",
    "full_log": "03 / 03",
}


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _select_players(
    players: list[dict],
    player_names: list[str],
    team: str | None,
    cohort: str | None,
    top_n: int | None,
) -> list[dict]:
    if player_names:
        wanted = {n.strip().lower() for n in player_names if n.strip()}
        matched = [
            p for p in players
            if f"{p['identity']['first_name']} {p['identity']['last_name']}".lower() in wanted
        ]
        found = {f"{p['identity']['first_name']} {p['identity']['last_name']}".lower() for p in matched}
        missing = sorted(wanted - found)
        if missing:
            print(f"[WARN] Joueurs introuvables dans player_cards_v2.json : {', '.join(missing)}")
        return matched

    pool = list(players)
    if team:
        t = team.strip().upper()
        pool = [p for p in pool if p["identity"]["team_code"].upper() == t]
    if cohort:
        c = cohort.strip().upper()
        pool = [p for p in pool if p["identity"]["cohort"].upper() == c]

    pool.sort(key=lambda p: (p["overview"]["index_ovr"], p["overview"]["true_war_3y"]), reverse=True)
    if top_n is not None and top_n > 0:
        pool = pool[:top_n]
    return pool


def export_batch(
    season: str,
    base_url: str,
    ratio: str,
    slides: list[str],
    targets: list[dict],
    out_root: Path,
) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright n'est pas installé. Lance : pip install playwright && playwright install chromium"
        ) from exc

    if not targets:
        print("[WARN] Aucun joueur sélectionné pour l'export.")
        return 0

    viewport = {"width": 1240, "height": 1520} if ratio == "4:5" else {"width": 1600, "height": 1280}
    ratio_tag = ratio.replace(":", "x")
    card_selector = f"#export-card.tv2-card.ratio-{ratio_tag}"
    exported_count = 0

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport=viewport, device_scale_factor=2)
        page = context.new_page()

        for idx, p in enumerate(targets, start=1):
            ident = p["identity"]
            full_name = f"{ident['first_name']} {ident['last_name']}"
            last_name = ident["last_name"]
            team_code = ident["team_code"]
            player_dir = out_root / season / ratio_tag / team_code / _slugify(full_name)
            player_dir.mkdir(parents=True, exist_ok=True)
            print(f"[{idx}/{len(targets)}] {full_name} ({team_code} · {ident['cohort']} · OVR {p['overview']['index_ovr']})")

            for slide in slides:
                qs = urlencode({"slide": slide, "ratio": ratio, "player": full_name})
                url = f"{base_url.rstrip('/')}/?{qs}"
                page.goto(url, wait_until="networkidle")

                # Bascule obligatoire sur WAR & RAPM tant que la carte V2 (.tv2-card) n'est pas montee
                if page.locator("#export-card.tv2-card").count() == 0:
                    war_btn = page.locator("button:has-text('WAR')").first
                    war_btn.wait_for(state="visible", timeout=10000)
                    war_btn.click()

                card = page.locator(card_selector)
                card.wait_for(state="visible", timeout=15000)

                # Verrouille que le bon joueur ET la bonne slide (01/03, 02/03, 03/03) sont rendus
                expected_marker = SLIDE_MARKERS[slide]
                page.wait_for_function(
                    """({ sel, lastName, marker }) => {
                        const root = document.querySelector(sel);
                        if (!root) return false;
                        const nameEl = root.querySelector('.tv2-name');
                        const footEl = root.querySelector('.tv2-footer');
                        if (!nameEl || !footEl) return false;
                        return (
                            nameEl.textContent.toLowerCase().includes(lastName.toLowerCase()) &&
                            (footEl.dataset.slideLabel || footEl.textContent || '').includes(marker)
                        );
                    }""",
                    arg={"sel": card_selector, "lastName": last_name, "marker": expected_marker},
                    timeout=15000,
                )

                # Attendre polices Lexend + portraits/logos charges
                page.evaluate(
                    """async (sel) => {
                        if (document.fonts && document.fonts.ready) {
                            await document.fonts.ready;
                        }
                        const imgs = Array.from(document.querySelectorAll(`${sel} img`));
                        await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
                            img.addEventListener('load', res, { once: true });
                            img.addEventListener('error', res, { once: true });
                        })));
                    }""",
                    card_selector,
                )
                page.wait_for_timeout(150)

                out_file = player_dir / SLIDE_FILENAMES[slide]
                card.screenshot(path=str(out_file))
                exported_count += 1
                print(f"    -> {(out_file.resolve().relative_to(ROOT_DIR.resolve()) if out_file.resolve().is_relative_to(ROOT_DIR.resolve()) else out_file.resolve())}")

        browser.close()

    print(f"\n[EXPORT OK] {exported_count} PNG @2x générés dans {out_root / season / ratio_tag}")
    return exported_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Export batch Playwright des triptyques Hockey Index Pro V2.2")
    parser.add_argument("--season", default=SEASON_ID)
    parser.add_argument("--url", default="http://localhost:5173", help="URL du serveur Vite actif (npm run dev)")
    parser.add_argument("--ratio", choices=("4:5", "4:3"), default="4:5")
    parser.add_argument("--slides", default="overview,role_dna,full_log", help="Liste séparée par virgules")
    parser.add_argument("--player", action="append", default=[], help='Nom exact du joueur (répétable, ex: --player "Connor McDavid")')
    parser.add_argument("--team", default=None, help="Code équipe 3 lettres (ex: BOS, EDM, MIN)")
    parser.add_argument("--cohort", choices=("C", "W", "D", "G"), default=None)
    parser.add_argument("--top", type=int, default=None, help="Limiter au Top N par OVR")
    parser.add_argument("--out", default=str(EXPORTS_DIR))
    args = parser.parse_args()

    artifact_path = DATA_LAKE_DIR / args.season / "player_cards_v2.json"
    if not artifact_path.exists():
        raise FileNotFoundError(f"Artefact introuvable : {artifact_path}. Lance d'abord python -m hockey_index.main --publish")

    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    slides = [s.strip() for s in args.slides.split(",") if s.strip() in SLIDE_ORDER]
    if not slides:
        raise ValueError(f"Slides invalides : {args.slides}. Valeurs acceptées : {', '.join(SLIDE_ORDER)}")

    targets = _select_players(
        artifact["players"],
        player_names=args.player,
        team=args.team,
        cohort=args.cohort,
        top_n=args.top,
    )
    export_batch(
        season=args.season,
        base_url=args.url,
        ratio=args.ratio,
        slides=slides,
        targets=targets,
        out_root=Path(args.out),
    )


if __name__ == "__main__":
    main()