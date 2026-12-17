// Navegação pelo teclado: foco preso no menu lateral aberto e atalho "Pular para o conteúdo".
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

async function boot(t: TestContext, path: string, signedIn = true) {
  const ui = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter} from 'react-router-dom';
      import {SessionProvider,useSession} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider} from ${src("context/CatalogContext.tsx")};
      import {SoundProvider} from ${src("context/SoundContext.tsx")};
      import {App} from ${src("App.tsx")};
      export {React,createRoot};export const probe={};
      function Probe(){probe.session=useSession();return null}
      export function Harness(){return <SessionProvider><CatalogProvider><SoundProvider><MemoryRouter initialEntries={[${JSON.stringify(path)}]}>
        <Probe/><App/></MemoryRouter></SoundProvider></CatalogProvider></SessionProvider>}
    `,
    fetch: (path, options) => {
      if (path === "/api/auth/me") return signedIn
        ? Response.json({ id: "qa", name: "Fixture", genres: [], themes: [], anchorIds: [], hardware: null })
        : Response.json({ detail: "Entre na sua conta para continuar." }, { status: 401 })
      if (path === "/api/hardware") return Response.json({ source: "neo4j", score_version: "manual_v1", CPU: [], GPU: [] })
      if (path === "/api/me/profile" && options.method === "PATCH") return Response.json({ status: "ok" })
      return Response.json({ items: [], issues: [], source: "neo4j" })
    },
  })
  await ui.settle(60)
  return ui
}

test("com o menu aberto, o Tab dá a volta dentro dele", async (t) => {
  const { click, press, act } = await boot(t, "/app/sobre")
  const toggle = document.querySelector<HTMLButtonElement>(".menu-btn")!
  await click(toggle)
  const menu = document.querySelector('[role="dialog"]')!
  assert.equal(menu.getAttribute("aria-modal"), "true")
  const items = [...menu.querySelectorAll<HTMLElement>("a, button")]
  const last = items[items.length - 1]
  await act(async () => last.focus())
  assert.equal(await press("Tab"), false)
  assert(document.activeElement === items[0])
  assert.equal(await press("Tab", { shiftKey: true }), false)
  assert(document.activeElement === last)
  await act(async () => items[1].focus())
  assert.equal(await press("Tab"), true, "no meio do menu, o navegador move o foco normalmente")
  await act(async () => toggle.focus())
  await press("Tab")
  assert(document.activeElement === items[0], "foco que escapou volta para o menu")
})

test("o menu fecha com Esc e com o botão Fechar, e o foco volta para o botão que o abriu", async (t) => {
  const { click, press, button } = await boot(t, "/app/sobre")
  const toggle = document.querySelector<HTMLButtonElement>(".menu-btn")!
  for (const close of [() => press("Escape"), () => click(button("FECHAR")!)]) {
    await click(toggle)
    assert(document.querySelector('[role="dialog"]'))
    await close()
    assert(document.querySelector('[role="dialog"]') === null)
    assert(document.activeElement === toggle)
  }
})

test("uma atualização da tela não tira o foco do item em que a pessoa está", async (t) => {
  const { m, act, click } = await boot(t, "/app/sobre")
  await click(document.querySelector(".menu-btn")!)
  const third = document.querySelectorAll<HTMLElement>('[role="dialog"] li a')[2]
  await act(async () => third.focus())
  await act(async () => m.probe.session.updateUser({ genres: ["RPG"] }))
  assert(document.activeElement === third)
})

for (const [path, signedIn] of [["/", false], ["/entrar", false], ["/nao-existe", false], ["/app/sobre", true]] as const) {
  test(`"Pular para o conteúdo" é o primeiro item de ${path} e leva ao conteúdo`, async (t) => {
    const { click } = await boot(t, path, signedIn)
    const first = document.querySelector<HTMLElement>("a[href], button")!
    assert.equal(first.textContent, "Pular para o conteúdo")
    await click(first)
    const main = document.querySelectorAll("main")
    assert.equal(main.length, 1, "uma única região principal por página")
    assert(document.activeElement === main[0])
    assert(main[0].querySelector("h1"))
  })
}
