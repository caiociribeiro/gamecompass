// Painel "Melhor troca" com dados fixture; nenhuma API é chamada.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

test("painel de melhor troca mostra a peça que mais libera jogos e os modelos mínimos", { timeout: 15000 }, async (t) => {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter} from 'react-router-dom';
      import {UpgradePanel} from ${src("components/UpgradePanel.tsx")};
      export {React,createRoot};
      const options = [
        { kind: "GPU", label: "Placa de vídeo", count: 3, steps: [
          { level: 150, count: 1, models: [{ name: "GPU fixture G150", partId: "GPU fixture G150" }], games: [{ id: "1", title: "Jogo fixture 1" }] },
          { level: 400, count: 3, models: [{ name: "GPU fixture G400", partId: "GPU fixture G400" }, { name: "GPU fixture N400", partId: "GPU fixture N400" }],
            games: [{ id: "1", title: "Jogo fixture 1" }, { id: "2", title: "Jogo fixture 2" }, { id: "3", title: "Jogo fixture 3" }] } ] },
        { kind: "RAM", label: "Memória RAM", count: 1, steps: [
          { level: 16, count: 1, models: [{ name: "16 GB de RAM no total", partId: null }], games: [{ id: "4", title: "Jogo fixture 4" }] } ] },
      ];
      export function Harness(){return <MemoryRouter initialEntries={['/app/recomendacoes']}>
        <UpgradePanel options={options} excluded={9}/><UpgradePanel options={[]} excluded={9}/></MemoryRouter>}
    `,
    fetch: async (path) => { throw new Error("Requisição inesperada: " + path) },
  })
  const text = document.body.textContent!
  assert.equal(document.querySelectorAll(".upgrade-panel").length, 1, "sem opções o painel não aparece")
  assert(text.includes("Entre os 9 jogos que combinam com você mas não rodam"))
  assert(text.includes("MELHOR TROCAPlaca de vídeo: +3 jogos"))
  assert(text.includes("GPU fixture G150 ou melhor: +1 jogo"))
  assert(text.includes("GPU fixture G400 (ou GPU fixture N400) ou melhor: +3 jogos"))
  assert(text.includes("16 GB de RAM no total: +1 jogo"))
  assert(!text.includes("RAM no total ou melhor"))
  assert(document.querySelector('.upgrade-panel a[href="/app/jogos/3"]'))
  assert.deepEqual(ui.log, [])
})
