import { toBlob } from "html-to-image";

const TRANSPARENT_PX =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=";

export function proxyNhlAsset(url: string): string {
  if (import.meta.env.DEV && url.startsWith("https://assets.nhle.com/")) {
    return url.replace("https://assets.nhle.com", "/nhl-assets");
  }
  return url;
}

async function renderCardBlob(elementId = "export-card"): Promise<Blob> {
  const node = document.getElementById(elementId);
  if (!node) {
    throw new Error(`Element #${elementId} introuvable.`);
  }
  if (document.fonts?.ready) {
    await document.fonts.ready;
  }
  const blob = await toBlob(node, {
    pixelRatio: 2,
    backgroundColor: "#F4F6F8",
    cacheBust: true,
    imagePlaceholder: TRANSPARENT_PX,
  });
  if (!blob) {
    throw new Error("Echec de generation de l'image PNG.");
  }
  return blob;
}

export async function copyCardToClipboard(elementId = "export-card"): Promise<void> {
  const blob = await renderCardBlob(elementId);
  if (!navigator.clipboard || typeof ClipboardItem === "undefined") {
    throw new Error("Presse-papiers image non supporte par ce navigateur.");
  }
  await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
}

export async function downloadCardPng(filename: string, elementId = "export-card"): Promise<void> {
  const blob = await renderCardBlob(elementId);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}