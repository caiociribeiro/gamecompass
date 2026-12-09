// Lista quero jogar: botão na ficha e seção na Conta, com React em jsdom e HTTP fictício.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"], hardware: null }
const game = { id: "105", title: "Ficha fixture", genres: ["RPG"], themes: ["Fantasia"], themes_status: "classified", developer: "Fixture",
  year: 2026, image_url: null, summary: "Fixture", price_text: null, store_url: "https://example.invalid/fixture",
  source: { collected_at: "2026-10-31T12:00:00Z", source_url: "https://example.invalid/fixture" },
  platforms: { Windows: { native_support: true, minimum: null, recommended: null },
    Linux: { native_support: false, minimum: null, recommended: null }, macOS: { native_support: false, minimum: null, recommended: null } } }
const match = { game, affinity: 40, reasons: [], preferredGenres: [], anchorMatches: [], checks: [], compatibility: "needs_review",
  meets: null, compatible: false, estimated: false, anchor: false,
  assessments: { minimum: { available: false, checks: [], compatibility: "needs_review" }, recommended: { available: false, checks: [], compatibility: "needs_review" } } }
const interaction = (id: string, title: string, extra: Record<string, unknown>) => ({ gameId: id, title, reaction: null, views: 0,
  reactedAt: null, firstViewedAt: null, lastViewedAt: null, wishlistedAt: null, ...extra })

async function mount(t: TestContext, route: string, pattern: string, element: string, handler: (path: string, options: any) => Response | Promise<Response>) {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {GameDetail} from ${src("pages/GameDetail.tsx")};
      import {Account} from ${src("pages/Account.tsx")};
      export {React,createRoot};
      export function Harness(){return <SessionProvider><CatalogProvider><MemoryRouter initialEntries={[${JSON.stringify(route)}]}>
        <Routes><Route path=${JSON.stringify(pattern)} element={<${element}/>}/></Routes></MemoryRouter></CatalogProvider></SessionProvider>}
    `,
    fetch: handler,
  })
  for (let attempt = 0; attempt < 40 && !document.querySelector("h1"); attempt++) await ui.settle()
  await ui.settle()
  return ui
}

test("ficha: Quero jogar marca e desmarca o jogo sem mexer nas reações", { timeout: 20000 }, async (t) => {
  let saved: number | null = null
  const bodies: unknown[] = []
  const ui = await mount(t, "/app/jogos/105", "/app/jogos/:id", "GameDetail", (path, options) => {
    if (path === "/api/auth/me") return Response.json(user)
    if (path === "/api/hardware") return Response.json({ CPU: [], GPU: [], source: "neo4j", score_version: "manual_v1" })
    if (path === "/api/games") return Response.json({ items: [], issues: [], source: "neo4j" })
    if (path === "/api/games/105/comparison") return Response.json({ match, issues: [], calculation: {} })
    if (path === "/api/games/105/similar") return Response.json({ items: [], source: "neo4j" })
    if (path === "/api/me/games/105/view") return Response.json(interaction("105", "Ficha fixture", { views: 1, wishlistedAt: saved }))
    if (path === "/api/me/games/105/wishlist") {
      const body = JSON.parse(options.body)
      bodies.push(body)
      saved = body.saved ? 1700000000 : null
      return Response.json(interaction("105", "Ficha fixture", { views: 1, wishlistedAt: saved }))
    }
    throw new Error("Requisição inesperada: " + path)
  })
  const add = ui.button("☆ Quero jogar")
  assert(add, document.body.textContent!)
  assert.equal(add.getAttribute("aria-pressed"), "false")
  await ui.click(add)
  await ui.settle()
  const remove = ui.button("★ Na lista quero jogar")
  assert(remove, "o botão deve mostrar que o jogo está na lista")
  assert.equal(remove.getAttribute("aria-pressed"), "true")
  assert.match(document.body.textContent!, /Não muda as sugestões/)
  await ui.click(remove)
  await ui.settle()
  assert(ui.button("☆ Quero jogar"))
  assert.deepEqual(bodies, [{ saved: true }, { saved: false }])
  assert(!ui.log.some((item) => item.includes("/reaction")), "Quero jogar não pode gravar reação")
})

test("Conta: lista quero jogar com link para a ficha, fora das contagens do histórico", { timeout: 20000 }, async (t) => {
  const items = [
    interaction("105", "Guardado só na lista", { wishlistedAt: 1700000000 }),
    interaction("106", "Visto e guardado", { views: 2, wishlistedAt: 1700000100, lastViewedAt: 1700000100 }),
    interaction("107", "Só visto", { views: 1, lastViewedAt: 1700000050 }),
  ]
  const ui = await mount(t, "/app/conta", "/app/conta", "Account", (path, options) => {
    if (path === "/api/auth/me") return Response.json(user)
    if (path === "/api/hardware") return Response.json({ CPU: [], GPU: [], source: "neo4j", score_version: "manual_v1" })
    if (path === "/api/games") return Response.json({ items: [], issues: [], source: "neo4j" })
    if (path === "/api/me/interactions") return Response.json({ items })
    if (path === "/api/me/games/105/wishlist" && options.method === "PUT")
      return Response.json(interaction("105", "Guardado só na lista", { wishlistedAt: null }))
    throw new Error("Requisição inesperada: " + path)
  })
  const wishSection = [...document.querySelectorAll("section")].find((item) => item.querySelector("h2")?.textContent === "Quero jogar")!
  assert(wishSection, "a Conta deve ter a seção Quero jogar")
  const links = [...wishSection.querySelectorAll("a")].map((item) => [item.textContent, item.getAttribute("href")])
  assert.deepEqual(links, [["Visto e guardado", "/app/jogos/106"], ["Guardado só na lista", "/app/jogos/105"]])
  // O histórico conta só o que foi visto ou avaliado.
  assert.match(document.body.textContent!, /2 jogos vistos · 0 com reação/)

  await ui.click(wishSection.querySelectorAll("button")[1] as HTMLButtonElement)
  await ui.settle()
  assert.deepEqual([...wishSection.querySelectorAll("a")].map((item) => item.textContent), ["Visto e guardado"])
  assert(ui.log.includes("PUT /api/me/games/105/wishlist"))
})
