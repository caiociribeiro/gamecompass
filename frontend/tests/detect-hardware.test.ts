// Detecção do computador pelo navegador: textos de WebGL reais de cada navegador e sistema contra o catálogo.
import test from "node:test"
import assert from "node:assert/strict"
import { matchGpu, osFrom, rendererDevice, windowsVersionFrom } from "../src/lib/detectHardware.ts"

const part = (name: string) => ({ id: name, name, vendor: name.split(" ")[0], performance_score: 10, score_version: "manual_v1" })
const gpus = [
  "NVIDIA GeForce RTX 3060 12GB", "NVIDIA GeForce RTX 3060 8GB", "NVIDIA GeForce RTX 3060 Ti 8GB",
  "NVIDIA GeForce GTX 1060 3GB", "NVIDIA GeForce GTX 1060 6GB", "NVIDIA GeForce RTX 4070 Ti 12GB", "NVIDIA GeForce RTX 4070 Ti SUPER 16GB",
  "NVIDIA GeForce GTX 1650 4GB", "NVIDIA GeForce GT 1030 DDR4 2GB", "NVIDIA GeForce GT 1030 GDDR5 2GB",
  "AMD Radeon RX 580 4GB", "AMD Radeon RX 580 8GB", "AMD Radeon RX 5700 8GB", "AMD Radeon RX 5700 XT",
  "Intel HD Graphics 630", "Intel UHD Graphics 630", "NVIDIA GeForce GTX 580 1.5GB",
].map(part)
const names = (result: ReturnType<typeof matchGpu>) => result.status === "found" ? result.options.map((gpu) => gpu.name) : result.status

test("o invólucro do ANGLE, o código do dispositivo e os sufixos do driver saem do nome", () => {
  assert.equal(rendererDevice("ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002503) Direct3D11 vs_5_0 ps_5_0, D3D11)"), "NVIDIA GeForce RTX 3060")
  assert.equal(rendererDevice("ANGLE (NVIDIA Corporation, NVIDIA GeForce GTX 1060 6GB/PCIe/SSE2, OpenGL 4.5.0)"), "NVIDIA GeForce GTX 1060 6GB")
  assert.equal(rendererDevice("AMD Radeon RX 580 Series (polaris10, LLVM 15.0.7, DRM 3.49)"), "AMD Radeon RX 580 Series (polaris10, LLVM 15.0.7, DRM 3.49)")
})

test("modelo único é escolhido; Ti e SUPER não viram o modelo base, nem o contrário", () => {
  assert.deepEqual(names(matchGpu("ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 (0x00001F82) Direct3D11 vs_5_0 ps_5_0, D3D11)", gpus)), ["NVIDIA GeForce GTX 1650 4GB"])
  assert.deepEqual(names(matchGpu("ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Ti (0x00002489) Direct3D11 vs_5_0 ps_5_0, D3D11)", gpus)), ["NVIDIA GeForce RTX 3060 Ti 8GB"])
  assert.deepEqual(names(matchGpu("NVIDIA GeForce RTX 4070 Ti SUPER", gpus)), ["NVIDIA GeForce RTX 4070 Ti SUPER 16GB"])
  assert.deepEqual(names(matchGpu("ANGLE (AMD, AMD Radeon RX 5700 XT Direct3D11 vs_5_0 ps_5_0, D3D11)", gpus)), ["AMD Radeon RX 5700 XT"])
  assert.deepEqual(names(matchGpu("AMD Radeon RX 5700", gpus)), ["AMD Radeon RX 5700 8GB"])
  // Ti que o catálogo não tem não vira o modelo base.
  assert.equal(names(matchGpu("NVIDIA GeForce RTX 3080 Ti", gpus)), "unknown")
})

test("versões de memória ficam para a pessoa, a menos que o navegador diga a memória", () => {
  assert.deepEqual(names(matchGpu("ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002503) Direct3D11 vs_5_0 ps_5_0, D3D11)", gpus)),
    ["NVIDIA GeForce RTX 3060 12GB", "NVIDIA GeForce RTX 3060 8GB"])
  assert.deepEqual(names(matchGpu("ANGLE (NVIDIA Corporation, NVIDIA GeForce GTX 1060 6GB/PCIe/SSE2, OpenGL 4.5.0)", gpus)), ["NVIDIA GeForce GTX 1060 6GB"])
  assert.deepEqual(names(matchGpu("ANGLE (AMD, AMD Radeon RX 580 Series (radeonsi, polaris10, LLVM 15.0.7), OpenGL 4.6)", gpus)),
    ["AMD Radeon RX 580 4GB", "AMD Radeon RX 580 8GB"])
  assert.deepEqual(names(matchGpu("NVIDIA GeForce GT 1030", gpus)), ["NVIDIA GeForce GT 1030 DDR4 2GB", "NVIDIA GeForce GT 1030 GDDR5 2GB"])
})

test("integradas da Intel: UHD não vira HD", () => {
  assert.deepEqual(names(matchGpu("ANGLE (Intel, Mesa Intel(R) UHD Graphics 630 (CFL GT2), OpenGL 4.6)", gpus)), ["Intel UHD Graphics 630"])
  assert.deepEqual(names(matchGpu("ANGLE (Intel, Intel(R) HD Graphics 630 (0x00005912) Direct3D11 vs_5_0 ps_5_0, D3D11)", gpus)), ["Intel HD Graphics 630"])
})

test("notebook, nome genérico, renderizador por software e ausência não preenchem nada", () => {
  assert.equal(names(matchGpu("ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Laptop GPU (0x00002560) Direct3D11 vs_5_0 ps_5_0, D3D11)", gpus)), "notebook")
  assert.equal(names(matchGpu("NVIDIA GeForce GTX 1060 with Max-Q Design", gpus)), "notebook")
  assert.equal(names(matchGpu("Radeon R9 200 Series, or similar", gpus)), "unknown")  // Firefox
  assert.equal(names(matchGpu("ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)", gpus)), "none")
  assert.equal(names(matchGpu("llvmpipe (LLVM 15.0.7, 256 bits)", gpus)), "none")
  assert.equal(names(matchGpu(null, gpus)), "none")
  // "580" sozinho não basta para a GTX 580 nem para a RX 580.
  assert.equal(names(matchGpu("Some GPU 580", gpus)), "unknown")
})

test("sistema e versão do Windows", () => {
  assert.equal(osFrom("Windows", ""), "Windows")
  assert.equal(osFrom(undefined, "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"), "Windows")
  assert.equal(osFrom(undefined, "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"), "Linux")
  assert.equal(osFrom("macOS", ""), "macOS")
  assert.equal(osFrom(undefined, "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"), "macOS")
  assert.equal(osFrom("Android", "Mozilla/5.0 (Linux; Android 14)"), null)
  assert.equal(osFrom("Chrome OS", "Mozilla/5.0 (X11; CrOS x86_64 14541.0.0)"), null)
  assert.equal(windowsVersionFrom("15.0.0"), "11")
  assert.equal(windowsVersionFrom("13.0.0"), "11")
  assert.equal(windowsVersionFrom("10.0.0"), "10")
  assert.equal(windowsVersionFrom("0.3.0"), null)  // Windows 7 ou 8
  assert.equal(windowsVersionFrom(undefined), null)
})

test("placas de notebook e integrados do catálogo são reconhecidos; fora dele, o aviso de notebook continua", () => {
  const withLaptops = [...gpus, ...["NVIDIA GeForce RTX 4060 Laptop GPU 8GB", "NVIDIA GeForce RTX 3050 Laptop GPU 4GB",
    "NVIDIA GeForce RTX 3050 Laptop GPU 6GB", "Intel Iris Xe Graphics 96EU", "Intel Iris Xe Graphics 80EU", "AMD Radeon 780M"].map(part)]
  assert.deepEqual(names(matchGpu("ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Laptop GPU (0x000028A0) Direct3D11 vs_5_0 ps_5_0, D3D11)", withLaptops)),
    ["NVIDIA GeForce RTX 4060 Laptop GPU 8GB"])
  // A de notebook não vira a de desktop com o mesmo número, nem o contrário.
  assert.deepEqual(names(matchGpu("NVIDIA GeForce RTX 3060", withLaptops)), ["NVIDIA GeForce RTX 3060 12GB", "NVIDIA GeForce RTX 3060 8GB"])
  // O driver não diz a memória nem o número de unidades: a pessoa escolhe a versão.
  assert.deepEqual(names(matchGpu("NVIDIA GeForce RTX 3050 Laptop GPU", withLaptops)),
    ["NVIDIA GeForce RTX 3050 Laptop GPU 4GB", "NVIDIA GeForce RTX 3050 Laptop GPU 6GB"])
  assert.deepEqual(names(matchGpu("ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (RPL-U), OpenGL 4.6)", withLaptops)),
    ["Intel Iris Xe Graphics 96EU", "Intel Iris Xe Graphics 80EU"])
  assert.deepEqual(names(matchGpu("AMD Radeon 780M Graphics", withLaptops)), ["AMD Radeon 780M"])
  assert.equal(names(matchGpu("NVIDIA GeForce RTX 4090 Laptop GPU", withLaptops)), "notebook")
})

