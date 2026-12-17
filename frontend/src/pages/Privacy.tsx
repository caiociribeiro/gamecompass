import { Link } from "react-router-dom"
import { Logo } from "../components/Logo"
import { PageHeader } from "../components/PageHeader"
import { mainContent } from "../components/SkipLink"
import { CONTACT } from "../data/contact"
import "../styles/public.css"

/** Política de privacidade. Cada prazo aqui existe no código: ao mudar um, mude o outro
 *  (contas: scripts/purge_old_data.py; histórico: KEEP_RUNS; sessão: SESSION_DAYS; registros: docker-compose.yml). */
export function Privacy() {
  const contact = CONTACT.email
    ? <a href={`mailto:${CONTACT.email}`}>{CONTACT.email}</a>
    : null
  return (
    <div className="public">
      <header className="topbar">
        <Logo />
        <nav><Link to="/">Início</Link></nav>
      </header>
      <main className="page narrow privacy" {...mainContent}>
        <PageHeader
          eyebrow="Atualizada em 17 de dezembro de 2026"
          title="Política de privacidade"
          lede="Quais dados o GameCompass usa, para quê, por quanto tempo e como você pode apagá-los."
        />

        <section className="panel">
          <h2>O essencial</h2>
          <ul>
            <li>O GameCompass é só para maiores de 18 anos.</li>
            <li>Não há anúncios, rastreadores nem venda de dados.</li>
            <li>Dá para usar sem conta. Com conta, você pode excluí-la quando quiser.</li>
          </ul>
        </section>

        <section className="panel">
          <h2>Quem responde pelos dados</h2>
          {contact
            ? <p>{CONTACT.responsible}. Dúvidas e pedidos sobre seus dados: {contact}.</p>
            : <p>O GameCompass está em fase de testes, e o contato ainda não foi publicado.</p>}
        </section>

        <section className="panel">
          <h2>Com conta</h2>
          <ul>
            <li><b>Nome, e-mail e senha:</b> para criar sua conta e entrar nela. Da senha, guardamos só um código gerado a partir dela, nunca o texto.</li>
            <li><b>Declaração de 18 anos:</b> guardamos a data em que você a fez.</li>
            <li><b>Gêneros, temáticas, jogos âncora, computador e personagem:</b> para calcular as sugestões e mostrar seu perfil.</li>
            <li><b>Jogos que você abriu, curtiu, não curtiu ou quer jogar:</b> para ajustar as sugestões e montar suas listas.</li>
            <li><b>Suas últimas 20 sugestões:</b> para mostrar o histórico na página Conta.</li>
          </ul>
          <p>Usamos esses dados para prestar o serviço que você pediu ao criar a conta (LGPD, art. 7º, V).</p>
        </section>

        <section className="panel">
          <h2>Sem conta</h2>
          <p>
            Suas escolhas ficam guardadas só no seu navegador. Elas são enviadas ao servidor para calcular as sugestões
            e as comparações, mas não são gravadas no nosso banco de dados. Sair do modo visitante apaga tudo do navegador.
          </p>
        </section>

        <section className="panel">
          <h2>Em qualquer visita</h2>
          <ul>
            <li>
              <b>Endereço IP e páginas acessadas:</b> ficam nos registros do servidor, para segurança e correção de
              falhas (LGPD, art. 7º, IX). Também limitamos tentativas de entrada e cadastro por endereço.
            </li>
            <li>
              <b>Cookie de sessão:</b> existe só para manter você na conta. Não usamos outros cookies. O navegador também
              guarda a preferência de som e avisos já vistos.
            </li>
          </ul>
        </section>

        <section className="panel">
          <h2>Quem mais recebe dados</h2>
          <ul>
            <li>
              <b>Steam:</b> as capas dos jogos vêm direto dos servidores da Steam, que podem ficar fora do Brasil e recebem
              seu endereço IP. Quando você procura um jogo fora do catálogo, nosso servidor envia à Steam o texto
              da busca, sem dizer quem pesquisou.
            </li>
            <li><b>IsThereAnyDeal:</b> fornece os preços ao nosso servidor. Não recebe nenhum dado seu.</li>
            <li><b>Lojas:</b> se você abrir um link de loja, vale a política de privacidade dela.</li>
          </ul>
        </section>

        <section className="panel">
          <h2>Por quanto tempo</h2>
          <ul>
            <li><b>Conta e tudo o que é dela:</b> até você excluí-la, ou depois de 24 meses sem entrar. Não enviamos aviso antes.</li>
            <li><b>Sessão:</b> 7 dias; depois é preciso entrar de novo.</li>
            <li><b>Contagem de tentativas de entrada e cadastro:</b> até 1 hora de validade, sem o e-mail nem o IP em texto.</li>
            <li><b>Registros do servidor:</b> os mais antigos são apagados quando atingem o limite de tamanho.</li>
            <li>
              <b>Cópias de segurança:</b> feitas uma vez por dia e apagadas depois de 30 dias. Uma conta excluída ainda fica nas cópias antigas até lá. Para ela
              não voltar ao site se a cópia for usada, guardamos por 24 meses só um código aleatório e a data da exclusão.
            </li>
          </ul>
        </section>

        <section className="panel">
          <h2>Seus direitos</h2>
          <ul>
            <li><b>Corrigir:</b> nome, e-mail e senha mudam na página Conta; o perfil de jogo, nas fases.</li>
            <li><b>Receber uma cópia:</b> a página Conta tem “Baixar meus dados”, com tudo o que guardamos sobre a sua conta.</li>
            <li><b>Apagar:</b> a página Conta tem “Limpar histórico de jogos” e “Excluir minha conta”. A exclusão vale na hora.</li>
            <li><b>Entender as sugestões:</b> a ficha de cada jogo explica por que ele combina com você.</li>
            <li>
              <b>Se opor a um uso, tirar dúvidas ou fazer outro pedido:</b>{" "}
              {contact ? <>escreva para {contact}.</> : "o canal será publicado junto com o contato."}
            </li>
          </ul>
          <p>
            Você também pode reclamar à{" "}
            <a href="https://www.gov.br/anpd/pt-br" target="_blank" rel="noreferrer">ANPD</a>, a autoridade que fiscaliza a
            proteção de dados no Brasil.
          </p>
        </section>

        <section className="panel">
          <h2>Menores de 18 anos</h2>
          <p>
            O GameCompass não aceita menores de 18 anos, porque o catálogo inclui jogos adultos. Pedimos uma declaração de idade
            antes do uso. Se uma pessoa menor de idade criou uma conta, o responsável pode pedir a exclusão pelo contato desta página.
          </p>
        </section>
      </main>
    </div>
  )
}
