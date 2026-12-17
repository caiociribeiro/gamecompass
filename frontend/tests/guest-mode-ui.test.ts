// Modo visitante: perfil só no navegador, nada no servidor, e as escolhas indo para a conta nova.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const KEY = "gamecompass.visitante.v1"
const HARDWARE = { cpuId: "CPU fixture", gpuId: "GPU fixture", ramGb: 16, os: "Windows", windowsVersion: "11" }
const account = (id: string, extra: object = {}) => ({ id, name: `Conta ${id}`, genres: [], themes: [], anchorIds: [], hardware: null, ...extra })
const saved = () => JSON.parse(localStorage.getItem(KEY) ?? "null")

async function boot(t: TestContext, handler: (path: string, options: any) => Response | Promise<Response>, stored?: object) {
  const ui = await mountReact(t, {
    source: `
      import React, {useEffect} from 'react';import {createRoot} from 'react-dom/client';
      import {SessionProvider,useSession} from ${src("context/SessionContext.tsx")};
      export {React,createRoot};export const probe={};
      function Probe(){const session=useSession();useEffect(()=>{Object.assign(probe,{session})});return null;}
      export function Harness(){return <SessionProvider><Probe/></SessionProvider>}
    `,
    fetch: handler,
    beforeImport: () => { if (stored) localStorage.setItem(KEY, JSON.stringify(stored)) },
  })
  const { m, act } = ui
  for (let attempt = 0; attempt < 30 && m.probe.session.status !== "ready"; attempt++) await act(async () => { await new Promise((r) => setTimeout(r, 5)) })
  const wait = async (ms = 700) => act(async () => { await new Promise((r) => setTimeout(r, ms)) })
  return { m, act, log: ui.log, wait }
}
const noSession = () => Response.json({ detail: "Entre na sua conta para continuar." }, { status: 401 })

test("visitante escolhe o perfil e nada vai para o servidor; tudo fica neste navegador", async (t) => {
  const { m, act, log, wait } = await boot(t, (path) => {
    if (path === "/api/auth/me") return noSession()
    throw new Error("Requisição inesperada: " + path)
  })
  assert.equal(m.probe.session.user, null)
  await act(async () => { m.probe.session.startGuest() })
  assert.equal(m.probe.session.guest, true)
  assert.equal(m.probe.session.user.name, "Visitante")
  assert.deepEqual(saved(), { genres: [], themes: [], anchorIds: [], hardware: null }, "recarregar antes da primeira escolha continua como visitante")
  await act(async () => { m.probe.session.updateUser({ genres: ["RPG"], hardware: HARDWARE }) })
  await wait()
  assert.deepEqual(m.probe.session.user.genres, ["RPG"])
  assert.deepEqual(saved(), { genres: ["RPG"], themes: [], anchorIds: [], hardware: HARDWARE })
  assert.deepEqual(log, ["GET /api/auth/me"], "o visitante não pode chamar a API de perfil")
  await act(async () => { await m.probe.session.logout() })
  assert.equal(m.probe.session.user, null)
  assert.equal(localStorage.getItem(KEY), null, "sair do modo visitante apaga o perfil do navegador")
  assert.deepEqual(log, ["GET /api/auth/me"], "sair do modo visitante não chama o logout do servidor")
})

test("quem volta sem sessão retoma o perfil de visitante; dado estranho no navegador é descartado", async (t) => {
  const { m } = await boot(t, (path) => {
    if (path === "/api/auth/me") return noSession()
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG", 7], themes: "x", anchorIds: ["101"], hardware: null, password: "nunca" })
  assert.equal(m.probe.session.guest, true)
  assert.deepEqual([m.probe.session.user.genres, m.probe.session.user.themes, m.probe.session.user.anchorIds], [["RPG"], [], ["101"]])
  assert.equal(m.probe.session.user.password, undefined)
})

test("perfil de visitante com os nomes antigos dos gêneros é convertido, sem repetir", async (t) => {
  const { m } = await boot(t, (path) => {
    if (path === "/api/auth/me") return noSession()
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG", "Corridas", "Desporto", "Corrida", "Multijogador Massivo Online (MMO)"], themes: [], anchorIds: [], hardware: null })
  assert.deepEqual(m.probe.session.user.genres, ["RPG", "Corrida", "Esportes", "Multijogador Massivo"])
})

test("sessão válida no servidor vale mais que o perfil de visitante guardado", async (t) => {
  const { m } = await boot(t, (path) => {
    if (path === "/api/auth/me") return Response.json(account("a"))
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG"], themes: [], anchorIds: [], hardware: null })
  assert.equal(m.probe.session.guest, false)
  assert.equal(m.probe.session.user.id, "a")
})

test("criar conta como visitante leva as escolhas para a conta nova e limpa o navegador", async (t) => {
  const patches: unknown[] = []
  const { m, act, log } = await boot(t, (path, options) => {
    if (path === "/api/auth/me") return noSession()
    if (path === "/api/auth/register") return Response.json(account("nova"), { status: 201 })
    if (path === "/api/me/profile") { patches.push(JSON.parse(options.body)); return Response.json({ status: "ok" }) }
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102"], hardware: HARDWARE })
  await act(async () => { await m.probe.session.register({ name: "Ana", email: "ana@example.invalid", password: "senha-de-teste-1" }) })
  assert.deepEqual(log, ["GET /api/auth/me", "POST /api/auth/register", "PATCH /api/me/profile"])
  assert.deepEqual(patches, [{ genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102"], hardware: HARDWARE }])
  assert.equal(m.probe.session.guest, false)
  assert.equal(m.probe.session.user.id, "nova")
  assert.deepEqual(m.probe.session.user.anchorIds, ["101", "102"])
  assert.equal(localStorage.getItem(KEY), null)
})

test("entrar numa conta que já tem perfil não sobrescreve nada", async (t) => {
  const { m, act, log } = await boot(t, (path) => {
    if (path === "/api/auth/me") return noSession()
    if (path === "/api/auth/login") return Response.json(account("antiga", { genres: ["Puzzle"] }))
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG"], themes: [], anchorIds: [], hardware: null })
  await act(async () => { await m.probe.session.login("ana@example.invalid", "senha-de-teste-1") })
  assert.deepEqual(log, ["GET /api/auth/me", "POST /api/auth/login"])
  assert.deepEqual(m.probe.session.user.genres, ["Puzzle"])
  assert.equal(m.probe.session.guest, false)
  assert.equal(localStorage.getItem(KEY), null)
})

test("visitante sem nada escolhido cria conta sem PATCH", async (t) => {
  const empty = await boot(t, (path) => {
    if (path === "/api/auth/me") return noSession()
    if (path === "/api/auth/register") return Response.json(account("nova"), { status: 201 })
    throw new Error("Requisição inesperada: " + path)
  })
  await empty.act(async () => { empty.m.probe.session.startGuest() })
  await empty.act(async () => { await empty.m.probe.session.register({ name: "Ana", email: "ana@example.invalid", password: "senha-de-teste-1" }) })
  assert.deepEqual(empty.log, ["GET /api/auth/me", "POST /api/auth/register"])
})

test("falha ao levar as escolhas do visitante avisa sem perder a conta", async (t) => {
  const failing = await boot(t, (path) => {
    if (path === "/api/auth/me") return noSession()
    if (path === "/api/auth/register") return Response.json(account("nova"), { status: 201 })
    if (path === "/api/me/profile") return Response.json({ detail: "Falha fixture." }, { status: 500 })
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG"], themes: [], anchorIds: [], hardware: null })
  let message: string | null = "não chamado"
  await failing.act(async () => { message = await failing.m.probe.session.register({ name: "Ana", email: "ana@example.invalid", password: "senha-de-teste-1" }) })
  assert.equal(message, null, "a conta foi criada")
  assert.equal(failing.m.probe.session.user.id, "nova")
  assert.deepEqual(failing.m.probe.session.user.genres, [])
  assert.match(failing.m.probe.session.saveError, /não foi possível levar as escolhas/)
})

test("entrar numa conta sem passar pelo modo visitante apaga um perfil de visitante antigo", async (t) => {
  const { m, act } = await boot(t, (path) => {
    if (path === "/api/auth/me") return Response.json({ detail: "Entre." }, { status: 401 })
    if (path === "/api/auth/login") return Response.json(account("a", { genres: ["Puzzle"] }))
    if (path === "/api/auth/logout") return Response.json({ status: "ok" })
    throw new Error("Requisição inesperada: " + path)
  }, { genres: ["RPG"], themes: [], anchorIds: [], hardware: null })
  await act(async () => { await m.probe.session.logout() })  // sai do visitante retomado
  localStorage.setItem(KEY, JSON.stringify({ genres: ["RPG"], themes: [], anchorIds: [], hardware: null }))
  await act(async () => { await m.probe.session.login("a@example.invalid", "senha-de-teste-1") })
  assert.equal(localStorage.getItem(KEY), null)
})

test("na ficha, o visitante não registra visualização e vê o convite em vez de curtir e quero jogar", { timeout: 20000 }, async (t) => {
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
    beforeImport: () => localStorage.setItem(KEY, JSON.stringify({ genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"], hardware: null })),
    fetch: (path) => {
      if (path === "/api/auth/me") return noSession()
      if (path === "/api/hardware") return Response.json({ CPU: [], GPU: [], source: "neo4j", score_version: "manual_v1" })
      if (path === "/api/games") return Response.json({ items: [], issues: [], source: "neo4j" })
      if (path === "/api/games/105/comparison") return Response.json({ match, issues: [], calculation: {} })
      if (path === "/api/games/105/similar") return Response.json({ items: [], source: "neo4j" })
      throw new Error("Requisição inesperada: " + path)
    },
  })
  for (let attempt = 0; attempt < 40 && !document.querySelector("h1"); attempt++) await ui.settle()
  await ui.settle()
  assert.equal(document.querySelector("h1")?.textContent, "Ficha fixture")
  assert(!ui.log.some((item) => item.includes("/me/")), ui.log.join(", "))
  assert(!ui.button("☆ Quero jogar"), "quero jogar pede conta")
  assert(![...document.querySelectorAll("button")].some((item) => /curtir/i.test(item.textContent ?? "")), "curtir pede conta")
  assert.match(document.body.textContent!, /Crie uma conta para curtir este jogo/)
})
