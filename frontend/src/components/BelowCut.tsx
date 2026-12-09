import { Link, useLocation } from "react-router-dom"
import type { BelowCut as BelowCutData } from "../types"

const points = (value: number) => value.toLocaleString("pt-BR", { maximumFractionDigits: 1, minimumFractionDigits: 0 })

/** Jogos que não chegaram ao corte de afinidade, com o quanto cada dimensão somou. */
export function BelowCut({ below, hidden }: { below: BelowCutData; hidden: (id: string) => boolean }) {
  const location = useLocation()
  const items = below.items.filter((item) => !hidden(item.game.id))
  if (!items.length) return null
  return (
    <details className="below-cut">
      <summary>Por que outros jogos ficaram de fora ({below.total} abaixo de {below.minimum_affinity}% de afinidade)</summary>
      <p className="hint">
        Uma sugestão precisa de pelo menos {below.minimum_affinity}% de afinidade. Estes são os {items.length} que chegaram
        mais perto. A nota soma o que o jogo tem em comum com as suas escolhas, pelos pesos de cada parte; partes sem dados
        no jogo ficam fora da conta.
      </p>
      <ol className="below-list">
        {items.map((item) => (
          <li key={item.game.id}>
            <div className="below-head">
              <Link to={`/app/jogos/${item.game.id}`} state={{ returnTo: location.pathname + location.search, returnKey: location.key }}>
                {item.game.title}
              </Link>
              <span>{item.affinity}% · faltaram {item.missing} {item.missing === 1 ? "ponto" : "pontos"}</span>
            </div>
            <ul className="below-parts">
              {item.breakdown.map((part) => (
                <li key={part.id} className={part.value === 0 ? "zero" : undefined}>
                  <span>{part.label} <small>(peso {part.weight})</small></span>
                  <span>{part.detail}</span>
                  <strong>+{points(part.points)}</strong>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </details>
  )
}
