// Trocar o e-mail e baixar os próprios dados na Conta (LGPD, art. 18), com HTTP fictício.
import assert from "node:assert/strict"
import { test, type TestContext } from "node:test"
import { mountReact, src } from "./helpers/react-harness.ts"

async function open(t: TestContext, handler: (path: string, options: any) => Response) {
  return mountReact(t, {
    source: `
      import React from 'react';import {createRoot} from 'react-dom/client';
      import {EmailPanel,DownloadData} from ${src("components/AccountData.tsx")};
      export {React,createRoot};
      export function Harness(){return <><EmailPanel/><DownloadData/></>}
    `,
    fetch: handler,
  })
}
const field = (name: string) => document.querySelector<HTMLInputElement>(`input[name="${name}"]`)!
const notes = () => [...document.querySelectorAll('[role="status"], [role="alert"]')].map((item) => item.textContent).join(" ")

test("trocar o e-mail pede a senha, mostra o erro da API e depois o endereço novo", async (t) => {
  const sent: any[] = []
  const ui = await open(t, (path, options) => {
    assert.equal(path, "/api/me/email")
    sent.push(JSON.parse(options.body))
    return sent.length === 1 ? Response.json({ detail: "A senha não confere." }, { status: 400 }) : Response.json({ email: "nova@example.invalid" })
  })
  assert.deepEqual(ui.log, [], "nada é pedido ao abrir")
  await ui.click(ui.button("Trocar e-mail")!)
  assert.ok(field("password").required && field("email").required && field("password").type === "password")
  const submit = async (password: string) => {
    field("email").value = "nova@example.invalid"
    field("password").value = password
    await ui.act(async () => { document.querySelector("form")!.dispatchEvent(new ui.dom.window.Event("submit", { bubbles: true, cancelable: true })) })
    await ui.settle()
  }
  await submit("errada")
  assert.ok(/A senha não confere/.test(notes()) && field("email").value === "nova@example.invalid", "o que foi digitado continua lá")
  await submit("certa-1234")
  assert.deepEqual(sent, [{ email: "nova@example.invalid", password: "errada" }, { email: "nova@example.invalid", password: "certa-1234" }])
  assert.match(notes(), /nova@example\.invalid/)
  assert.ok(!field("password"), "o formulário fecha e a senha sai da tela")
})

test("baixar os dados salva o arquivo da API, e uma falha vira aviso em vez de arquivo", async (t) => {
  let fail = true
  const ui = await open(t, (path) => {
    assert.equal(path, "/api/me/export")
    return fail ? Response.json({ detail: "Sessão expirada. Entre novamente." }, { status: 401 }) : Response.json({ account: { name: "Ana" } })
  })
  const saved: { name: string; blob: Blob }[] = []
  let blob: Blob
  t.mock.method(URL, "createObjectURL", (value: Blob) => { blob = value; return "blob:teste" })
  const revoked = t.mock.method(URL, "revokeObjectURL", () => undefined)
  ui.dom.window.HTMLAnchorElement.prototype.click = function (this: HTMLAnchorElement) { saved.push({ name: this.download, blob }) }
  await ui.click(ui.button("Baixar meus dados")!)
  await ui.settle()
  assert.ok(saved.length === 0 && /Sessão expirada/.test(notes()))
  fail = false
  await ui.click(ui.button("Baixar meus dados")!)
  await ui.settle()
  assert.equal(saved[0].name, "gamecompass-meus-dados.json")
  assert.deepEqual(JSON.parse(await saved[0].blob.text()), { account: { name: "Ana" } })
  assert.equal(revoked.mock.callCount(), 1)
})
