import assert from "node:assert/strict"
import { test } from "node:test"
import { activeOptions, matchesOptions, readListOptions, sortByOption } from "../src/lib/listFilters.ts"

// Jogos fixture: preços e anos inventados só para o teste.
const games = [
  { title: "Bravo", price: 59.9, year: 2018, themes: ["Cooperativo"] },
  { title: "Alfa", price: 0, year: 2022, themes: ["Competitivo"] },
  { title: "Ágata", price: null, year: 2012, themes: [] },
  { title: "Delta", price: 120, year: null, themes: ["Cooperativo", "Competitivo"] },
]
const titles = (list: typeof games) => list.map((game) => game.title)
const pick = (options: Partial<ReturnType<typeof readListOptions>>) =>
  titles(games.filter((game) => matchesOptions(game, { ...readListOptions(new URLSearchParams()), ...options })))

test("a URL só aceita opções conhecidas; o resto volta ao padrão", () => {
  assert.deepEqual(readListOptions(new URLSearchParams("preco=50&ano=old&modo=Cooperativo&ordem=price")),
    { price: "50", year: "old", mode: "Cooperativo", sort: "price" })
  assert.deepEqual(readListOptions(new URLSearchParams("preco=9999&ano=x&modo=MMO&ordem=hack")),
    { price: "any", year: "any", mode: "any", sort: "affinity" })
})

test("preço: gratuitos, faixas e jogos sem preço ficam de fora das faixas", () => {
  assert.deepEqual(pick({ price: "free" }), ["Alfa"])
  assert.deepEqual(pick({ price: "50" }), ["Alfa"])
  assert.deepEqual(pick({ price: "100" }), ["Bravo", "Alfa"])
  assert.deepEqual(pick({ price: "any" }), ["Bravo", "Alfa", "Ágata", "Delta"])
})

test("ano e modo de jogo", () => {
  assert.deepEqual(pick({ year: "2020" }), ["Alfa"])
  assert.deepEqual(pick({ year: "2015" }), ["Bravo", "Alfa"])
  assert.deepEqual(pick({ year: "old" }), ["Ágata"])
  assert.deepEqual(pick({ mode: "Cooperativo" }), ["Bravo", "Delta"])
  assert.deepEqual(pick({ mode: "Competitivo", year: "2020" }), ["Alfa"])
})

test("ordenação: afinidade mantém a ordem da API; ausentes vão para o fim; nome ignora acentos", () => {
  assert.deepEqual(titles(sortByOption(games, "affinity", (g) => g)), ["Bravo", "Alfa", "Ágata", "Delta"])
  assert.deepEqual(titles(sortByOption(games, "recent", (g) => g)), ["Alfa", "Bravo", "Ágata", "Delta"])
  assert.deepEqual(titles(sortByOption(games, "price", (g) => g)), ["Alfa", "Bravo", "Delta", "Ágata"])
  assert.deepEqual(titles(sortByOption(games, "title", (g) => g)), ["Ágata", "Alfa", "Bravo", "Delta"])
  assert.equal(activeOptions({ price: "free", year: "any", mode: "Cooperativo", sort: "title" }), 2)
})
