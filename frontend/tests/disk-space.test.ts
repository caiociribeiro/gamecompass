// Espaço em disco lido do texto de requisitos da Steam, nas formas que aparecem no catálogo.
import assert from "node:assert/strict"
import { test } from "node:test"
import { diskSpace } from "../src/lib/diskSpace.ts"

test("lê as formas do catálogo em português e em inglês", () => {
  assert.equal(diskSpace("Mínimos:\nMemória: 12 GB de RAM\nEspaço no disco: Requer 70 GB de espaço livre\nNotas adicionais: SSD"), "70 GB")
  assert.equal(diskSpace("Espaço no disco: Requer 500 MB de espaço livre"), "500 MB")
  assert.equal(diskSpace("Espaço no disco: Requer 60 SSD GB de espaço livre"), "60 GB")
  assert.equal(diskSpace("Hard Drive: 25 GB available space (Euro Truck Simulator 2 base game)"), "25 GB")
  assert.equal(diskSpace("Hard Disk Space: 500MB"), "500 MB")
  assert.equal(diskSpace("Hard Drive:2.5 GB HD space"), "2,5 GB")
})

test("RAM, memória de vídeo e notas não são confundidas com espaço em disco", () => {
  assert.equal(diskSpace("Memória: 8 GB de RAM\nPlaca gráfica: GTX 1060 6GB"), null)
  assert.equal(diskSpace("Notas adicionais: ~2GB for each localized language"), null)
  assert.equal(diskSpace(null), null)
})
