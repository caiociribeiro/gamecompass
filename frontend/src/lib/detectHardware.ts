// Detecção do computador pelo navegador, para pré-preencher a Fase 3.
// O navegador revela pouco: a placa de vídeo (pelo WebGL, nem sempre) e o sistema. O processador não aparece,
// e a memória vem arredondada e limitada; por isso essas duas ficam para a pessoa escolher.
import type { OperatingSystem, Part, WindowsVersion } from "../types"

/** Palavras que mudam o modelo: se o navegador mostrou uma delas, o modelo do catálogo precisa ter também. */
const MODIFIERS = new Set(["ti", "super", "xt", "xtx", "gre", "laptop", "mobile", "max-q", "maxq"])
const NOTEBOOK = new Set(["laptop", "mobile", "max-q", "maxq"])
const VENDORS = new Set(["amd", "ati", "nvidia", "intel", "corporation", "inc"])
/** Renderizadores por software: não dizem nada sobre a placa. */
const SOFTWARE = /swiftshader|llvmpipe|softpipe|software|microsoft basic render/i
// Variantes do mesmo modelo: memória, tipo de memória e, nos integrados Intel, o número de unidades (EU).
const VARIANT = /^(\d+(\.\d+)?(gb|mb)|g?ddr\d|\d+eus?)$/

export type GpuDetection =
  | { status: "none" }
  | { status: "notebook"; renderer: string }
  | { status: "unknown"; renderer: string }
  | { status: "found"; renderer: string; options: Part[] }

export type BrowserHardware = {
  gpu: GpuDetection
  os: OperatingSystem | null
  windowsVersion: WindowsVersion | null
  /** Memória arredondada que o navegador informa (versões antigas do Chrome param em 8); só serve de dica. */
  memoryHintGb: number | null
}

function tokens(text: string) {
  return text.toLowerCase().replace(/\((r|tm)\)|®|™/g, " ").split(/[^a-z0-9.\-]+/).filter(Boolean)
}

/** Tira o invólucro do ANGLE, o código do dispositivo e os sufixos do driver; sobra o nome da placa. */
export function rendererDevice(renderer: string) {
  let text = renderer.trim()
  const angle = /^ANGLE \((.*)\)$/i.exec(text)
  if (angle) {
    const parts = angle[1].split(", ")
    text = parts.length >= 2 ? parts[1] : parts[0]
  }
  return text.replace(/\(0x[0-9a-f]+\)/gi, " ").split("/")[0].replace(/\s+(Direct3D|OpenGL|Vulkan|Metal).*$/i, "").trim()
}

const modelTokens = (name: string) => tokens(name).filter((token) => !VARIANT.test(token) && !VENDORS.has(token))

/** Compara o nome que o navegador deu com o catálogo. Devolve as versões do modelo encontrado. */
export function matchGpu(renderer: string | null, gpus: Part[]): GpuDetection {
  if (!renderer || SOFTWARE.test(renderer)) return { status: "none" }
  const device = rendererDevice(renderer)
  const seen = new Set(tokens(device).filter((token) => !VENDORS.has(token)))
  const notebook = [...seen].some((token) => NOTEBOOK.has(token))
  const modifiers = [...seen].filter((token) => MODIFIERS.has(token))
  let best: Part[] = []
  let bestSize = 0
  for (const gpu of gpus) {
    const model = modelTokens(gpu.name)
    if (!model.length || !model.every((token) => seen.has(token))) continue
    if (!modifiers.every((token) => model.includes(token))) continue
    if (model.length > bestSize) { best = [gpu]; bestSize = model.length }
    else if (model.length === bestSize) best.push(gpu)
  }
  // Modelos diferentes empatados (nome genérico demais): melhor não chutar.
  const models = new Set(best.map((gpu) => modelTokens(gpu.name).join(" ")))
  // Placa de notebook que o catálogo ainda não tem: o aviso explica por que nada foi preenchido.
  if (!best.length || models.size > 1) return { status: notebook ? "notebook" : "unknown", renderer: device }
  // Se o navegador disse a memória da placa (ex.: "GTX 1060 6GB"), ela escolhe a versão.
  const memory = [...seen].filter((token) => /^\d+(\.\d+)?(gb|mb)$/.test(token))
  const exact = best.filter((gpu) => memory.some((token) => tokens(gpu.name).includes(token)))
  return { status: "found", renderer: device, options: exact.length ? exact : best }
}

type UaData = { platform?: string; getHighEntropyValues?: (hints: string[]) => Promise<{ platformVersion?: string }> }

/** Sistema pelo Client Hints quando há; senão pelo user agent. */
export function osFrom(platform: string | undefined, userAgent: string): OperatingSystem | null {
  const text = `${platform ?? ""} ${userAgent}`
  if (/android|cros|iphone|ipad/i.test(text)) return null
  if (/windows/i.test(text)) return "Windows"
  if (/mac ?os|macintosh/i.test(text)) return "macOS"
  if (/linux/i.test(text)) return "Linux"
  return null
}

/** No Chrome e no Edge, platformVersion 13 ou mais é o Windows 11; de 1 a 10, o Windows 10; 0 é anterior. */
export function windowsVersionFrom(platformVersion: string | undefined): WindowsVersion | null {
  const major = Number((platformVersion ?? "").split(".")[0])
  if (!platformVersion || Number.isNaN(major) || major < 1) return null
  return major >= 13 ? "11" : "10"
}

function webglRenderer(): string | null {
  try {
    const canvas = document.createElement("canvas")
    const gl = (canvas.getContext("webgl") || canvas.getContext("experimental-webgl")) as WebGLRenderingContext | null
    if (!gl) return null
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    const value = info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)
    gl.getExtension("WEBGL_lose_context")?.loseContext()
    return typeof value === "string" && value.trim() ? value : null
  } catch {
    return null
  }
}

/** Lê o que o navegador informa. Nada sai do navegador. */
export async function detectBrowserHardware(gpus: Part[]): Promise<BrowserHardware> {
  const nav = navigator as Navigator & { userAgentData?: UaData; deviceMemory?: number }
  const os = osFrom(nav.userAgentData?.platform, nav.userAgent)
  let windowsVersion: WindowsVersion | null = null
  if (os === "Windows" && nav.userAgentData?.getHighEntropyValues) {
    try {
      windowsVersion = windowsVersionFrom((await nav.userAgentData.getHighEntropyValues(["platformVersion"])).platformVersion)
    } catch {
      windowsVersion = null
    }
  }
  const memory = typeof nav.deviceMemory === "number" && nav.deviceMemory > 0 ? nav.deviceMemory : null
  return { gpu: matchGpu(webglRenderer(), gpus), os, windowsVersion, memoryHintGb: memory }
}
