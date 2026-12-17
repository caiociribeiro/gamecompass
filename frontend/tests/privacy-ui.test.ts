// Idade, política de privacidade e selo de classificação, com HTTP fictício.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

const account = { id: "nova", name: "Ana", genres: [], themes: [], anchorIds: [], hardware: null }

async function open(t: TestContext, path: string, onRegister?: (body: any) => void) {
  return mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {MemoryRouter,Routes,Route,useLocation} from 'react-router-dom';
      import {SessionProvider} from ${src("context/SessionContext.tsx")};
      import {Landing} from ${src("pages/Landing.tsx")};
      import {Register} from ${src("pages/Register.tsx")};
      import {Privacy} from ${src("pages/Privacy.tsx")};
      export {React,createRoot};
      const Where=()=><output>{useLocation().pathname}</output>;
      export function Harness(){return <SessionProvider><MemoryRouter initialEntries={[${JSON.stringify(path)}]}><Where/><Routes>
        <Route path='/' element={<Landing/>}/><Route path='/cadastro' element={<Register/>}/>
        <Route path='/privacidade' element={<Privacy/>}/><Route path='/app' element={<p>painel</p>}/>
      </Routes></MemoryRouter></SessionProvider>}
    `,
    fetch: (url, options) => {
      if (url === "/api/auth/me") return Response.json({ detail: "Entre." }, { status: 401 })
      if (url === "/api/auth/register") { onRegister?.(JSON.parse(options.body)); return Response.json(account, { status: 201 }) }
      throw new Error("Requisição inesperada: " + url)
    },
  })
}
const where = () => document.querySelector("output")!.textContent
const text = () => document.body.textContent ?? ""

test("o modo visitante só começa depois de a pessoa dizer que tem 18 anos", async (t) => {
  const { click, button, settle } = await open(t, "/")
  await settle()
  await click(button("Experimentar sem conta")!)
  assert.ok(where() === "/" && localStorage.getItem("gamecompass.visitante.v1") === null, "ainda não entrou")
  await click(button("Tenho menos de 18")!)
  assert.match(text(), /só para maiores de 18 anos/)
  assert.ok(where() === "/" && localStorage.getItem("gamecompass.visitante.v1") === null, "menor de idade não entra")
  await click(button("Experimentar sem conta")!)
  await click(button("Tenho 18 anos ou mais")!)
  assert.equal(where(), "/app")
})

test("o cadastro exige marcar 18 anos, envia a declaração e mostra a política", async (t) => {
  const sent: any[] = []
  const { act, dom, settle } = await open(t, "/cadastro", (body) => sent.push(body))
  await settle()
  const field = (name: string) => document.querySelector<HTMLInputElement>(`input[name="${name}"]`)!
  assert.ok(field("adult").required && !field("adult").checked, "obrigatório e nunca marcado de antemão")
  assert.ok(document.querySelector('a[href="/privacidade"]'))
  field("name").value = "Ana"
  field("email").value = "ana@example.invalid"
  field("password").value = field("confirm").value = "uma-frase-comprida"
  const submit = () => act(async () => {
    document.querySelector("form")!.dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }))
  })
  await submit()
  assert.ok(sent.length === 0 && /maiores de 18 anos/.test(document.querySelector('[role="alert"]')?.textContent ?? ""))
  field("adult").checked = true
  await submit()
  await settle()
  assert.deepEqual(sent, [{ name: "Ana", email: "ana@example.invalid", password: "uma-frase-comprida", adult: true }])
})

test("a política abre sem conta e traz prazos, direitos e contato", async (t) => {
  const { settle } = await open(t, "/privacidade")
  await settle()
  for (const expected of [/24 meses/, /7 dias/, /18 anos/, /Steam/, /ANPD/, /Excluir/]) assert.match(text(), expected)
  assert.ok(document.querySelector('a[href^="mailto:"]') || /contato ainda não foi publicado/.test(text()),
    "sem e-mail definido, a página diz isso em vez de mostrar um endereço inventado")
})
