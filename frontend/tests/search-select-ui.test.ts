// Busca de peças pelo teclado: setas escolhem, Enter confirma, e o foco nunca se perde.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

async function boot(t: TestContext) {
  const ui = await mountReact(t, {
    source: `
      import React,{useState} from 'react';import {createRoot} from 'react-dom/client';
      import {SearchSelect} from ${src("components/SearchSelect.tsx")};
      export {React,createRoot};
      const options=['Alfa 1','Alfa 2','Alfa 3','Beta'].map(label=>({id:label,label}));
      export function Harness(){const [value,setValue]=useState('');
        return <><SearchSelect label='Peça' options={options} value={value} onChange={setValue} placeholder='' empty='Nada'/><button>Fora</button></>}
    `,
    fetch: (path) => { throw new Error("Requisição inesperada: " + path) },
  })
  const input = () => document.querySelector<HTMLInputElement>('[role="combobox"]')!
  const list = () => document.querySelector('[role="listbox"]')
  const picked = () => document.querySelector(".picked strong")?.textContent
  /** Opção que o leitor de tela anuncia; confere também a marcação visual. */
  const active = () => {
    const id = input().getAttribute("aria-activedescendant")
    const marked = [...document.querySelectorAll('[role="option"][aria-selected="true"]')]
    assert.deepEqual(marked.map((item) => item.id), id ? [id] : [])
    return marked[0]?.textContent
  }
  await ui.act(async () => input().focus())
  return { ...ui, input, list, picked, active }
}

test("as setas andam pela lista, dão a volta, e o Enter escolhe a opção marcada", async (t) => {
  const { press, type, input, active, picked } = await boot(t)
  await type(input(), "alfa")
  assert.equal(active(), "Alfa 1", "ao digitar, a primeira já fica marcada: é ela que o Enter escolhe")
  assert.equal(await press("ArrowDown"), false, "a seta não pode mover o cursor do texto")
  assert.equal(active(), "Alfa 2")
  await press("ArrowUp"); await press("ArrowUp")
  assert.equal(active(), "Alfa 3")
  await press("ArrowDown")
  assert.equal(active(), "Alfa 1")
  await press("ArrowDown"); await press("Enter")
  assert.equal(picked(), "Alfa 2")
})

test("sem digitar nem usar as setas, o Enter não escolhe peça nenhuma", async (t) => {
  const { press, active, picked, list } = await boot(t)
  assert(list())
  assert.equal(active(), undefined)
  await press("Enter")
  assert.equal(picked(), undefined)
})

test("Esc fecha a lista sem escolher, e a seta abre de novo", async (t) => {
  const { press, type, input, list, picked, active } = await boot(t)
  await type(input(), "alfa")
  await press("Escape")
  assert(list() === null)
  await press("Enter")
  assert.equal(picked(), undefined, "com a lista fechada, o Enter não pode escolher às cegas")
  await press("ArrowDown")
  assert(list())
  assert.equal(active(), "Alfa 1")
})

test("depois de escolher e de trocar, o foco continua no campo", async (t) => {
  const { press, type, input, picked, click, act } = await boot(t)
  await type(input(), "beta")
  await press("Enter")
  assert.equal(picked(), "Beta")
  const change = document.querySelector<HTMLButtonElement>(".picked-x")!
  assert(document.activeElement === change)
  assert.match(change.getAttribute("aria-label")!, /Beta/)
  await click(change)
  await act(async () => undefined)
  assert(document.activeElement === input())
})

test("sair do campo com Tab fecha a lista, sem passar por cada opção", async (t) => {
  const { act, list } = await boot(t)
  assert([...document.querySelectorAll('[role="option"]')].every((item) => (item as HTMLElement).tabIndex === -1))
  assert.equal(list()!.getAttribute("tabindex"), "-1", "no Chrome, uma lista com rolagem recebe o foco do Tab se não disser que não quer")
  await act(async () => { [...document.querySelectorAll("button")].find((item) => item.textContent === "Fora")!.focus() })
  assert(list() === null)
})

test("clicar numa opção continua funcionando", async (t) => {
  const { click, picked } = await boot(t)
  await click(document.querySelectorAll('[role="option"]')[2])
  assert.equal(picked(), "Alfa 3")
})
