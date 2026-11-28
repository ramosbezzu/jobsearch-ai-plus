# Modelo de email de candidatura (banco de talentos e vaga específica)

Modelo para o email que o candidato manda direto ao RH ou ao responsável pelo contato da empresa, quando a candidatura é por email e não por formulário. Tudo entre `<...>` é preenchido por candidato e por empresa. O texto fixo é só um ponto de partida em português (o idioma da maioria das vagas do exemplo): o email segue o idioma da vaga, e o candidato reescreve com a própria voz.

Tom e estilo: os da seção "Regras de redação do candidato" do `CLAUDE.md` (expressões que ele não usa, como escrever o cargo, números que não divulga). O modelo não impõe nenhum. Títulos de nível acima do declarado no perfil nunca entram.

Assunto: `<ex.: Candidatura - <cargo da vaga>; para banco de talentos, o cargo ou a área de interesse>`

```
<Saudação ao RH ou ao responsável pelo contato da <Empresa>>

Meu nome é <Primeiro nome>, sou <seu cargo em uma frase> e queria apresentar o meu trabalho.

<Prova principal: o projeto ou a experiência que melhor mostra o seu trabalho para essa vaga, com link se houver. Dois ou três fatos concretos e verificáveis: o que faz, o problema difícil que você resolveu, as ferramentas usadas.>

<Trajetória: <tempo> na <Empresa anterior>, que <o que a empresa faz>; os cargos, em ordem, e o que fazia de mais relevante para a vaga.>

Gostaria de deixar meu currículo para vagas de <área> na <Empresa>. Moro <região> e posso trabalhar <remoto, híbrido ou presencial | conforme a empresa>.

<Encerramento curto>

<Nome completo>
<Telefone>
<Links do perfil>
```

Regras de preenchimento:
- Só fatos que estão em `01-candidate-profile.md` e no CV anexado. Nada inventado, nada arredondado para cima.
- A ordem dos parágrafos (projeto ou experiência primeiro) é escolha do candidato: comece pela prova mais forte para a vaga.
- O currículo anexado é o CV do setor (`sectors.<seg>.cv_pdf` em `config/plus.json`), sem alteração.
- Nome, telefone e links vêm de `config/plus.json` (bloco `candidate`) e do perfil. Os emails automáticos do projeto (o diário do /diario, o de estágios do /intern-apply, o resumo do linkedin-c1 e o lembrete opcional do cron `scripts/lembrete_8h.sh`) vão só para o próprio candidato (`candidate.notify_email`), no idioma de `candidate.response_language`; este modelo é para o email de candidatura, que sai do Gmail do candidato para a empresa e só é enviado depois que o candidato revisar o rascunho.

Variações (crie e salve aqui as que usar):
- Vaga na área em que a prova principal brilha: este modelo como está.
- Vaga em outra área: reescrever o parágrafo da prova principal com o projeto ou a experiência mais próxima da vaga.
- Assunto que não é candidatura (parceria, proposta comercial): email separado, para a pessoa certa, nunca no email para o RH.

Técnico (Gmail MCP): os links podem chegar reescritos como redirecionamento do Google (`google.com/url`); por isso enviar só `htmlBody` e quebrar os domínios com `<span></span>` (por exemplo `meuprojeto<span></span>.com<span></span>.br`, `linkedin<span></span>.com/in/<seu-perfil>`). Se o anexo não puder seguir pelo MCP (arquivo corrompido ao subir em base64), deixar o rascunho sem anexo e o candidato anexa o PDF do CV do setor.
