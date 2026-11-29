// Endereço da sua API (o uvicorn precisa estar rodando)
const API_URL = "http://127.0.0.1:8000/feedback";

const form = document.getElementById("form");
const campo = document.getElementById("comentario");
const contador = document.getElementById("contador");
const botao = document.getElementById("botao");
const erro = document.getElementById("erro");
const resultado = document.getElementById("resultado");

campo.addEventListener("input", () => {
  contador.textContent = `${campo.value.length} / 2000`;
});

form.addEventListener("submit", async (evento) => {
  evento.preventDefault(); // impede o navegador de recarregar a página

  const texto = campo.value.trim();
  erro.hidden = true;
  resultado.hidden = true;

  if (texto.length < 2) {
    mostrarErro("Escreva pelo menos 2 caracteres.");
    return;
  }

  botao.disabled = true;
  botao.textContent = "Analisando…";

  try {
    const resposta = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comentario: texto }), // o nome do campo é o que a API espera
    });

    if (!resposta.ok) {
      throw new Error(`A API respondeu com erro ${resposta.status}.`);
    }

    mostrarResultado(await resposta.json());
  } catch (e) {
    // TypeError = a requisição nem chegou (API fora do ar ou CORS bloqueado)
    mostrarErro(
      e instanceof TypeError
        ? "Não consegui falar com a API. Confira se o servidor está rodando em http://127.0.0.1:8000 e se o CORS está liberado."
        : e.message
    );
  } finally {
    botao.disabled = false;
    botao.textContent = "Analisar comentário";
  }
});

function mostrarResultado(dados) {
  // textContent (e não innerHTML) trata o texto como texto puro, sem executar HTML
  const sentimento = dados.sentimento;
  resultado.dataset.sentimento = sentimento;
  document.getElementById("sentimento").textContent =
    sentimento.charAt(0).toUpperCase() + sentimento.slice(1);
  document.getElementById("resumo").textContent = dados.resumo;
  document.getElementById("revisao").textContent = dados.precisa_revisao
    ? "Marcado para revisão da equipe."
    : "Não precisa de revisão.";
  resultado.hidden = false;
}

function mostrarErro(mensagem) {
  erro.textContent = mensagem;
  erro.hidden = false;
}