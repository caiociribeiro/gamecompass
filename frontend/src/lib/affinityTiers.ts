/**
 * Duas faixas de afinidade na lista de sugestões. É só apresentação: o corte do motor (28%) e as notas não mudam.
 *
 * O corte sozinho seleciona pouco: em perfis simulados sobre o catálogo de 120 jogos, a lista mediana tinha 67.
 * Entre 28% e 44%, 79% dos jogos não tinham nenhum gênero ou nenhuma temática do perfil. Com 50%, a mediana cai para 29.
 */
export const STRONG_AFFINITY = 50
/** Com menos que isso na faixa de cima, a de baixo já vem aberta. */
export const ENOUGH_STRONG = 6

export function splitByAffinity<T extends { affinity: number }>(list: T[]): { strong: T[]; weak: T[] } {
  return {
    strong: list.filter((match) => match.affinity >= STRONG_AFFINITY),
    weak: list.filter((match) => match.affinity < STRONG_AFFINITY),
  }
}

/** A escolha da pessoa vale mais; sem ela, abre quando há poucas sugestões fortes ou um filtro ativo. */
export function weakTierOpen(choice: string | null, strongCount: number, filtering: boolean) {
  if (choice === "1") return true
  if (choice === "0") return false
  return filtering || strongCount < ENOUGH_STRONG
}
