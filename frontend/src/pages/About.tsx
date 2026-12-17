import "../styles/public.css"
import { Link } from "react-router-dom"
import { PageHeader } from "../components/PageHeader"

export function About() {
  return (
    <div className="page narrow">
      <PageHeader
        eyebrow="Sobre"
        title="GameCompass conectado"
        lede="Jogos, CPUs e GPUs lidos do catálogo do GameCompass no Neo4j."
      />
      <div className="about-panels">
        <section className="panel">
          <h2>Dados dos jogos</h2>
          <p>
          Pesquise seus jogos pelo nome e escolha suas âncoras. O catálogo do GameCompass reúne 250 jogos, com
          títulos, gêneros gerais e requisitos coletados das páginas da Steam e revisados. Jogos fora do catálogo
          são buscados na Steam, e as capas são carregadas de lá. Categorias de jogabilidade como Plataforma, Roguelike, Tiro e Puzzle são complementadas
          pelo GameCompass. As sugestões são calculadas quando você abre a página de sugestões com o perfil completo.
        </p>
        </section>
        <section className="panel">
          <h2>Preços</h2>
          <p>
          Comparamos Steam, Epic Games, GOG, Nuuvem e Battle.net, duas vezes por dia, com os dados do{" "}
          <a href="https://isthereanydeal.com/" target="_blank" rel="noreferrer">IsThereAnyDeal</a>, um serviço
          independente sem ligação com o GameCompass. Cupons não entram na conta, e vale sempre o preço que a loja
          mostrar. O preço não muda a afinidade.
        </p>
        </section>
        <section className="panel">
          <h2>Hardware</h2>
          <p>
          Escolha seu processador e sua placa de vídeo no catálogo. A comparação mostra se cada componente
          atende aos requisitos mínimos ou recomendados e sugere uma substituição quando há um requisito
          não atendido, com outras opções de fabricantes quando disponíveis. Informe também a RAM e
          o sistema operacional do computador.
        </p>
        </section>
        <section className="panel">
          <h2>Afinidade e validação</h2>
          <p>
          Cada jogo é comparado individualmente com suas âncoras e mostra quais características compartilha
          com elas. Ao mudar suas preferências, solicite uma nova busca. Requisitos ainda
          não identificados ficam pendentes. A comparação de hardware é uma aproximação do protótipo e
          não prevê FPS. No Windows, consideramos a versão principal informada no perfil.
        </p>
        </section>
        <section className="panel">
          <h2>Conta e perfil</h2>
          <p>
          A conta, o perfil e a configuração do computador ficam salvos no servidor e acompanham você em
          qualquer navegador. Esta é uma interface de teste do TCC, sem recuperação de senha por e-mail.
          Contas sem uso por 24 meses são apagadas. Veja a <Link to="/privacidade">política de privacidade</Link>.
        </p>
        </section>
      </div>
    </div>
  )
}
