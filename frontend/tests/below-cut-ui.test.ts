// "Por que outros jogos ficaram de fora" com dados fixture; nenhuma API é chamada.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

test("jogos abaixo do corte mostram quanto faltou e quanto cada parte somou", { timeout: 15000 }, async (t) => {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter} from 'react-router-dom';
      import {BelowCut} from ${src("components/BelowCut.tsx")};
      export {React,createRoot};
      const game = (id) => ({ id, title: "Abaixo fixture " + id, image_url: null, developer: "Fixture", year: 2020, genres: [], themes: [], price_text: null });
      const below = { total: 7, minimum_affinity: 28, items: [
        { game: game("1"), affinity: 27, missing: 1, reasons: [], breakdown: [
          { id: "genres", label: "Gêneros escolhidos", weight: 40, value: 0, points: 0, detail: "nenhum dos seus gêneros (RPG)" },
          { id: "anchor_genres", label: "Gêneros das âncoras", weight: 25, value: 0.5, points: 15.625, detail: "50% de semelhança" } ] },
        { game: game("2"), affinity: 10, missing: 18, reasons: [], breakdown: [] },
        { game: game("3"), affinity: 5, missing: 23, reasons: [], breakdown: [] } ] };
      export function Harness(){return <MemoryRouter>
        <BelowCut below={below} hidden={(id) => id === "3"}/>
        <BelowCut below={{ ...below, items: [] }} hidden={() => false}/></MemoryRouter>}
    `,
    fetch: async (path) => { throw new Error("Requisição inesperada: " + path) },
  })
  const text = document.body.textContent!
  assert.equal(document.querySelectorAll("details.below-cut").length, 1, "sem itens a seção não aparece")
  assert(text.includes("Por que outros jogos ficaram de fora (7 abaixo de 28% de afinidade)"))
  assert(text.includes("27% · faltaram 1 ponto"))
  assert(text.includes("10% · faltaram 18 pontos"))
  assert(text.includes("nenhum dos seus gêneros (RPG)"))
  assert(text.includes("+15,6"))
  assert(!document.querySelector('a[href="/app/jogos/3"]'), "não curtido nesta sessão some")
  assert(document.querySelector("li.zero"))
  assert.deepEqual(ui.log, [])
})
