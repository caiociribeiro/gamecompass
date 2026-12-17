export type AgeRating = "L" | "6" | "10" | "12" | "14" | "16" | "18"

/** Classificação indicativa por extenso. Sem o dado da Steam, diz que não foi informada, em vez de supor. */
export function ageText(rating: AgeRating | null | undefined) {
  return `Classificação indicativa: ${!rating ? "não informada" : rating === "L" ? "livre" : `${rating} anos`}`
}

/** Selo visual; fica em áreas escondidas do leitor de tela, então o texto vai junto, fora dele (ageText). */
export function AgeSeal({ rating }: { rating: AgeRating | null }) {
  return <b className={`age-seal age-${rating ?? "none"}`} aria-hidden="true">{rating ?? "?"}</b>
}
