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
