export const GENRES = [
  "Ação",
  "Aventura",
  "RPG",
  "Estratégia",
  "Simulação",
  "Indie",
  "Plataforma",
  "Roguelike",
  "Tiro",
  "Puzzle",
  "Casual",
  "Corrida",
  "Esportes",
  "Multijogador Massivo",
] as const

/** Nomes usados até 16/12/2026 (português de Portugal). Nas contas, a conversão é feita por scripts/seed_catalog.py. */
const GENRE_RENAMES = new Map([
  ["Corridas", "Corrida"],
  ["Desporto", "Esportes"],
  ["Multijogador Massivo Online (MMO)", "Multijogador Massivo"],
])
export const currentGenres = (genres: string[]) => [...new Set(genres.map((name) => GENRE_RENAMES.get(name) ?? name))]

export const THEMES = [
  "Exploração",
  "Narrativa",
  "Cooperativo",
  "Competitivo",
  "Mundo aberto",
  "Gestão",
  "Terror",
  "Ficção científica",
  "Fantasia",
  "Relaxante",
] as const
