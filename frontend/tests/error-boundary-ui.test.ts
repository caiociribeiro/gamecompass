// Erro inesperado ao desenhar uma tela: aviso com saída em vez de página em branco.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const mount = (t: any, child: string) => mountReact(t, {
  source: `
    import React from 'react';import {createRoot} from 'react-dom/client';
    import {ErrorBoundary} from ${src("components/ErrorBoundary.tsx")};
    export {React,createRoot};
    function Broken(){throw new Error('falha fixture')}
    const Missing=React.lazy(()=>Promise.reject(new TypeError('Failed to fetch dynamically imported module')));
    export function Harness(){return <ErrorBoundary><React.Suspense fallback='Carregando'>${child}</React.Suspense></ErrorBoundary>}
  `,
  fetch: () => { throw new Error("nenhuma requisição esperada") },
})

for (const [name, child] of [["erro ao desenhar", "<Broken/>"], ["tela que não pôde ser baixada", "<Missing/>"]]) {
  test(`${name} mostra o aviso e as saídas`, async (t) => {
    t.mock.method(console, "error", () => undefined)  // o React e o componente registram o erro; aqui ele é esperado
    const ui = await mount(t, child)
    await ui.settle()
    assert.equal(document.querySelector("h1")?.textContent, "Algo deu errado nesta tela")
    assert.equal(document.querySelector("[role=alert] a")?.getAttribute("href"), "/")
    assert(ui.button("Recarregar a página"))
  })
}

test("sem erro, a tela aparece normalmente", async (t) => {
  const ui = await mount(t, "<p>Conteúdo</p>")
  await ui.settle()
  assert.equal(document.getElementById("root")!.textContent, "Conteúdo")
})
