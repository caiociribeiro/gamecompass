import { Component, type ErrorInfo, type ReactNode } from "react"

/**
 * Última proteção: um erro inesperado ao desenhar (ou uma tela que não pôde ser baixada) mostra um aviso com saída,
 * em vez de deixar a página em branco. Fica fora do roteador e dos contextos, então só usa HTML comum.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: unknown, info: ErrorInfo) {
    console.error("Erro ao desenhar a tela:", error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="page narrow stack" role="alert">
        <h1>Algo deu errado nesta tela</h1>
        <p className="lede">
          Pode ter sido uma falha de conexão ou uma atualização do site. O que já estava salvo não foi perdido.
        </p>
        <div className="row">
          <button type="button" className="btn" onClick={() => window.location.reload()}>Recarregar a página</button>
          <a className="btn ghost" href="/">Ir para o início</a>
        </div>
      </main>
    )
  }
}
