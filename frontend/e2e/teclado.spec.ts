import { expect, test } from "@playwright/test"

// O que só um navegador de verdade mostra: para onde o Tab vai e o que os rodapés fixos cobrem.
// Usa o modo visitante, então não cria nada no banco.

for (const [screen, size] of [["computador", { width: 1280, height: 800 }], ["celular", { width: 375, height: 740 }]] as const) {
  test(`uso só com o teclado, em tela de ${screen}`, async ({ page, request }) => {
    const health = await request.get("/api/hardware").catch(() => null)
    // No CI a pilha é obrigatória: pular deixaria o resultado verde sem ter testado nada.
    test.skip(!process.env.CI && !health?.ok(), "Suba a pilha local antes: docker compose up -d neo4j api e npm run dev.")
    await page.setViewportSize(size)
    await page.goto("/")

    await test.step("o primeiro Tab mostra o atalho para o conteúdo", async () => {
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
      await page.keyboard.press("Tab")
      await expect(page.getByRole("link", { name: "Pular para o conteúdo" })).toBeFocused()
      await page.keyboard.press("Enter")
      await page.keyboard.press("Tab")
      await expect(page.getByRole("link", { name: "Começar o cadastro" })).toBeFocused()
    })

    await page.evaluate(() => localStorage.setItem("gamecompass.visitante.v1",
      JSON.stringify({ genres: ["RPG"], themes: ["Fantasia"], anchorIds: [], hardware: null })))
    await page.goto("/app/hardware")

    await test.step("as setas escolhem a peça, e a opção marcada nunca fica coberta", async () => {
      await page.getByRole("combobox", { name: "Processador" }).focus()
      await page.keyboard.type("ryzen 5")
      const marked = page.getByRole("option", { selected: true })
      const covered = () => marked.evaluate((option) => {
        const { left, top, bottom } = option.getBoundingClientRect()
        return [top + 2, bottom - 2].some((y) => !option.contains(document.elementFromPoint(left + 20, y)))
      })
      const total = await page.getByRole("option").count()
      for (let step = 0; step < total * 2; step++) {
        await page.keyboard.press(step < total ? "ArrowDown" : "ArrowUp")
        expect(await covered(), `opção coberta no passo ${step}`).toBe(false)
      }
      const name = await marked.locator("strong").innerText()
      await page.keyboard.press("Enter")
      await expect(page.locator(".picked strong").first()).toHaveText(name)
    })

    await test.step("o Tab segue para a placa de vídeo e depois sai dela, fechando a lista", async () => {
      await page.keyboard.press("Tab")
      await expect(page.getByRole("combobox", { name: "Placa de vídeo" })).toBeFocused()
      await expect(page.getByRole("listbox")).toBeVisible()
      await page.keyboard.press("Tab")
      await expect(page.getByRole("listbox")).toHaveCount(0)
      await expect(page.getByRole("button", { name: "2 GB", exact: true })).toBeFocused()
    })

    await test.step("o menu aberto segura o foco, e o Esc o devolve", async () => {
      const toggle = page.getByRole("button", { name: "Abrir menu das fases" })
      await toggle.click()
      const menu = page.getByRole("dialog", { name: "Menu das fases" })
      for (let step = 0; step < 14; step++) {
        await page.keyboard.press(step < 8 ? "Tab" : "Shift+Tab")
        await expect(menu.locator(":focus")).toHaveCount(1)
      }
      await page.keyboard.press("Escape")
      await expect(toggle).toBeFocused()
    })
  })
}
