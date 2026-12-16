// Sugestões em duas faixas de afinidade: as fortes à vista, as outras recolhidas, sem esconder resultado de filtro.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { splitByAffinity, weakTierOpen } from "../src/lib/affinityTiers.ts"
import { mountReact, src } from "./helpers/react-harness.ts"

const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"],
  hardware: { cpuId: "CPU fixture", gpuId: "GPU fixture", ramGb: 16, os: "Windows", windowsVersion: "11" } }
const part = (name: string) => ({ id: name, name, vendor: "Fixture", performance_score: 10, score_version: "manual_v1" })
const game = (id: string, title: string) => ({ id, title, genres: ["RPG"], themes: ["Fantasia"], themes_status: "classified", developer: "Fixture", year: 2026,
  image_url: null, summary: "Fixture", price: 10, price_text: "R$ 10,00", store_url: "https://example.invalid/fixture",
  source: { collected_at: "2026-11-13T00:00:00Z", source_url: "https://example.invalid/fixture" },
  platforms: { Windows: { native_support: true, minimum: null, recommended: null },
    Linux: { native_support: false, minimum: null, recommended: null }, macOS: { native_support: false, minimum: null, recommended: null } } })
function match(id: string, title: string, affinity: number, pending = false) {
  const checks = ["Processador", "Placa de vídeo", "Memória RAM", "Sistema operacional"].map((label) => ({ label, ok: pending ? null : true, detail: "Fixture." }))
  const compatibility = pending ? "needs_review" : "compatible"
  return { game: game(id, title), affinity, reasons: [], preferredGenres: ["RPG"], anchorMatches: [], checks, compatibility,
    meets: pending ? null : "recommended", compatible: !pending, estimated: false, anchor: false,
    assessments: { minimum: { available: true, checks, compatibility }, recommended: { available: true, checks, compatibility } } }
}
const strong = (count: number) => Array.from({ length: count }, (_, i) => match(`2${i}`, `Forte ${i}`, 90 - i))

async function mount(t: TestContext, items: object[], pending: object[] = [], search = "") {
  const anchors = user.anchorIds.map((id) => game(id, `Âncora ${id}`))
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route,useLocation} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {Recommendations} from ${src("pages/Recommendations.tsx")};
      export {React,createRoot};export const probe={};
      function Probe(){probe.location=useLocation();return null}
      export function Harness(){return <SessionProvider><CatalogProvider><MemoryRouter initialEntries={[${JSON.stringify("/app/recomendacoes" + search)}]}>
        <Probe/><Routes><Route path='/app/recomendacoes' element={<Recommendations/>}/></Routes></MemoryRouter></CatalogProvider></SessionProvider>}
    `,
    fetch: (path) => {
      if (path === "/api/auth/me") return Response.json(user)
      if (path === "/api/hardware") return Response.json({ source: "neo4j", score_version: "manual_v1", CPU: [part("CPU fixture")], GPU: [part("GPU fixture")] })
      if (path === "/api/games") return Response.json({ items: anchors, issues: [], source: "neo4j" })
      if (path === "/api/recommendations") return Response.json({ items, pending, excluded: [], anchors, issues: [], source: "neo4j",
        calculation: { engine_version: "rules_v1", minimum_affinity: 28, score_version: "manual_v1", hardware_sha256: "f", curation_sha256: "f" } })
      if (/^\/api\/me\/games\/\d+\/reaction$/.test(path)) return Response.json({ gameId: "1", reaction: "disliked", views: 0 })
      throw new Error("Requisição inesperada: " + path)
    },
  })
  for (let attempt = 0; attempt < 40 && !document.querySelector(".count"); attempt++) await ui.settle()
  const tier = () => document.querySelector("details.weak-tier") as HTMLDetailsElement | null
  const titles = (root: ParentNode | null) => [...(root?.querySelectorAll(".game-card-shell h3") ?? [])].map((item) => item.textContent)
  const summary = async () => { await ui.click(tier()!.querySelector("summary") as any); await ui.settle() }
  return { ui, tier, titles, summary }
}

test("o limite de 50% fica na faixa de cima e a ordem não muda", () => {
  const list = [{ affinity: 80 }, { affinity: 50 }, { affinity: 49 }, { affinity: 28 }]
  assert.deepEqual(splitByAffinity(list), { strong: [list[0], list[1]], weak: [list[2], list[3]] })
})

test("a faixa de baixo abre com poucas fortes ou com filtro, e a escolha da pessoa vale mais", () => {
  assert.equal(weakTierOpen(null, 6, false), false)
  assert.equal(weakTierOpen(null, 5, false), true)
  assert.equal(weakTierOpen(null, 20, true), true)
  assert.equal(weakTierOpen("1", 20, false), true)
  assert.equal(weakTierOpen("0", 0, true), false)
})

test("as fracas ficam recolhidas, sem montar os cards, e o estado aberto vai para a URL", { timeout: 20000 }, async (t) => {
  const { ui, tier, titles, summary } = await mount(t, [...strong(6), match("31", "Fraca atendida", 35)], [match("32", "Fraca pendente", 44, true)])
  assert.equal(document.querySelector("h2")!.textContent, "Melhores para você")
  assert.equal(document.querySelector(".count")!.textContent, "Exibindo 8 de 8 resultados.")
  assert.match(document.querySelector(".tier-hint")!.textContent!, /^6 combinam mais com você; 2 têm menos/)
  assert.equal(tier()!.open, false)
  assert.match(tier()!.textContent!, /Outras com alguma afinidade \(2\)/)
  assert.equal(titles(document).length, 6, "os cards recolhidos não são montados")
  await summary()
  assert.equal(tier()!.open, true)
  assert.deepEqual(titles(tier()), ["Fraca pendente", "Fraca atendida"], "as duas situações juntas, pela afinidade")
  assert.equal(ui.m.probe.location.search, "?outras=1")
  await summary()
  assert.equal(tier()!.open, false)
  assert.equal(ui.m.probe.location.search, "?outras=0")
})

test("buscar pelo nome abre as fracas, mesmo depois de a pessoa ter fechado", { timeout: 20000 }, async (t) => {
  const { ui, tier, titles } = await mount(t, [...strong(6), match("31", "Agulha no palheiro", 30)], [], "?outras=0")
  assert.equal(tier()!.open, false)
  await ui.type(document.querySelector(".flt-name input") as HTMLInputElement, "agulha")
  await ui.settle()
  assert.equal(tier()!.open, true)
  assert.deepEqual(titles(document), ["Agulha no palheiro"])
  assert.equal(ui.m.probe.location.search, "?q=agulha")
})

test("com poucas fortes a faixa de baixo já vem aberta", { timeout: 20000 }, async (t) => {
  const { tier, titles } = await mount(t, [match("21", "Única forte", 70), match("31", "Fraca", 40)])
  assert.equal(tier()!.open, true)
  assert.deepEqual(titles(document), ["Única forte", "Fraca"])
})

test("só com fortes não há bloco nem aviso", { timeout: 20000 }, async (t) => {
  const { tier, titles } = await mount(t, strong(2))
  assert.deepEqual(titles(document), ["Forte 0", "Forte 1"])
  assert.equal(tier(), null)
  assert.equal(document.querySelector(".tier-hint"), null)
})
