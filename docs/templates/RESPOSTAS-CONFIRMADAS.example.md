# Respostas confirmadas para perguntas de formulário

Modelo neutro. Copie para `documents/applications/RESPOSTAS-CONFIRMADAS.md` (essa cópia é pessoal) e preencha com as respostas do candidato. Nenhuma linha abaixo é resposta de alguém: cada uma traz `[a confirmar]` no lugar da resposta e, às vezes, um exemplo genérico e fictício de formato, sempre marcado como "exemplo".

**Linha com `[a confirmar]` nunca é usada em formulário.** Enquanto o candidato não trocar `[a confirmar]` pela resposta dele e `[data]` pela data da confirmação, o agente trata a pergunta como sem resposta e registra `awaiting_user` com a pergunta exata. Exemplo entre parênteses também nunca vale como resposta.

Objetivo: pergunta que já tem resposta confirmada pelo candidato não pode mais travar candidatura em `awaiting_user`. O batalhão, o `/apply` e o `/apply-x4` consultam este arquivo antes de parar numa pergunta de formulário. Só o candidato muda uma linha de "a confirmar" para "confirmado": o assistente propõe, o candidato decide.

Regras de uso:
- Resposta só vale com a data da confirmação. Sem data, é "a confirmar".
- Dados pessoais sensíveis (CPF, RG, endereço, data de nascimento) nunca ficam aqui. Ficam em `output/private/candidate-documents.json` (modelo em `config/candidate-documents.example.json`) e este arquivo só diz se o uso é autorizado.
- Pergunta nova que o candidato responder no chat entra aqui na mesma conversa, com a data.

## Confirmadas (pode responder e enviar)

Só valem as linhas em que o candidato já trocou `[a confirmar]` e `[data]`.

| Pergunta (e variações) | Resposta | Confirmado em |
|---|---|---|
| Autorização de trabalho no país da vaga / precisa de visto | [a confirmar] | [data] |
| Pessoa com deficiência (PcD) | [a confirmar] | [data] |
| Disponível para PJ | [a confirmar] | [data] |
| Possui CNPJ ativo / emite nota fiscal como PJ | [a confirmar] (número, razão social, tipo e regime nunca ficam aqui: se o formulário exigir, `awaiting_user`) | [data] |
| Espaço de home office e internet adequados | [a confirmar] | [data] |
| Disponibilidade de turnos | [a confirmar] (exemplo: "apenas horário comercial") | [data] |
| Disponibilidade para viajar | [a confirmar] | [data] |
| Possui CNH (e categoria) | [a confirmar] | [data] |
| Idiomas e nível, um por linha, iguais aos do perfil | [a confirmar] (exemplo: "Idioma X: intermediário, sem certificado") | [data] |
| O que cada certificado de idioma cobre | [a confirmar] (exemplo: "o certificado Y mede só leitura e compreensão oral; não citar como prova de fala ou escrita") | [data] |
| Idiomas que não declaro | [a confirmar] (exemplo: "não declarar nenhum idioma fora da tabela do perfil") | [data] |
| CPF em formulário de candidatura | [a confirmar] (autorizado ou não; o número fica só em `output/private/`) | [data] |
| Foto quando exigida | [a confirmar] (autorizada ou não; o arquivo fica só em `output/private/`) | [data] |
| Parentes ou conhecidos na empresa | [a confirmar] (exemplo: "Não, salvo aviso do candidato para uma empresa específica") | [data] |
| "Alguém da empresa indicou você?" / "were you referred?" | [a confirmar] | [data] |
| Já trabalhou ou foi terceiro na empresa | [a confirmar] (exemplo: "Não, exceto nos empregadores anteriores do perfil") | [data] |
| "Você trabalha na empresa X?" (vínculo atual) | [a confirmar] | [data] |
| Estudante matriculado, em período de estágio | [a confirmar] (curso e instituição conforme `config/estagios.json`) | [data] |
| Modalidade e semestre do curso | [a confirmar] (não inferir) | [data] |
| Nível em ferramentas que formulários perguntam (planilhas, por exemplo) | [a confirmar] | [data] |
| Pretensão salarial | Seguir `docs/POLITICA-SALARIAL.md` | regra do projeto |
| Salário anterior / última remuneração | Nunca inferir nem inventar. Campo de texto: "prefiro tratar na entrevista; pretensão de R$ X". Campo numérico obrigatório: ver "A confirmar" | regra do projeto |

## A confirmar pelo candidato (enquanto não confirmadas, continuam `awaiting_user`)

| # | Pergunta | Resposta | Trava hoje |
|---|---|---|---|
| 1 | Pessoa politicamente exposta, ou familiar empregado do governo | [a confirmar] | (empresas que perguntam) |
| 2 | Relação com fornecedor da empresa | [a confirmar] | (empresas que perguntam) |
| 3 | Autoriza gravação ou transcrição da entrevista por IA; consentimento de verificação de antecedentes; compartilhar CPF com a plataforma de testes | [a confirmar] | (empresas que perguntam) |
| 4 | Data de início / disponibilidade | [a confirmar] | (empresas que perguntam) |
| 5 | Última remuneração em campo numérico obrigatório | [a confirmar] (o candidato informa o número ou decide pular a vaga) | (empresas que perguntam) |
| 6 | Número, tipo (MEI ou ME) e CNAE do CNPJ | [a confirmar] (nunca registrar aqui; dado pessoal) | formulários que exigem |
| 7 | Estágio: campus ou polo, turno, horário de aula | [a confirmar] (não inferir) | estágios do `/intern-apply` |

## Nunca responder por suposição

Anos de experiência acima da linha do tempo real do perfil, certificações que o candidato não tem e competências que o perfil não comprova (exemplo: uma área técnica ou certificação citada no anúncio que não aparece no perfil). Nesses casos: resposta honesta pelo perfil; se a honesta for eliminatória, registrar `discarded` com o motivo, não `awaiting_user`.
