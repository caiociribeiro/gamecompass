import { Link, useLocation } from "react-router-dom"
import type { UpgradeOption, UpgradeStep } from "../types"

const plural = (count: number) => `${count} ${count === 1 ? "jogo" : "jogos"}`

function models(step: UpgradeStep) {
  const [first, ...others] = step.models.map((model) => model.name)
  return others.length ? `${first} (ou ${others.join(", ")})` : first
}

/** "Melhor troca para o seu computador": quantos jogos que combinam passam a rodar trocando uma peça só. */
export function UpgradePanel({ options, excluded }: { options: UpgradeOption[]; excluded: number }) {
  const location = useLocation()
  if (!options.length) return null
  return (
    <section className="upgrade-panel" aria-labelledby="upgrade-title">
      <h2 id="upgrade-title">Melhor troca para o seu computador</h2>
      <p className="hint">
        Entre os {plural(excluded)} que combinam com você mas não rodam, trocar uma peça só faz estes passarem a rodar:
      </p>
      <ul className="upgrade-options">
        {options.map((option, index) => (
          <li key={option.kind} className={index === 0 ? "best" : undefined}>
            <h3>
              {index === 0 && <span className="upgrade-best">MELHOR TROCA</span>}
              {option.label}: +{plural(option.count)}
            </h3>
            {option.steps.map((step) => (
              <details key={step.level}>
                <summary>
                  {option.kind === "RAM" ? models(step) : `${models(step)} ou melhor`}: +{plural(step.count)}
                </summary>
                <ul className="upgrade-games">
                  {step.games.map((game) => (
                    <li key={game.id}>
                      <Link to={`/app/jogos/${game.id}`} state={{ returnTo: location.pathname + location.search, returnKey: location.key }}>
                        {game.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </li>
        ))}
      </ul>
      <p className="hint">
        Cada modelo é o de menor desempenho do catálogo que já basta, um por fabricante, sem considerar preço.
        Confira soquete, placa-mãe, fonte e espaço físico antes de trocar.
      </p>
    </section>
  )
}
