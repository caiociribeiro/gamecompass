// O navegador guarda a lista de peças por alguns minutos; "Atualizar catálogo" precisa conferir na hora.
import assert from "node:assert/strict"
import { test } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

test("a primeira leitura das peças usa a cópia guardada; atualizar confere com a API", async (t) => {
  const modes: unknown[] = []
  const { m, act, settle } = await mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {CatalogProvider,useCatalog} from ${src("context/CatalogContext.tsx")};
      export {React,createRoot};export const probe={};
      function Probe(){probe.catalog=useCatalog();return null}
      export function Harness(){return <SessionProvider><CatalogProvider><Probe/></CatalogProvider></SessionProvider>}
    `,
    fetch: (path, options) => {
      if (path === "/api/hardware") { modes.push(options.cache); return Response.json({ source: "neo4j", score_version: "manual_v1", CPU: [], GPU: [] }) }
      return Response.json({ detail: "Entre na sua conta para continuar." }, { status: 401 })
    },
  })
  await settle()
  await act(async () => m.probe.catalog.refresh())
  await settle()
  assert.deepEqual(modes, [undefined, "no-cache"])
})
