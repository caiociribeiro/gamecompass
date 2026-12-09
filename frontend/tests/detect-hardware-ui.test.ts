// Fase 3: botão de detectar pelo navegador, com WebGL e Client Hints fictícios num jsdom.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const user = { id: "qa", name: "Fixture", genres: ["RPG"], themes: ["Fantasia"], anchorIds: ["101", "102", "103"], hardware: null }
const part = (name: string, score: number) => ({ id: name, name, vendor: name.split(" ")[0], performance_score: score, score_version: "manual_v1" })
const hardware = { source: "neo4j", score_version: "manual_v1", CPU: [part("AMD Ryzen 5 3600", 30)],
  GPU: [part("NVIDIA GeForce GTX 1650 4GB", 20), part("NVIDIA GeForce RTX 3060 12GB", 40), part("NVIDIA GeForce RTX 3060 8GB", 38)] }

async function mount(t: TestContext, renderer: string) {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {SoundProvider} from ${src("context/SoundContext.tsx")};
      import {Hardware} from ${src("pages/Hardware.tsx")};
      export {React,createRoot};
      export function Harness(){return <SessionProvider><CatalogProvider><SoundProvider><MemoryRouter initialEntries={['/app/hardware']}>
        <Routes><Route path='/app/hardware' element={<Hardware/>}/></Routes></MemoryRouter></SoundProvider></CatalogProvider></SessionProvider>}
    `,
    beforeImport: () => {
      const RENDERER = 0x9246
      const gl = {
        RENDERER: 0x1f01,
        getExtension: (name: string) => name === "WEBGL_debug_renderer_info" ? { UNMASKED_RENDERER_WEBGL: RENDERER } : null,
        getParameter: (key: number) => key === RENDERER ? renderer : "WebKit WebGL",
      }
      ;(window as any).HTMLCanvasElement.prototype.getContext = () => gl
      Object.defineProperty(navigator, "userAgentData", { configurable: true, value: {
        platform: "Windows", getHighEntropyValues: async () => ({ platformVersion: "15.0.0" }) } })
    },
    fetch: (path) => {
      if (path === "/api/auth/me") return Response.json(user)
      if (path === "/api/hardware") return Response.json(hardware)
      if (path === "/api/games") return Response.json({ items: [], issues: [], source: "neo4j" })
      throw new Error("Requisição inesperada: " + path)
    },
  })
  for (let attempt = 0; attempt < 40 && !ui.button("Detectar pelo navegador"); attempt++) await ui.settle()
  return ui
}
const slots = () => [...document.querySelectorAll(".pc-slot span")].map((item) => item.textContent)

test("detectar preenche a placa e o Windows 11, e deixa processador e RAM para a pessoa", { timeout: 20000 }, async (t) => {
  const ui = await mount(t, "ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 (0x00001F82) Direct3D11 vs_5_0 ps_5_0, D3D11)")
  assert.deepEqual(slots(), ["vazio", "vazio", "vazio", "vazio"])
  await ui.click(ui.button("Detectar pelo navegador")!)
  for (let attempt = 0; attempt < 10 && slots()[1] === "vazio"; attempt++) await ui.settle()
  assert.deepEqual(slots(), ["vazio", "NVIDIA GeForce GTX 1650 4GB", "vazio", "Windows 11"])
  const status = document.querySelector(".detect-list")!.textContent!
  assert.match(status, /GTX 1650 4GB, preenchida/)
  assert.match(status, /Windows 11, preenchido/)
  assert.match(status, /Processador e memória:/)
  assert(!ui.log.some((item) => item.startsWith("PATCH")), "sem processador e RAM nada é salvo")
})

test("com duas versões de memória, a pessoa escolhe a dela", { timeout: 20000 }, async (t) => {
  const ui = await mount(t, "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002503) Direct3D11 vs_5_0 ps_5_0, D3D11)")
  await ui.click(ui.button("Detectar pelo navegador")!)
  for (let attempt = 0; attempt < 10 && !ui.button("NVIDIA GeForce RTX 3060 8GB"); attempt++) await ui.settle()
  assert.equal(slots()[1], "vazio", "com duas versões a placa não é escolhida sozinha")
  await ui.click(ui.button("NVIDIA GeForce RTX 3060 8GB")!)
  await ui.settle()
  assert.equal(slots()[1], "NVIDIA GeForce RTX 3060 8GB")
})
