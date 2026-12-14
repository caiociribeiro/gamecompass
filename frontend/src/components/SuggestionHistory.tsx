import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { apiDelete, apiError, apiGet } from "../lib/api"
import type { SuggestionRun } from "../types"

const SHOWN = 5
const dateTime = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" })
const games = (run: SuggestionRun) => [...run.items, ...run.pending]
const titleOf = (game: { id: string; title: string | null }) => game.title ?? `Jogo ${game.id} (fora do catálogo)`

/** O que entrou e o que saiu da lista em relação ao cálculo anterior (o mais antigo vem depois na lista). */
export function changes(run: SuggestionRun, previous: SuggestionRun | undefined) {
  if (!previous) return null
  const before = new Set(games(previous).map((game) => game.id))
  const now = new Set(games(run).map((game) => game.id))
  return {
    entered: games(run).filter((game) => !before.has(game.id)),
    left: games(previous).filter((game) => !now.has(game.id)),
  }
}

/** O que mudou no perfil entre dois cálculos, em palavras. */
export function profileChanges(run: SuggestionRun, previous: SuggestionRun | undefined): string[] {
  if (!previous) return []
  const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)
  const out: string[] = []
  if (!same(run.genres, previous.genres) || !same(run.themes, previous.themes)) out.push("gêneros ou temáticas")
  if (!same(run.anchors.map((a) => a.id), previous.anchors.map((a) => a.id))) out.push("jogos âncora")
  if (!same(run.hardware, previous.hardware)) out.push("computador")
  return out
}

/** Histórico de sugestões da conta: cada cálculo com resultado diferente, do mais recente ao mais antigo. */
export function SuggestionHistory() {
  const [runs, setRuns] = useState<SuggestionRun[] | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [confirm, setConfirm] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    apiGet<{ items: SuggestionRun[] }>("/me/suggestions", controller.signal)
      .then((data) => { if (!controller.signal.aborted) setRuns(data.items) })
      .catch((error) => { if (!controller.signal.aborted) setNote(apiError(error)) })
    return () => controller.abort()
  }, [])
  return (
    <section className="panel account-panel" aria-labelledby="suggestion-history-title">
      <h2 id="suggestion-history-title">Histórico de sugestões</h2>
      <p>
        Cada vez que as sugestões mudam, guardamos o resultado e o perfil usado. Calcular de novo sem mudar nada não
        cria uma entrada nova. Ficam os 20 resultados mais recentes.
      </p>
      {runs === null && !note && <p className="hint" role="status">Carregando o histórico de sugestões…</p>}
      {runs !== null && runs.length === 0 && <p className="hint">Nenhuma sugestão calculada ainda com esta conta.</p>}
      {runs !== null && runs.length > 0 && (
        <ol className="plain-list suggestion-runs">
          {runs.map((run, index) => {
            const diff = changes(run, runs[index + 1])
            const changed = profileChanges(run, runs[index + 1])
            const list = games(run)
            return (
              <li key={run.id}>
                <p className="run-when">
                  <b>{dateTime(run.createdAt)}</b>
                  {run.lastSeenAt > run.createdAt && <span className="hint"> · visto de novo em {dateTime(run.lastSeenAt)}</span>}
                </p>
                <p className="hint">
                  {[...run.genres, ...run.themes].join(", ") || "Sem gêneros"} · {list.length} {list.length === 1 ? "jogo sugerido" : "jogos sugeridos"}
                  {run.excludedCount > 0 && ` · ${run.excludedCount} com restrições`}
                  {changed.length > 0 && ` · mudou: ${changed.join(", ")}`}
                </p>
                {diff && (diff.entered.length > 0 || diff.left.length > 0) && (
                  <p className="run-diff">
                    {diff.entered.length > 0 && <span className="run-in">Entraram: {diff.entered.map(titleOf).join(", ")}.</span>}{" "}
                    {diff.left.length > 0 && <span className="run-out">Saíram: {diff.left.map(titleOf).join(", ")}.</span>}
                  </p>
                )}
                {list.length > 0 && (
                  <details>
                    <summary>Ver {list.length > SHOWN ? `os ${list.length} jogos` : "os jogos"}</summary>
                    <ul className="run-games">
                      {list.map((game) => (
                        <li key={game.id}>
                          {game.title ? <Link to={`/app/jogos/${encodeURIComponent(game.id)}`}>{game.title}</Link> : titleOf(game)}
                          <span className="hint"> {game.affinity}%</span>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </li>
            )
          })}
        </ol>
      )}
      {note && <p className="hint" role="status">{note}</p>}
      {runs !== null && runs.length > 0 && (confirm ? (
        <div className="row confirm-box">
          <p className="form-error">Apagar todo o histórico de sugestões? Isso não pode ser desfeito.</p>
          <button type="button" className="btn danger" onClick={() => {
            apiDelete<{ removed: number }>("/me/suggestions")
              .then((result) => { setRuns([]); setNote(`Histórico de sugestões apagado (${result.removed} ${result.removed === 1 ? "resultado" : "resultados"}).`) })
              .catch((error) => setNote(apiError(error)))
              .finally(() => setConfirm(false))
          }}>Confirmar</button>
          <button type="button" className="btn ghost" onClick={() => setConfirm(false)}>Cancelar</button>
        </div>
      ) : (
        <button type="button" className="btn ghost" onClick={() => setConfirm(true)}>Limpar histórico de sugestões</button>
      ))}
    </section>
  )
}
