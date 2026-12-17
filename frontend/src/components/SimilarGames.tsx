import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { apiError, apiGet } from "../lib/api"
import type { Reaction, SimilarGame } from "../types"
import { ageText } from "./AgeSeal"
import { Cover } from "./GameCard"

/** Lista de navegação: jogos do catálogo com gêneros, temáticas ou estúdio em comum. Não mexe na afinidade. */
export function SimilarGames({ appid, returnTo, reactions }: {
  appid: string
  returnTo: string
  reactions: Record<string, Reaction | null>
}) {
  const [state, setState] = useState<{ appid: string; items: SimilarGame[]; error: string | null } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    apiGet<{ items: SimilarGame[] }>(`/games/${encodeURIComponent(appid)}/similar`, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ appid, items: data.items, error: null }) })
      .catch((error) => { if (!controller.signal.aborted) setState({ appid, items: [], error: apiError(error) }) })
    return () => controller.abort()
  }, [appid])
  if (!state || state.appid !== appid) return null
  if (state.error) return <p className="hint similar-error">Não foi possível carregar jogos parecidos: {state.error}</p>
  // Um "não curti" desta sessão some na hora; os antigos a API já filtra.
  const items = state.items.filter((item) => reactions[item.id] !== "disliked")
  if (!items.length) return null
  return (
    <section className="similar" aria-labelledby="similar-title">
      <h2 id="similar-title">Jogos parecidos</h2>
      <p className="hint">Do catálogo, pelos gêneros, temáticas e estúdio em comum. Não depende do seu computador.</p>
      <ul className="similar-grid">
        {items.map((item) => {
          const shared = [...item.shared_genres, ...item.shared_themes]
          return (
            <li key={item.id}>
              <Link className="similar-card" to={`/app/jogos/${item.id}`} state={{ returnTo }}
                onClick={() => window.scrollTo?.({ top: 0 })}>
                <Cover game={item} />
                <span className="similar-body">
                  <strong>{item.title}</strong>
                  <span className="sr-only">{ageText(item.age_rating)}</span>
                  <small>
                    Em comum: {shared.join(", ")}
                    {item.same_developer && <> · mesmo estúdio</>}
                  </small>
                </span>
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
