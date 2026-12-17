import type { AgeRating } from "./components/AgeSeal"
import type { OPERATING_SYSTEMS, WINDOWS_VERSIONS } from "./data/hardware"

export type OperatingSystem = (typeof OPERATING_SYSTEMS)[number]
export type WindowsVersion = (typeof WINDOWS_VERSIONS)[number]
export type HardwareAlternative = {
  status: "matched" | "not_found"
  component_type: "CPU" | "GPU"
  name: string | null
  performance_score: number | null
  score_version: string | null
  score_status: "classified" | "pending" | "not_found"
}
export type RequirementsBlock = {
  requirements_kind?: "hardware" | "notes_only"
  text: string
  os_text: string | null
  status: "resolved" | "needs_review"
  requirements: { ram_gb: number | null; cpu_score: number | null; gpu_score: number | null }
  issues: string[]
  score_version: string
  curation?: {
    component_type: "CPU" | "GPU"
    method: "manual_reference"
    original_query: string
    reference_models: string[]
    source_url: string
    notes: string
  }[]
  hardware?: Partial<Record<"CPU" | "GPU", {
    query?: string
    alternatives: HardwareAlternative[]
  } | null>>
}
export type Game = {
  id: string
  title: string
  developer: string
  year: number | null
  genres: string[]
  genre_source?: { steam: string[]; editorial: string[]; method: string; notes?: string }
  themes: string[]
  themes_status: "pending" | "classified"
  summary: string
  image_url: string | null
  /** Classificação indicativa brasileira informada pela Steam; null quando ela não informou. */
  age_rating?: AgeRating | null
  store_url: string
  /** Preço em reais na coleta da Steam (0 = gratuito); null quando a loja não informou. */
  price?: number | null
  price_text: string | null
  /** Requisitos por sistema. As listas não trazem: a ficha busca em GET /games/{id}. */
  platforms?: Record<
    OperatingSystem,
    {
      native_support: boolean | null
      minimum: RequirementsBlock | null
      recommended: RequirementsBlock | null
    }
  >
  /** Origem da coleta na Steam; também só vem na ficha. */
  source?: { source_url: string; collected_at: string; response_sha256: string }
}
export type Part = {
  id: string
  name: string
  vendor: string
  performance_score: number | null
  score_version: string
}
export type HardwareCatalog = { CPU: Part[]; GPU: Part[]; score_version: string; source: "neo4j" }
export type GameSearchResult = { id: string; title: string; image_url?: string | null; age_rating?: AgeRating | null }
export type HardwareProfile = {
  cpuId: string
  gpuId: string
  ramGb: number
  os: OperatingSystem
  windowsVersion?: WindowsVersion
}
export type AvatarId = "robo" | "gato" | "fantasma" | "cavaleiro" | "mago" | "alien" | "slime" | "caveira"
export type UserProfile = {
  id: string
  name: string
  genres: string[]
  themes: string[]
  anchorIds: string[]
  hardware: HardwareProfile | null
  /** Personagem escolhido na Conta; null ou ausente usa o avatar padrão. */
  avatar?: AvatarId | null
  /** Só existe em perfis antigos do navegador; a API não usa este campo. */
  catalogVersion?: "steam-v1" | "steam-v2"
}
export type RequirementLevel = "minimum" | "recommended"
export type HardwareSuggestion = {
  name: string
  partId?: string
  detail: string
  alternatives?: { name: string; partId?: string; detail: string }[]
}
export type Check = {
  label: string
  ok: boolean | null
  detail: string
  suggestion?: HardwareSuggestion
  estimated?: boolean
}
export type Compatibility = "compatible" | "incompatible" | "needs_review"
export type HardwareAssessment = {
  available: boolean
  checks: Check[]
  compatibility: Compatibility
}
export type Reaction = "liked" | "disliked"
export type Interaction = {
  gameId: string
  title: string | null
  reaction: Reaction | null
  views: number
  reactedAt: number | null
  firstViewedAt: number | null
  lastViewedAt: number | null
  /** Quando entrou na lista quero jogar; null quando não está nela. */
  wishlistedAt?: number | null
}
/** Um retrato do histórico de sugestões: o perfil usado e os jogos sugeridos naquele cálculo. */
export type SuggestionRun = {
  id: string
  createdAt: number
  lastSeenAt: number
  engineVersion: string | null
  genres: string[]
  themes: string[]
  anchors: { id: string; title: string | null }[]
  hardware: HardwareProfile | null
  items: { id: string; title: string | null; affinity: number }[]
  pending: { id: string; title: string | null; affinity: number }[]
  excludedCount: number
}
export type InteractionSummary = { authenticated: boolean; likedAnchors: string[]; hidden: string[] }
export type GameMatch = {
  game: Game
  reaction?: Reaction | null
  affinity: number
  /** rules_v2: quanto as reações mudaram a afinidade (base é o rules_v1) e por causa de quais gêneros ou temáticas. */
  learning?: { base: number; shift: number; facets: string[] }
  reasons: string[]
  anchorMatches?: { id: string; title: string; similarity: number; genres: string[]; themes: string[] }[]
  preferredGenres?: string[]
  checks: Check[]
  compatible: boolean
  compatibility: Compatibility
  meets: RequirementLevel | null
  estimated?: boolean
  assessments: Record<RequirementLevel, HardwareAssessment>
  anchor: boolean
}
export type ProfileStep = { id: string; label: string; hint: string; done: boolean; to: string }

export type RecommendationGroups = { items: GameMatch[]; pending: GameMatch[]; excluded: GameMatch[] }
export type CalculationMetadata = {
  engine_version: string
  minimum_affinity: number
  score_version: string
  hardware_sha256: string | null
  curation_sha256: string | null
}
/** Troca de uma peça só e os jogos (que combinam, mas não rodam) que ela libera. Calculada fora do rules_v1. */
export type UpgradeStep = {
  level: number
  count: number
  models: { name: string; partId: string | null }[]
  games: { id: string; title: string }[]
}
export type UpgradeOption = { kind: "CPU" | "GPU" | "RAM"; label: string; count: number; steps: UpgradeStep[] }

/** Uma das dimensões da afinidade (gêneros, âncoras, estúdio, temáticas) e quanto ela somou. */
export type AffinityPart = { id: string; label: string; weight: number; value: number; points: number; detail: string }
/** Candidatos abaixo do corte de afinidade, do mais próximo ao mais distante. Calculado fora do rules_v1. */
export type BelowCut = {
  total: number
  minimum_affinity: number
  items: {
    game: Pick<Game, "id" | "title" | "image_url" | "developer" | "year" | "genres" | "themes" | "price_text">
    affinity: number
    missing: number
    reasons: string[]
    breakdown: AffinityPart[]
  }[]
}

export type RecommendationResult = RecommendationGroups & {
  upgrades?: UpgradeOption[]
  below?: BelowCut
  anchors: Game[]
  issues: { appid: string; message: string }[]
  source: string
  calculation: CalculationMetadata
  interactions?: InteractionSummary
}
export type ComparisonResult = {
  match: GameMatch
  issues: { appid: string; message: string }[]
  calculation: CalculationMetadata
  interactions?: InteractionSummary
}

/** Jogo do catálogo parecido com o da ficha (gêneros, temáticas e estúdio em comum). */
export type SimilarGame = {
  id: string
  title: string
  image_url: string | null
  age_rating?: AgeRating | null
  developer: string | null
  year: number | null
  shared_genres: string[]
  shared_themes: string[]
  same_developer: boolean
}
