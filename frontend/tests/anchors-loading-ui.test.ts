// Fase 2: enquanto os jogos já escolhidos carregam, a página mostra carregamento, e não "falta escolher".
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"],
  hardware: null, catalogVersion: "steam-v2" }
const hardware = { source: "neo4j", score_version: "manual_v1", CPU: [], GPU: [] }

function game(id: string) {
  return { id, title: `Âncora ${id}`, genres: ["RPG"], themes: ["Fantasia"], themes_status: "classified", developer: "Fixture", year: 2026,
    image_url: null, summary: "Fixture", price_text: null, store_url: "https://example.invalid/fixture",
    source: { collected_at: "2026-11-13T00:00:00Z", source_url: "https://example.invalid/fixture" },
    platforms: { Windows: { native_support: true, minimum: null, recommended: null },
      Linux: { native_support: false, minimum: null, recommended: null }, macOS: { native_support: false, minimum: null, recommended: null } } }
}

test("âncoras salvas aparecem como carregando até os dados chegarem", { timeout: 20000 }, async (t) => {
  let release: () => void = () => undefined
  const gamesArrived = new Promise<void>((resolve) => { release = resolve })
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {SoundProvider} from ${src("context/SoundContext.tsx")};
      import {Anchors} from ${src("pages/Anchors.tsx")};
      export {React,createRoot};
      export function Harness(){return <SessionProvider><CatalogProvider><SoundProvider><MemoryRouter initialEntries={['/app/ancoras']}>
        <Routes><Route path='/app/ancoras' element={<Anchors/>}/></Routes></MemoryRouter></SoundProvider></CatalogProvider></SessionProvider>}
    `,
    fetch: async (path) => {
      if (path === "/api/auth/me") return Response.json(user)
      if (path === "/api/hardware") return Response.json(hardware)
      if (path === "/api/games/anchors") return Response.json({ items: [], issues: [], source: "neo4j" })
      if (path === "/api/games") { await gamesArrived; return Response.json({ items: user.anchorIds.map(game), issues: [], source: "neo4j" }) }
      throw new Error("Requisição inesperada: " + path)
    },
  })
  await ui.settle()
  const slots = () => [...document.querySelectorAll(".anchor-slot")].map((slot) => slot.textContent ?? "")
  const footer = () => document.querySelector(".step-status")?.textContent ?? ""
  assert.equal(slots().filter((text) => text.includes("Carregando…")).length, 3)
  assert(!slots().some((text) => text.includes("ainda não disponíveis")), "carregamento não é erro")
  assert.match(footer(), /Carregando os jogos que você escolheu/)
  assert.doesNotMatch(footer(), /Escolha mais/)

  release()
  await ui.settle(60)
  assert.deepEqual(slots().map((text) => text.includes("Âncora")), [true, true, true])
  assert.match(footer(), /Os três jogos âncora estão escolhidos/)
})
