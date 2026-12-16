import { useEffect, useState } from "react"
import { apiGet } from "../lib/api"
import { formatPrice, type GamePrices } from "../lib/prices"
import type { Game } from "../types"

const day = (seconds: number) => new Date(seconds * 1000).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })

/** Onde comprar: todas as lojas com preço atual, da mais barata à mais cara. Sem consulta recente, só a Steam. */
export function StorePrices({ game }: { game: Game }) {
  const [state, setState] = useState<{ id: string; prices: GamePrices | null } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    apiGet<GamePrices>(`/games/${encodeURIComponent(game.id)}/prices`, controller.signal)
      .then((prices) => { if (!controller.signal.aborted) setState({ id: game.id, prices }) })
      .catch(() => { if (!controller.signal.aborted) setState({ id: game.id, prices: null }) })
    return () => controller.abort()
  }, [game.id])
  const prices = state?.id === game.id ? state.prices : null
  const steam = (
    <a className="btn" href={game.store_url} target="_blank" rel="noreferrer">
      Abrir na Steam <span aria-hidden="true">↗</span>
    </a>
  )
  if (!prices?.offers?.length) {
    return (
      <>
        {game.price_text && (
          <p className="hint">{game.price_text} na Steam{game.source && <> em {new Date(game.source.collected_at).toLocaleDateString("pt-BR")}</>}</p>
        )}
        {steam}
      </>
    )
  }
  return (
    <section className="store-prices" aria-labelledby="store-prices-title">
      <h2 id="store-prices-title">Onde comprar</h2>
      <ul>
        {prices.offers.map((offer, index) => (
          <li key={offer.store} className={index === 0 && prices.offers.length > 1 ? "best" : undefined}>
            <a href={offer.url} target="_blank" rel="noreferrer">
              <span className="store-name">{offer.store} <span aria-hidden="true">↗</span></span>
              <span className="store-price">
                {offer.cut > 0 && (
                  <>
                    <b className="cut">−{offer.cut}%</b>
                    <span className="sr-only">de </span><s>{formatPrice(offer.regular)}</s><span className="sr-only"> por </span>
                  </>
                )}
                <strong>{formatPrice(offer.price)}</strong>
              </span>
            </a>
            {offer.expires_at && <small>promoção até {day(offer.expires_at)}</small>}
          </li>
        ))}
      </ul>
      <p className="hint">
        {prices.lowest_ever !== null && <>Menor preço já visto: {formatPrice(prices.lowest_ever)}. </>}
        Preços do <a href={prices.source.url} target="_blank" rel="noreferrer">{prices.source.name}</a>
        {prices.checked_at !== null && <>, consultados em {day(prices.checked_at)}</>}. Vale o preço que a loja mostrar.
      </p>
      {!prices.offers.some((offer) => offer.store === "Steam") && steam}
    </section>
  )
}
