# Política salarial (pretensão em formulários e conversas)

Por que pesquisar: uma pretensão fixa e sem pesquisa pode eliminar a candidatura no filtro de faixa antes de alguém ler o CV. Consultoria e terceirizada costumam pagar abaixo de empresa de produto, e uma faixa "de mercado" copiada de outra vaga pode passar do teto da empresa. Por isso a pretensão é sempre pesquisada por empresa e por tipo de empresa.

Vale para o batalhão, o /apply, o /apply-x4 e qualquer resposta de pretensão em email ou entrevista.

**Todos os valores em reais e dólares deste arquivo são exemplos para calibrar.** Os números mudam por ano, por cidade e por mercado. Troque a tabela de referência (seção 4) pelas medianas das suas próprias pesquisas registradas em `documents/salarios/PESQUISAS.md` e rode de novo `scripts/clt_pj.py` com as premissas atuais.

**O método (classificar, pesquisar, usar a mediana, registrar) vale em qualquer país. A conversão de regime (seção 5, CLT para PJ) é específica do Brasil:** em outro país, troque essa etapa pelo equivalente local (por exemplo empregado e contractor) ou apague a seção, e troque os exemplos de empresas da seção 2 pelos do seu mercado.

## 1. Quando preencher

- Campo opcional: deixar em branco. Se for texto livre e opcional, "a combinar".
- Campo obrigatório: seguir os passos 2 a 4 **antes** de digitar qualquer número. Nunca usar a tabela de referência sem ter feito a pesquisa.
- Nunca informar salário anterior (o emprego anterior não entra em conta nenhuma). Campo de texto: "prefiro tratar na entrevista; pretensão de R$ X". Campo numérico obrigatório: ver "A confirmar" em `documents/applications/RESPOSTAS-CONFIRMADAS.md`.

## 2. Classificar a empresa

| Tipo | Sinais no anúncio ou no site | Exemplos (mercado brasileiro de tecnologia; troque pelos do seu) |
|---|---|---|
| **Consultoria / terceirizada / alocação** | "alocação", "atuar em projetos de clientes", "squad para cliente", outsourcing, fábrica de software, body shop, consultoria, página de "cases" com muitos clientes, contrato vinculado a projeto | CI&T, Stefanini, Capgemini, Accenture, NTT Data, BRQ, Foursys, GFT, Compass UOL, Globant, DB1, FCamara, ilegra, Act Digital, Sonda, Avanade, Keyrus, TIVIT, Programmers, Cast Group, Spread, Zup |
| **Produto** | vende o próprio produto ou serviço; o time trabalha no produto da casa | SaaS, fintech, e-commerce, empresa de software com produto próprio, startup |
| **Internacional (contrato em moeda estrangeira)** | paga em moeda estrangeira; empresa estrangeira ou intermediária de contratação remota que contrata no país do candidato como contractor | empresas estrangeiras e plataformas de contratação remota |

Na dúvida entre consultoria e produto, tratar como consultoria (o erro mais caro é passar do teto e ser cortado no filtro).

## 3. Pesquisa obrigatória (nesta ordem, para até achar)

1. **Faixa no anúncio.** Se houver, usar. Escolher o meio da faixa (consultoria: entre o piso e o meio).
2. **Cache.** Conferir `documents/salarios/PESQUISAS.md`: se a empresa (ou o mesmo tipo e cargo) tem registro com menos de 90 dias, reaproveitar e citar.
3. **Glassdoor da própria empresa**, mesmo cargo e nível (ou o mais próximo: o mesmo cargo um nível abaixo ou acima, ou um título equivalente da mesma função). Caminho: WebSearch `glassdoor.com.br "<Empresa>" salário "<cargo>"`; WebFetch na página de salários se abrir; se o Glassdoor bloquear, usar os números do trecho do resultado de busca. Também contam: salários da empresa em sites de domínio bloqueado (`portals.blocked_domains`; o Indeed, na configuração de exemplo) **só pelo trecho do WebSearch**, nunca no navegador, outros sites de salário do seu mercado e vagas da própria empresa com faixa publicada.
4. **Sem faixa da empresa: concorrentes do mesmo tipo**, mesmo cargo e nível, até juntar **pelo menos 3 exemplos**. Consultoria compara com consultorias da tabela acima; produto compara com empresas do mesmo segmento (fintech com fintech, SaaS B2B com SaaS B2B). Valem Glassdoor e vagas abertas com faixa publicada (no Brasil, Gupy, InHire, Programathor e LinkedIn costumam mostrar).
5. Limite: 6 buscas por vaga. Se ainda tiver menos de 3 exemplos, usar a tabela de referência (seção 4) e anotar "sem dados suficientes".

**Valor a informar:** a mediana dos exemplos do mesmo nível, arredondada para baixo em múltiplos de 500. Consultoria: nunca acima da mediana. Se o formulário aceita faixa, informar mediana até mediana + 1.000 (consultoria: piso até mediana).

**Registrar sempre:**
- nas notas do tracker: `pretensão R$ X CLT (fontes: Glassdoor <Empresa> <cargo> R$ a a b; <Concorrente> ...)`;
- em `documents/salarios/PESQUISAS.md` (crie o arquivo na primeira pesquisa): uma linha por pesquisa (data, empresa, tipo, cargo e nível, exemplos com fonte, valor usado). É o cache dos próximos.

## 4. Tabela de referência ilustrativa (só quando a pesquisa não achou 3 exemplos)

**Exemplo ilustrativo, sem fonte:** valores mensais CLT brutos que só mostram o formato e servem de ponto de partida. Não são dado de mercado nem o alvo de ninguém. Troque pelas medianas das suas pesquisas registradas em `documents/salarios/PESQUISAS.md` antes de usar, e use os níveis do seu perfil. Se os seus kinds (`kinds` em `config/plus.json`) pagam muito diferente entre si, faça uma tabela por kind, com as mesmas colunas.

| Tipo de empresa (exemplo) | Nível de entrada | Intermediário | Especialista/técnico |
|---|---|---|---|
| Consultoria / terceirizada | R$ 4.000 a 5.000 | R$ 5.500 a 7.000 | R$ 7.500 a 9.500 |
| Produto | R$ 4.500 a 6.000 | R$ 6.500 a 9.000 | R$ 9.000 a 12.000 |
| Internacional (moeda estrangeira) | US$ 2.000 a 3.000 | US$ 3.000 a 4.500 | US$ 4.500 a 6.000 |

Título da moda que no texto é outra função (por exemplo "AI Engineer" que, lendo o anúncio, é desenvolvimento com integração de LLM) usa a faixa da função real. Faixas de um título especializado só servem de referência para vagas daquela especialidade de verdade, e só com pesquisa própria (seção 3).

## 5. PJ (específico do Brasil)

Esta seção só vale para vagas no Brasil (CLT e PJ). Em outro país, troque-a pela conversão entre os regimes de contratação locais, ou apague-a.

A regra fixa "PJ = CLT + 30%" erra nos dois sentidos; use o script. Com as premissas padrão do script (tabela abaixo), o fator PJ/CLT cai de cerca de 1,53 em R$ 5.000 para cerca de 1,19 em R$ 9.000: os +30% subestimam o PJ nas faixas mais baixas e passam a superestimá-lo a partir de uns R$ 7.000. O PJ perde 13º, férias remuneradas, 1/3, FGTS e benefícios (VR/VA, plano de saúde) e paga imposto, INSS do pró-labore e contador.

Conversão: `python3 scripts/clt_pj.py <valor CLT>` (as premissas ficam no topo do script: Simples Nacional Anexo III com Fator R, pró-labore de 28%, INSS de 11%, contador, benefícios CLT por mês). Os valores de INSS, IRRF e salário mínimo do script são premissas de 2026: confira nas tabelas oficiais (Receita Federal para o IRRF, INSS para as faixas de contribuição) e edite no topo de `scripts/clt_pj.py` antes de confiar nos números. Exemplo de saída com as premissas padrão do script:

| CLT | PJ equivalente (12 meses faturados) | PJ sem férias pagas (11 meses) |
|---|---|---|
| R$ 5.000 | R$ 7.600 (fator 1,53) | R$ 8.300 |
| R$ 5.500 | R$ 8.000 (1,45) | R$ 8.700 |
| R$ 6.000 | R$ 8.300 (1,39) | R$ 9.000 |
| R$ 6.500 | R$ 8.700 (1,33) | R$ 9.400 |
| R$ 7.000 | R$ 9.000 (1,29) | R$ 9.800 |
| R$ 8.000 | R$ 9.800 (1,23) | R$ 10.700 |
| R$ 9.000 | R$ 10.700 (1,19) | R$ 11.700 |

Como aplicar:
- Vaga só PJ: pesquisar faixas **PJ** primeiro (seção 3; consultorias costumam publicar PJ). Sem dados PJ, converter o valor CLT pesquisado com o script. Se o contrato não prevê recesso remunerado, usar `--ferias-pj`.
- Vaga CLT ou PJ: informar o CLT pesquisado e, se houver campo, o PJ convertido.
- Para consultoria PJ, não subir acima do PJ equivalente do valor CLT pesquisado: o filtro de faixa vale igual.

Situação PJ do candidato (registre em `documents/applications/RESPOSTAS-CONFIRMADAS.md`):
- Pergunta "possui CNPJ ativo?": só responder "Sim" quando o candidato confirmou. Número, tipo (MEI ou ME), regime e CNAE são dados pessoais: se o formulário exigir e não estiverem registrados, `awaiting_user`.
- MEI só cobre as atividades da lista oficial; muitas atividades de tecnologia ficam fora. Exemplo, para desenvolvimento de software: ME no Simples Nacional, CNAE 6201-5/01 (desenvolvimento sob encomenda) ou 6202-3/00, com pró-labore de 28% do faturamento para cair no Anexo III em vez do Anexo V. Para outra atividade, o CNAE e o anexo mudam. Confirmar tudo com um contador.
- Custo fixo: contador, abertura (custo e prazo variam por município e por contador: perguntar antes), plano de saúde por conta própria. Abrir o CNPJ só quando houver proposta PJ concreta; combinar com a empresa o prazo de abertura, que o contador informa.
- Contractor em moeda estrangeira para empresa estrangeira: mesma ME, faturamento de exportação de serviço (sem ISS e sem PIS/COFINS; confirmar com contador).

## 6. Devolutiva "faixa não alinhada"

Quando uma rejeição citar faixa ou pretensão:
1. Registrar em `documents/salarios/PESQUISAS.md` como dado de teto: "<Empresa> <cargo>: rejeitou R$ X CLT em <data>". Vale como exemplo para as próximas vagas da empresa e do tipo.
2. Se a mensagem deixar a porta aberta, sugerir ao candidato uma resposta dizendo que a pretensão é flexível dentro da faixa deles (rascunho no Gmail, o candidato decide se manda).
