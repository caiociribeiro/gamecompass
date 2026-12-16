import { useEffect, useState } from "react"
import type { Game } from "../types"
import { apiGet } from "./api.ts"

/** Oferta mais barata de um jogo entre as lojas consultadas (GET /api/prices). */
export type BestOffer = { store: string; price: number; regular: number; cut: number; stores: number }
export type StoreOffer = { store: string; price: number; regular: number; cut: number; url: string; expires_at: number | null }
export type GamePrices = { offers: StoreOffer[]; lowest_ever: number | null; checked_at: number | null; source: { name: string; url: string } }
export type PriceMap = Record<string, BestOffer>

const FRESH_MS = 10 * 60 * 1000
let cache: { at: number; request: Promise<PriceMap> } | null = null

/** Uma consulta serve todas as telas por dez minutos; os preços só mudam a cada 12 horas. */
function loadPrices(): Promise<PriceMap> {
  if (!cache || Date.now() - cache.at > FRESH_MS) {
    const request = apiGet<{ items: PriceMap }>("/prices").then((data) => data.items)
    cache = { at: Date.now(), request }
    request.catch(() => { cache = null })
  }
  return cache.request
}

/** Menores preços por jogo. Vazio enquanto carrega ou se falhar: preço é um extra e não atrapalha as sugestões. */
export function usePrices(): PriceMap {
  const [prices, setPrices] = useState<PriceMap>({})
  useEffect(() => {
    let active = true
    loadPrices().then((items) => { if (active) setPrices(items) }).catch(() => undefined)
    return () => { active = false }
  }, [])
  return prices
}

const currency = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
export const formatPrice = (value: number) => value === 0 ? "Gratuito" : currency.format(value)

/** O jogo com o menor preço atual, para os filtros e a ordenação. Sem oferta, vale o preço da Steam do catálogo. */
export function withBestPrice<T extends Pick<Game, "id" | "price">>(game: T, prices: PriceMap): T {
  const offer = prices[game.id]
  return offer ? { ...game, price: offer.price } : game
}
