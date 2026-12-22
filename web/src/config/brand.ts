export interface BrandConfig {
  readonly author: string;
  readonly projectName: string;
  readonly subtitle: string;
  readonly engineVersion: string;
  readonly studioTitle: string;
  readonly cardSignature: string;
  readonly pageTitle: string;
  viewTitle(section: string): string;
}

export const BRAND: BrandConfig = {
  author: "Florian Azcon",
  projectName: "",
  subtitle: "NHL & Bruins Analytics",
  engineVersion: "V4.0",
  get studioTitle(): string {
    return this.projectName ? this.projectName.toUpperCase() : this.author.toUpperCase();
  },
  get cardSignature(): string {
    return this.projectName ? `${this.author} · ${this.projectName}` : this.author;
  },
  get pageTitle(): string {
    return this.projectName
      ? `${this.projectName} — ${this.author}`
      : `${this.author} — ${this.subtitle}`;
  },
  viewTitle(section: string): string {
    const base = this.projectName ? `${this.projectName} · ${this.author}` : this.author;
    return `${section} — ${base}`;
  },
};
