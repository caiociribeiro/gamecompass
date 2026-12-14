// Espaço em disco pedido pela Steam, lido do texto do requisito. Só para mostrar: o GameCompass não pergunta nem
// compara o espaço livre, que muda toda hora e é fácil de liberar (decisão da pendência 11).
const LINE = /^\s*(?:Espaço (?:no|em) disco|Armazenamento|Hard (?:Drive|Disk(?: Space)?)|Storage)\s*:\s*(.+)$/im
const AMOUNT = /(\d+(?:[.,]\d+)?)\s*(?:SSD\s*)?(GB|MB|TB)/i

export function diskSpace(text: string | null | undefined): string | null {
  const line = text ? LINE.exec(text) : null
  const amount = line ? AMOUNT.exec(line[1]) : null
  if (!amount) return null
  return `${amount[1].replace(".", ",")} ${amount[2].toUpperCase()}`
}
