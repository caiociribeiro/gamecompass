// Selo de classificação indicativa nos cartões e nas capas.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

test("todo cartão mostra a classificação, e a falta dela aparece como não informada", async (t) => {
  await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';import {MemoryRouter} from 'react-router-dom';
      import {GameCard} from ${src("components/GameCard.tsx")};
      export {React,createRoot};
      const game=(id,age_rating)=>({id,title:'Jogo '+id,image_url:null,age_rating});
      export function Harness(){return <MemoryRouter>{[['1','18'],['2','L'],['3',null]].map(([id,age])=>
        <GameCard key={id} game={game(id,age)} href={'/app/jogos/'+id}/>)}</MemoryRouter>}
    `,
    fetch: () => { throw new Error("sem rede") },
  })
  assert.deepEqual([...document.querySelectorAll(".age-seal")].map((item) => item.textContent), ["18", "L", "?"])
  assert.deepEqual([...document.querySelectorAll(".game-card .sr-only")].map((item) => item.textContent),
    ["Classificação indicativa: 18 anos", "Classificação indicativa: livre", "Classificação indicativa: não informada"])
})
