// Apresentação e preenchimento do formulário. O cálculo é feito pela FastAPI.
import type { Game, GameMatch, HardwareCatalog, HardwareProfile, UserProfile } from "../types"

type LabelInput = Pick<GameMatch, "compatibility" | "meets" | "estimated"> & { assessments?: GameMatch["assessments"] }

/**
 * Mínimos atendidos e recomendados publicados, mas ainda sem comparação (por exemplo, "GTX 1060" sem a memória).
 * Não quer dizer que o computador fique abaixo dos recomendados: só que a comparação não foi feita.
 */
export function recommendedPending(match: LabelInput) {
  return match.meets === "minimum" && match.assessments?.recommended.available === true &&
    match.assessments.recommended.compatibility === "needs_review"
}

export function compatibilityLabel(match: LabelInput): string {
  const label = match.meets === "recommended" ? "Atende aos recomendados"
    : match.meets === "minimum" ? (recommendedPending(match) ? "Atende aos mínimos; recomendados a conferir" : "Atende aos mínimos")
      : match.compatibility === "incompatible" ? "Não atende aos mínimos" : "Validação dos mínimos pendente"
  return match.estimated && match.compatibility !== "needs_review" ? `${label} (estimativa)` : label
}

export type CompatibilityBadge = { label: string; tone: "ok" | "min" | "pending" }

/** Selo da capa. Recomendados ainda sem comparação não levam o selo "MÍNIMO", que sugere um computador no limite. */
export function compatibilityBadge(match: LabelInput): CompatibilityBadge {
  if (match.meets === "recommended") return { label: "RECOMENDADO", tone: "ok" }
  if (match.meets === "minimum") return recommendedPending(match) ? { label: "REC. A CONFERIR", tone: "min" } : { label: "MÍNIMO", tone: "min" }
  return { label: "PENDENTE", tone: "pending" }
}

export function anchorsOf(user: UserProfile, games: Game[]) {
  return [...new Set(user.anchorIds)].map((id) => games.find((game) => game.id === id))
    .filter((game): game is Game => Boolean(game))
}

export function hardwareProfileReady(profile: HardwareProfile | null, hardware: HardwareCatalog) {
  return Boolean(profile && Number.isFinite(profile.ramGb) && profile.ramGb > 0 &&
    ["Windows", "Linux", "macOS"].includes(profile.os) &&
    (profile.os !== "Windows" || profile.windowsVersion === "10" || profile.windowsVersion === "11") &&
    hardware.CPU.some((part) => part.id === profile.cpuId) && hardware.GPU.some((part) => part.id === profile.gpuId))
}

export function profileReady(user: UserProfile, games: Game[], hardware: HardwareCatalog) {
  return user.genres.length > 0 && user.themes.length > 0 && anchorsOf(user, games).length === 3 &&
    hardwareProfileReady(user.hardware, hardware)
}
