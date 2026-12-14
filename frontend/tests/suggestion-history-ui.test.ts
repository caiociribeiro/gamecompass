// Histórico de sugestões na Conta, com HTTP fictício: o que entrou, o que saiu, o que mudou no perfil e a limpeza.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const hardware = { cpuId: "AMD Ryzen 5 3600", gpuId: "NVIDIA GeForce RTX 3060 12GB", ramGb: 16, os: "Linux" }
const run = (id: string, at: number, items: [string, string | null, number][], extra: object = {}) => ({
  id, createdAt: at, lastSeenAt: at, engineVersion: "rules_v1", genres: ["RPG"], themes: ["Fantasia"],
  anchors: [{ id: "1", title: "Âncora" }, { id: "2", title: "Outra" }, { id: "3", title: "Mais uma" }], hardware,
  items: items.map(([gid, title, affinity]) => ({ id: gid, title, affinity })), pending: [], excludedCount: 2, ...extra,
})
// Mais recente primeiro, como a API devolve.
const RUNS = [
  run("r2", 1765700000, [["10", "Hades", 80], ["12", "Celeste", 60]], { hardware: { ...hardware, ramGb: 32 }, lastSeenAt: 1765703600 }),
  run("r1", 1765600000, [["10", "Hades", 78], ["11", null, 55]]),
]

test("histórico mostra o que entrou, o que saiu e o que mudou no perfil; limpar pede confirmação", { timeout: 20000 }, async (t) => {
  let runs = RUNS
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter} from 'react-router-dom';
      import {SuggestionHistory} from ${src("components/SuggestionHistory.tsx")};
      export {React,createRoot};
      export function Harness(){return <MemoryRouter><SuggestionHistory/></MemoryRouter>}
    `,
    fetch: (path, options) => {
      if (path === "/api/me/suggestions" && (options.method ?? "GET") === "GET") return Response.json({ items: runs })
      if (path === "/api/me/suggestions" && options.method === "DELETE") { const removed = runs.length; runs = []; return Response.json({ removed }) }
      throw new Error("Requisição inesperada: " + path)
    },
  })
  await ui.settle()
  const entries = [...document.querySelectorAll(".suggestion-runs > li")]
  assert.equal(entries.length, 2)
  const newest = entries[0].textContent!
  assert.match(newest, /Entraram: Celeste\./)
  assert.match(newest, /Saíram: Jogo 11 \(fora do catálogo\)\./)
  assert.match(newest, /mudou: computador/)
  assert.match(newest, /visto de novo em/)
  assert.match(newest, /2 jogos sugeridos · 2 com restrições/)
  assert(!/Entraram|Saíram|mudou:/.test(entries[1].textContent!), "o mais antigo não tem com o que comparar")
  const links = [...entries[0].querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")])
  assert.deepEqual(links, [["Hades", "/app/jogos/10"], ["Celeste", "/app/jogos/12"]])

  await ui.click(ui.button("Limpar histórico de sugestões")!)
  await ui.settle()
  assert(!ui.log.includes("DELETE /api/me/suggestions"), "só apaga depois de confirmar")
  await ui.click(ui.button("Confirmar")!)
  await ui.settle()
  assert(ui.log.includes("DELETE /api/me/suggestions"))
  assert.equal(document.querySelectorAll(".suggestion-runs > li").length, 0)
  assert.match(document.body.textContent!, /Histórico de sugestões apagado \(2 resultados\)/)
})

test("sem cálculos ainda, o histórico explica em vez de ficar vazio", { timeout: 20000 }, async (t) => {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter} from 'react-router-dom';
      import {SuggestionHistory} from ${src("components/SuggestionHistory.tsx")};
      export {React,createRoot};
      export function Harness(){return <MemoryRouter><SuggestionHistory/></MemoryRouter>}
    `,
    fetch: () => Response.json({ items: [] }),
  })
  await ui.settle()
  assert.match(document.body.textContent!, /Nenhuma sugestão calculada ainda/)
  assert(!ui.button("Limpar histórico de sugestões"))
})
