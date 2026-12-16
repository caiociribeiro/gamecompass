// Ficha aberta direto pelo endereço (recarregar a página ou link colado), com HTTP fictício.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

test("ficha aberta direto pelo endereço mostra a comparação, sem 'Consulta cancelada'", { timeout: 15000 }, async (t) => {
  const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"], hardware: null }
  const game = { id: "105", title: "Ficha fixture", genres: ["RPG"], themes: ["Fantasia"], themes_status: "classified", developer: "Fixture",
    year: 2026, image_url: null, summary: "Fixture", price_text: null, store_url: "https://example.invalid/fixture",
    source: { collected_at: "2026-10-31T12:00:00Z", source_url: "https://example.invalid/fixture" },
    platforms: { Windows: { native_support: true, minimum: null, recommended: null },
      Linux: { native_support: false, minimum: null, recommended: null }, macOS: { native_support: false, minimum: null, recommended: null } } }
  const match = { game, affinity: 40, reasons: [], preferredGenres: [], anchorMatches: [], checks: [], compatibility: "needs_review",
    meets: null, compatible: false, estimated: false, anchor: false,
    assessments: { minimum: { available: false, checks: [], compatibility: "needs_review" }, recommended: { available: false, checks: [], compatibility: "needs_review" } } }
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {GameDetail} from ${src("pages/GameDetail.tsx")};
      export {React,createRoot};
      export function Harness(){return <SessionProvider><CatalogProvider><MemoryRouter initialEntries={['/app/jogos/105']}>
        <Routes><Route path='/app/jogos/:id' element={<GameDetail/>}/></Routes></MemoryRouter></CatalogProvider></SessionProvider>}
    `,
    fetch: async (path) => {
      if (path === "/api/auth/me") return Response.json(user)
      if (path === "/api/hardware") return Response.json({ CPU: [], GPU: [], source: "neo4j", score_version: "manual_v1" })
      if (path === "/api/games") return Response.json({ items: [], issues: [], source: "neo4j" })
      if (path === "/api/games/105/comparison") {
        await new Promise((resolve) => setTimeout(resolve, 5))
        return Response.json({ match, issues: [], calculation: {} })
      }
      if (path === "/api/games/105/similar") return Response.json({ items: [], source: "neo4j" })
      if (path === "/api/me/games/105/view") return Response.json({ gameId: "105", title: "Ficha fixture", reaction: null, views: 1 })
      throw new Error("Requisição inesperada: " + path)
    },
  })
  const { act } = ui
  for (let attempt = 0; attempt < 40 && !document.querySelector("h1"); attempt++) await act(async () => { await new Promise((r) => setTimeout(r, 5)) })
  assert(!document.body.textContent!.includes("Consulta cancelada"), document.body.textContent!)
  assert.equal(document.querySelector("h1")?.textContent, "Ficha fixture")
})

test("ficha aberta pela lista aparece na hora e busca só os detalhes; se falhar, dá para tentar de novo", { timeout: 15000 }, async (t) => {
  const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"],
    hardware: { cpuId: "CPU", gpuId: "GPU", ramGb: 16, os: "Windows", windowsVersion: "11" } }
  const part = (id: string) => ({ id, name: id, vendor: "Fixture", performance_score: 10, score_version: "manual_v1" })
  // O que a lista traz: sem requisitos, origem nem a fonte dos gêneros.
  const listed = (id: string, title: string) => ({ id, title, genres: ["RPG"], themes: ["Fantasia"], themes_status: "classified", developer: "Fixture",
    year: 2026, image_url: null, summary: "Fixture", price: 50, price_text: "R$ 50,00", store_url: "https://example.invalid/fixture" })
  const block = { text: "Armazenamento: 70 GB de espaço disponível", os_text: null, score_version: "manual_v1", requirements: {}, status: "resolved", issues: [] }
  const full = { ...listed("105", "Vindo da lista"), source: { collected_at: "2026-10-31T12:00:00Z", source_url: "https://example.invalid/resposta" },
    genre_source: { steam: [], editorial: ["RPG"], method: "manual" },
    platforms: { Windows: { native_support: true, minimum: block, recommended: null }, Linux: { native_support: false, minimum: null, recommended: null },
      macOS: { native_support: false, minimum: null, recommended: null } } }
  const checks = ["Processador", "Placa de vídeo", "Memória RAM", "Sistema operacional"].map((label) => ({ label, ok: true, detail: "Conferido." }))
  const match = { game: listed("105", "Vindo da lista"), affinity: 80, reasons: ["Em comum: RPG."], preferredGenres: [], anchorMatches: [], checks,
    compatibility: "compatible", meets: "minimum", compatible: true, estimated: false, anchor: false,
    assessments: { minimum: { available: true, checks, compatibility: "compatible" },
      recommended: { available: false, checks: checks.map((check) => ({ ...check, ok: null })), compatibility: "needs_review" } } }
  const anchors = user.anchorIds.map((id) => listed(id, `Âncora ${id}`))
  let release: (response: Response) => void = () => {}
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {Recommendations} from ${src("pages/Recommendations.tsx")};
      import {GameDetail} from ${src("pages/GameDetail.tsx")};
      export {React,createRoot};
      export function Harness(){return <SessionProvider><CatalogProvider><MemoryRouter initialEntries={['/app/recomendacoes']}>
        <Routes><Route path='/app/recomendacoes' element={<Recommendations/>}/><Route path='/app/jogos/:id' element={<GameDetail/>}/></Routes>
        </MemoryRouter></CatalogProvider></SessionProvider>}
    `,
    fetch: async (path) => {
      if (path === "/api/auth/me") return Response.json(user)
      if (path === "/api/hardware") return Response.json({ CPU: [part("CPU")], GPU: [part("GPU")], source: "neo4j", score_version: "manual_v1" })
      if (path === "/api/games") return Response.json({ items: anchors, issues: [], source: "neo4j" })
      if (path === "/api/recommendations") return Response.json({ items: [match], pending: [], excluded: [], anchors, issues: [], source: "neo4j", calculation: {} })
      if (path === "/api/games/105") return new Promise<Response>((resolve) => { release = resolve })
      if (path === "/api/games/105/similar") return Response.json({ items: [], source: "neo4j" })
      if (path === "/api/me/games/105/view") return Response.json({ gameId: "105", title: "x", reaction: null, views: 1 })
      return Response.json({ detail: "x" }, { status: 503 }) // preços
    },
  })
  const card = () => document.querySelector('a[href="/app/jogos/105"]')
  for (let attempt = 0; attempt < 40 && !card(); attempt++) await ui.settle(5)
  await ui.click(card()!)
  await ui.settle()
  const page = () => document.body.textContent!
  assert.equal(document.querySelector("h1")?.textContent, "Vindo da lista")
  assert.match(page(), /80%/)
  assert.match(page(), /R\$ 50,00 na Steam/)
  assert.match(page(), /Consultando os requisitos/)
  assert(!ui.log.some((call) => call.endsWith("/comparison")), "a comparação já veio com a lista")

  await ui.act(async () => release(Response.json({ detail: "Loja fora do ar." }, { status: 503 })))
  await ui.settle()
  assert.match(page(), /Loja fora do ar\./)
  assert.equal(document.querySelector("h1")?.textContent, "Vindo da lista", "a falha não derruba a ficha")
  await ui.click(ui.button("Tentar novamente")!)
  await ui.settle()
  await ui.act(async () => release(Response.json(full)))
  await ui.settle()
  assert.doesNotMatch(page(), /Loja fora do ar|Consultando os requisitos/)
  assert.match(document.querySelector(".requirements-text")!.textContent!, /70 GB/)
  assert.match(document.querySelector(".disk-space")!.textContent!, /mínimos 70 GB/)
  assert.match(page(), /na Steam em 31\/10\/2026/)
  assert.equal(ui.log.filter((call) => call === "GET /api/games/105").length, 2)
})
