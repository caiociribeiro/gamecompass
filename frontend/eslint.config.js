// Aponta erros que o TypeScript não pega: promessas esquecidas, regras dos hooks e acessibilidade.
// Estilo de escrita fica de fora de propósito.
import js from "@eslint/js"
import jsxA11y from "eslint-plugin-jsx-a11y"
import reactHooks from "eslint-plugin-react-hooks"
import globals from "globals"
import tseslint from "typescript-eslint"

export default tseslint.config(
  // tests/reference é o motor antigo congelado; não se edita.
  { ignores: ["dist/", "node_modules/", "test-results/", "playwright-report/", "tests/reference/"] },
  { linterOptions: { reportUnusedDisableDirectives: "error" } },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    extends: [reactHooks.configs.flat["recommended-latest"], jsxA11y.flatConfigs.recommended],
    languageOptions: { globals: globals.browser, parserOptions: { project: "./tsconfig.json", tsconfigRootDir: import.meta.dirname } },
    rules: {
      "react-hooks/exhaustive-deps": "error",
      // Três regras do preset existem para o React Compiler, que o projeto não usa. Aqui só pediriam reescritas
      // de código que funciona (memorização manual, estado ajustado em efeito, ref lida ao desenhar).
      "react-hooks/preserve-manual-memoization": "off",
      "react-hooks/set-state-in-effect": "off",
      "react-hooks/refs": "off",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": ["error", { checksVoidReturn: { attributes: false } }],
      eqeqeq: ["error", "always", { null: "ignore" }],
    },
  },
  {
    // Testes e ferramentas: simulam respostas e objetos do navegador, então `any` é aceitável.
    files: ["tests/**", "e2e/**", "perf/**", "scripts/**", "*.config.{js,ts}"],
    languageOptions: { globals: { ...globals.node, ...globals.browser } },
    rules: { "@typescript-eslint/no-explicit-any": "off" },
  },
)
