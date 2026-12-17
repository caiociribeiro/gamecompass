// Fase 2: a busca mostra os jogos do catálogo na hora e completa com a Steam depois.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: [], hardware: null, catalogVersion: "steam-v2" }
const LOCAL = { id: "1", title: "Do catálogo" }
const STEAM = { id: "2", title: "Da Steam" }

/** Resposta que o teste libera quando quiser. */
function pending() {
  let release: (response: Response) => void = () => undefined
  const response = new Promise<Response>((resolve) => { release = resolve })
  return { response, release }
}

async function boot(t: TestContext, search: (source: string | null, term: string | null) => Response | Promise<Response>) {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {SoundProvider} from ${src("context/SoundContext.tsx")};
      import {Anchors} from ${src("pages/Anchors.tsx")};
      export {React,createRoot};
      export function Harness(){return <SessionProvider><CatalogProvider><SoundProvider><MemoryRouter>
        <Anchors/></MemoryRouter></SoundProvider></CatalogProvider></SessionProvider>}
    `,
    fetch: async (path, _options, _log, query) => {
      if (path === "/api/auth/me") return Response.json(user)
      if (path === "/api/hardware") return Response.json({ source: "neo4j", score_version: "manual_v1", CPU: [], GPU: [] })
      if (path === "/api/games/anchors") return Response.json({ items: [], issues: [], source: "neo4j" })
      if (path === "/api/games/search") return search(query.get("source"), query.get("q"))
      throw new Error("Requisição inesperada: " + path)
    },
  })
  await ui.settle()
  const input = document.querySelector<HTMLInputElement>(".anchor-search input")!
  const titles = () => [...document.querySelectorAll(".search-results strong")].map((item) => item.textContent)
  const text = () => document.querySelector(".page")!.textContent ?? ""
  return { ...ui, input, titles, text }
}

test("o catálogo aparece antes de a Steam responder, e a lista completa chega depois", { timeout: 20000 }, async (t) => {
  const steam = pending()
  const { input, type, settle, titles, text } = await boot(t, (source) =>
    source === "catalog" ? Response.json({ items: [LOCAL], source: "neo4j", issues: [] }) : steam.response)
  await type(input, "jogo")
  await settle(450)
  assert.deepEqual(titles(), ["Do catálogo"])
  assert.match(text(), /Buscando mais jogos na Steam/)
  steam.release(Response.json({ items: [LOCAL, STEAM], source: "mixed", issues: [] }))
  await settle()
  assert.deepEqual(titles(), ["Do catálogo", "Da Steam"])
  assert.doesNotMatch(text(), /Buscando/)
})

test("sem nada no catálogo, a tela não diz que não achou enquanto a Steam não responde", { timeout: 20000 }, async (t) => {
  const steam = pending()
  const { input, type, settle, text } = await boot(t, (source) =>
    source === "catalog" ? Response.json({ items: [], source: "neo4j", issues: [] }) : steam.response)
  await type(input, "jogo")
  await settle(450)
  assert.match(text(), /Buscando jogos/)
  assert.doesNotMatch(text(), /Nenhum jogo encontrado/)
  steam.release(Response.json({ items: [], source: "steam", issues: [] }))
  await settle()
  assert.match(text(), /Nenhum jogo encontrado/)
})

test("se a Steam falhar, os jogos do catálogo ficam e a tela avisa", { timeout: 20000 }, async (t) => {
  const { input, type, settle, titles, text } = await boot(t, () =>
    Response.json({ items: [LOCAL], source: "neo4j", issues: [{ appid: "", message: "A busca na Steam falhou; mostrando só os jogos do catálogo." }] }))
  await type(input, "jogo")
  await settle(450)
  assert.deepEqual(titles(), ["Do catálogo"])
  assert.match(text(), /A busca na Steam falhou/)
})

test("falha só na consulta rápida não vira erro, e resposta atrasada dela não apaga a lista completa", { timeout: 20000 }, async (t) => {
  const catalog = pending()
  const { input, type, settle, titles, text } = await boot(t, (source, term) => {
    if (source !== "catalog") return Response.json({ items: [LOCAL, STEAM], source: "mixed", issues: [] })
    return term === "falha" ? Response.json({ detail: "fora do ar" }, { status: 503 }) : catalog.response
  })
  await type(input, "falha")
  await settle(450)
  assert.deepEqual(titles(), ["Do catálogo", "Da Steam"])
  assert.doesNotMatch(text(), /fora do ar/)
  await type(input, "atrasada")
  await settle(450)
  catalog.release(Response.json({ items: [LOCAL], source: "neo4j", issues: [] }))
  await settle()
  assert.deepEqual(titles(), ["Do catálogo", "Da Steam"])
})
