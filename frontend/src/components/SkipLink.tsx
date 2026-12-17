import type { MouseEvent } from "react"

const CONTENT_ID = "conteudo"

/** Marca a região principal da página, para onde o atalho leva. Use em um único <main> por tela. */
export const mainContent = { id: CONTENT_ID, tabIndex: -1 }

/** Primeiro item do Tab em toda página; só aparece quando recebe o foco. */
export function SkipLink() {
  const skip = (event: MouseEvent) => {
    // Sem mudar o endereço: o #conteudo criaria uma entrada a mais no histórico do navegador.
    event.preventDefault()
    const main = document.getElementById(CONTENT_ID)
    main?.focus()
    main?.scrollIntoView?.()
  }
  return <a className="skip-link" href={`#${CONTENT_ID}`} onClick={skip}>Pular para o conteúdo</a>
}
