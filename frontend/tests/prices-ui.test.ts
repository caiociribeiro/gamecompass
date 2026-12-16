// Preços em várias lojas: card, filtros com o menor preço, lista de lojas na ficha e o que aparece sem consulta recente.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { formatPrice, withBestPrice } from "../src/lib/prices.ts"
import { mountReact, src } from "./helpers/react-harness.ts"

const text = (element: Element | null | undefined) => element?.textContent?.replace(/\s+/g, " ").trim()
const game = (extra: object = {}) => ({ id: "10", title: "Jogo fixture", price: 199.9, price_text: "R$ 199,90", genres: [], themes: [], image_url: null,
  store_url: "https://store.steampowered.com/app/10/", source: { collected_at: "2026-11-06T12:00:00Z", source_url: "x" }, ...extra })
const offer = (store: string, price: number, regular = price, expires_at: number | null = null) =>
  ({ store, price, regular, cut: Math.round(100 * (1 - price / regular)), url: `https://itad.link/${store}/?app=x`, expires_at })

const mount = (t: TestContext, body: string, answer: (path: string) => Response) => mountReact(t, {
  source: `
    import React from 'react';import {createRoot} from 'react-dom/client';import {MemoryRouter} from 'react-router-dom';
    import {StorePrices} from ${src("components/StorePrices.tsx")};import {GameCard} from ${src("components/GameCard.tsx")};
    export {React,createRoot};const game=${JSON.stringify(game())};
    export function Harness(){return <MemoryRouter>${body}</MemoryRouter>}
  `,
  fetch: answer,
})

test("filtros e ordenação usam o menor preço; sem oferta, o da Steam do catálogo", () => {
  const prices = { "10": { store: "GOG", price: 59.95, regular: 199.9, cut: 70, stores: 3 } }
  assert.equal(withBestPrice(game() as any, prices).price, 59.95)
  assert.equal(withBestPrice(game({ id: "20" }) as any, prices).price, 199.9)
  assert.equal(formatPrice(0), "Gratuito")
})

test("a ficha lista as lojas da mais barata à mais cara, com os links como vieram e o crédito à fonte", async (t) => {
  const ui = await mount(t, "<StorePrices game={game}/>", (path) => {
    assert.equal(path, "/api/games/10/prices")
    return Response.json({ offers: [offer("GOG", 59.95, 199.9, 1799337600), offer("Steam", 199.9)], lowest_ever: 49.9, checked_at: 1797400000,
      source: { name: "IsThereAnyDeal", url: "https://isthereanydeal.com/" } })
  })
  await ui.settle()
  const rows = [...document.querySelectorAll(".store-prices li")]
  assert.deepEqual(rows.map((row) => row.querySelector("a")!.getAttribute("href")), ["https://itad.link/GOG/?app=x", "https://itad.link/Steam/?app=x"])
  assert.match(text(rows[0])!, /GOG.*−70%.*de R\$ 199,90 por R\$ 59,95.*promoção até/)
  assert(rows[0].classList.contains("best") && !rows[1].classList.contains("best"))
  assert(!rows[1].querySelector("s"), "sem desconto não há preço riscado")
  assert.match(text(document.querySelector(".store-prices .hint"))!, /Menor preço já visto: R\$ 49,90\. Preços do IsThereAnyDeal, consultados em/)
  assert(!document.querySelector('a[href*="store.steampowered.com"]'), "a Steam já está na lista")
})

for (const [name, answer] of [["sem consulta recente", () => Response.json({ offers: [], lowest_ever: null, checked_at: null, source: {} })],
  ["com a API de preços fora do ar", () => Response.json({ detail: "x" }, { status: 503 })]] as const) {
  test(`${name}, fica o preço da Steam com a data e o botão da loja`, async (t) => {
    const ui = await mount(t, "<StorePrices game={game}/>", answer)
    await ui.settle()
    assert.equal(document.querySelector(".store-prices"), null)
    assert.match(text(document.getElementById("root"))!, /^R\$ 199,90 na Steam em 06\/11\/2026/)
    assert.equal(document.querySelector("a")!.getAttribute("href"), "https://store.steampowered.com/app/10/")
  })
}

test("o card mostra o menor preço e a loja; sem oferta, nada", async (t) => {
  await mount(t, `<>
    <GameCard game={game} href='/a' offer={{store:'Epic Games',price:24.99,regular:249.99,cut:90,stores:3}}/>
    <GameCard game={game} href='/b' offer={{store:'Steam',price:0,regular:0,cut:0,stores:1}}/>
    <GameCard game={game} href='/c'/></>`, () => { throw new Error("o card não consulta nada") })
  const cards = [...document.querySelectorAll(".game-card")]
  assert.equal(text(cards[0].querySelector(".card-price")), "R$ 24,99 na Epic Games−90%")
  assert.equal(text(cards[1].querySelector(".card-price")), "Gratuito · Steam")
  assert.equal(cards[2].querySelector(".card-price"), null)
})
