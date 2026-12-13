import assert from "node:assert/strict"
import { test } from "node:test"
import { calculationProfile } from "../src/lib/calculation.ts"
import { apiPost } from "../src/lib/api.ts"
import { compatibilityBadge, compatibilityLabel } from "../src/lib/recommend.ts"
import type { UserProfile } from "../src/types.ts"

const user: UserProfile = { id: "fixture", name: "Fixture",
  genres: ["RPG", "Puzzle"], themes: ["Fantasia"], anchorIds: ["3", "1", "2"],
  hardware: { cpuId: "CPU fixture", gpuId: "GPU fixture", ramGb: 16, os: "Windows", windowsVersion: "11" } }

test("o corpo de cálculo contém identidades e preferências, sem conta ou pontuações", () => {
  const profile = { ...user, hardware: { ...user.hardware!, performance_score: 999999, score_version: "inventada" } }
  assert.deepEqual(calculationProfile(profile), {
    anchorIds: ["1", "2", "3"], genres: ["Puzzle", "RPG"], themes: ["Fantasia"],
    hardware: { cpuId: "CPU fixture", gpuId: "GPU fixture", ramGb: 16, os: "Windows", windowsVersion: "11" },
  })
  assert.doesNotMatch(JSON.stringify(calculationProfile(profile)), /email|password|performance_score|score_version/)
})

test("reordenar preferências preserva o corpo e trocar hardware altera o cálculo solicitado", () => {
  assert.deepEqual(calculationProfile(user), calculationProfile({ ...user, genres: ["Puzzle", "RPG", "RPG"], anchorIds: ["1", "2", "3"] }))
  assert.notDeepEqual(calculationProfile(user), calculationProfile({ ...user, hardware: { ...user.hardware!, ramGb: 32 } }))
  assert.equal(calculationProfile({ ...user, hardware: { ...user.hardware!, os: "Linux" } }).hardware?.windowsVersion, undefined)
})

test("POST envia JSON e cancelamento e mantém a mensagem de erro da API", async (t) => {
  const controller = new AbortController()
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.match(String(url), /\/recommendations$/)
    assert.equal(options?.method, "POST")
    assert.equal(options?.signal, controller.signal)
    assert.equal((options?.headers as Record<string, string>)["Content-Type"], "application/json")
    assert.deepEqual(JSON.parse(options?.body as string), calculationProfile(user))
    return Response.json({ detail: "Selecione novamente seu hardware." }, { status: 422 })
  })
  await assert.rejects(apiPost("/recommendations", calculationProfile(user), controller.signal), /Selecione novamente seu hardware/)
})

test("a apresentação distingue os níveis do servidor e preserva o aviso de estimativa", () => {
  assert.equal(compatibilityLabel({ compatibility: "compatible", meets: "recommended", estimated: true }), "Atende aos recomendados (estimativa)")
  assert.equal(compatibilityLabel({ compatibility: "compatible", meets: "minimum", estimated: false }), "Atende aos mínimos")
  assert.equal(compatibilityLabel({ compatibility: "needs_review", meets: null, estimated: false }), "Validação dos mínimos pendente")
})

test("recomendados ainda sem comparação não levam o selo MÍNIMO", () => {
  const level = (available: boolean, compatibility: "compatible" | "incompatible" | "needs_review") => ({ available, checks: [], compatibility })
  const minimum = (recommended: ReturnType<typeof level>) => ({ compatibility: "compatible" as const, meets: "minimum" as const, estimated: false,
    assessments: { minimum: level(true, "compatible"), recommended } })
  // Steam cita "GTX 1060" sem a memória: a comparação com os recomendados não foi feita.
  const pending = minimum(level(true, "needs_review"))
  assert.equal(compatibilityLabel(pending), "Atende aos mínimos; recomendados a conferir")
  assert.deepEqual(compatibilityBadge(pending), { label: "REC. A CONFERIR", tone: "min" })
  // Abaixo dos recomendados, ou sem recomendados publicados: continua "MÍNIMO".
  for (const recommended of [level(true, "incompatible"), level(false, "needs_review")]) {
    assert.equal(compatibilityLabel(minimum(recommended)), "Atende aos mínimos")
    assert.deepEqual(compatibilityBadge(minimum(recommended)), { label: "MÍNIMO", tone: "min" })
  }
  assert.deepEqual(compatibilityBadge({ compatibility: "compatible", meets: "recommended", estimated: false }), { label: "RECOMENDADO", tone: "ok" })
  assert.deepEqual(compatibilityBadge({ compatibility: "needs_review", meets: null, estimated: false }), { label: "PENDENTE", tone: "pending" })
})
