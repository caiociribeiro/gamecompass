// Todos os estilos aqui, nesta ordem: as telas são carregadas aos poucos, e sem isto a ordem (que decide empates
// entre regras) dependeria do caminho da pessoa pelo site.
import "./styles/public.css"
import "./styles/results.css"
import "./styles/start.css"
import "./styles/global.css"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter } from "react-router-dom"
import { App } from "./App"
import { ErrorBoundary } from "./components/ErrorBoundary"
import { SessionProvider } from "./context/SessionContext"
import { CatalogProvider } from "./context/CatalogContext"
import { SoundProvider } from "./context/SoundContext"

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
    <BrowserRouter>
      <SoundProvider>
        <SessionProvider>
          <CatalogProvider>
            <App />
          </CatalogProvider>
        </SessionProvider>
      </SoundProvider>
    </BrowserRouter>
    </ErrorBoundary>
  </StrictMode>,
)
