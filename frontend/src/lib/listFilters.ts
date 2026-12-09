import { fold } from "./text.ts"

/** Filtros extras e ordenação da lista de sugestões. Ficam na URL, como o filtro por nome. */
export type ListOptions = {
  price: "any" | "free" | "50" | "100"
  year: "any" | "2020" | "2015" | "old"
  mode: "any" | "Cooperativo" | "Competitivo"
  sort: "affinity" | "recent" | "price" | "title"
}

export const PRICE_OPTIONS: [ListOptions["price"], string][] = [
  ["any", "Qualquer preço"], ["free", "Gratuitos"], ["50", "Até R$ 50"], ["100", "Até R$ 100"],
]
export const YEAR_OPTIONS: [ListOptions["year"], string][] = [
  ["any", "Qualquer ano"], ["2020", "De 2020 em diante"], ["2015", "De 2015 em diante"], ["old", "Antes de 2015"],
]
export const MODE_OPTIONS: [ListOptions["mode"], string][] = [
  ["any", "Qualquer modo"], ["Cooperativo", "Cooperativo"], ["Competitivo", "Competitivo"],
]
export const SORT_OPTIONS: [ListOptions["sort"], string][] = [
  ["affinity", "Maior afinidade"], ["recent", "Mais recentes"], ["price", "Menor preço"], ["title", "Nome (A–Z)"],
]

/** Nome de cada opção na URL. */
export const LIST_PARAMS = { price: "preco", year: "ano", mode: "modo", sort: "ordem" } as const
export const DEFAULT_OPTIONS: ListOptions = { price: "any", year: "any", mode: "any", sort: "affinity" }

const ALLOWED = { price: PRICE_OPTIONS, year: YEAR_OPTIONS, mode: MODE_OPTIONS, sort: SORT_OPTIONS }

export function readListOptions(params: URLSearchParams): ListOptions {
  const read = <K extends keyof ListOptions>(key: K): ListOptions[K] => {
    const value = params.get(LIST_PARAMS[key])
    return (ALLOWED[key] as [string, string][]).some(([option]) => option === value) ? value as ListOptions[K] : DEFAULT_OPTIONS[key]
  }
  return { price: read("price"), year: read("year"), mode: read("mode"), sort: read("sort") }
}

type Listed = { price?: number | null; year: number | null; themes: string[]; title: string }

/** Jogo sem preço ou sem ano não entra quando o filtro correspondente está ativo: não dá para afirmar que atende. */
export function matchesOptions(game: Listed, options: ListOptions) {
  const price = typeof game.price === "number" ? game.price : null
  if (options.price === "free" && price !== 0) return false
  if ((options.price === "50" || options.price === "100") && (price === null || price > Number(options.price))) return false
  if (options.year !== "any") {
    if (game.year === null) return false
    if (options.year === "old" ? game.year >= 2015 : game.year < Number(options.year)) return false
  }
  return options.mode === "any" || game.themes.includes(options.mode)
}

/** Ordena uma cópia; empates (e "Maior afinidade") mantêm a ordem da API. Valores ausentes vão para o fim. */
export function sortByOption<T>(list: T[], sort: ListOptions["sort"], game: (item: T) => Listed): T[] {
  if (sort === "affinity") return [...list]
  const indexed = list.map((item, index) => ({ item, index, game: game(item) }))
  const missingLast = (a: number | null, b: number | null) => (a === null ? 1 : 0) - (b === null ? 1 : 0)
  indexed.sort((a, b) => {
    if (sort === "recent") return missingLast(a.game.year, b.game.year) || (b.game.year ?? 0) - (a.game.year ?? 0) || a.index - b.index
    if (sort === "price") {
      const pa = typeof a.game.price === "number" ? a.game.price : null
      const pb = typeof b.game.price === "number" ? b.game.price : null
      return missingLast(pa, pb) || (pa ?? 0) - (pb ?? 0) || a.index - b.index
    }
    return fold(a.game.title).localeCompare(fold(b.game.title), "pt-BR") || a.index - b.index
  })
  return indexed.map(({ item }) => item)
}

export function activeOptions(options: ListOptions) {
  return (Object.keys(DEFAULT_OPTIONS) as (keyof ListOptions)[]).filter((key) => key !== "sort" && options[key] !== DEFAULT_OPTIONS[key]).length
}
