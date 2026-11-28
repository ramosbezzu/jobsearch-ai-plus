# Páginas de carreira monitoradas

Catálogo atualizado em 2026-11-21. Fonte de verdade: `config/carreiras.json` (esta tabela é gerada dele). **O catálogo que vem com o repositório é um exemplo**, montado para uma busca de tecnologia no Brasil (empresas de software, fintechs, consultorias e agregadores): não é preferência de ninguém nem lista recomendada. Troque as empresas pelas da sua área e do seu país; os endpoints por ATS no fim desta página valem para qualquer catálogo. Monitor: `python3 scripts/carreiras.py` (só endpoints públicos de listagem, sem login). Para incluir uma empresa, acrescente no JSON com o ATS e o slug e regenere esta tabela. Os endpoints mudam: se um monitor parar de achar vagas, reconfira a página da empresa.

## Com monitor automático

| Empresa | Tipo | ATS | Slug | Login para candidatar |
|---|---|---|---|---|
| TOTVS | produto | totvs | vempratotvs | sim |
| TOTVS Linx | produto | totvs | carreiratotvslinx | sim |
| TOTVS Techfin | produto | totvs | vempratechfin | sim |
| Deskfy | produto | totvs | deskfyvagas | sim |
| Insi | consultoria | recrutai | insi | captcha |
| Senior Sistemas / Mega | produto | senior |  | sim |
| Omie | produto | gupy | carreirasomie | sim |
| Alterdata | produto | gupy | alterdata | sim |
| Teknisa | produto | gupy | teknisa | sim |
| GestãoClick | produto | gupy | gestaoclick | sim |
| Nomus | produto | gupy | nomus | sim |
| Softplan / Sienge | produto | gupy | softplan | sim |
| Starian | produto | gupy | starian | sim |
| TecnoSpeed | produto | gupy | grupotecnospeed | sim |
| Asaas | produto | gupy | asaas | sim |
| Iugu | produto | gupy | vempraiugu | sim |
| Efí | produto | gupy | sejaefi | sim |
| Conta Simples | produto | gupy | contasimples | sim |
| Goomer | produto | gupy | goomer | sim |
| Saipos | produto | gupy | saipos | sim |
| Intelipost | produto | gupy | intelipost | sim |
| Zenvia | produto | gupy | zenvia | sim |
| Stefanini | consultoria | gupy | stefanini | sim |
| FCamara | consultoria | gupy | fcamara | sim |
| Compass UOL | consultoria | gupy | compass | sim |
| Olist / Tiny | produto | inhire | olist | não |
| Conta Azul | produto | inhire | contaazul | não |
| Nibo | produto | inhire | nibo | não |
| VHSYS | produto | inhire | vhsys | não |
| Qive (Arquivei) | produto | inhire | qive | não |
| Celcoin | produto | inhire | celcoin | não |
| Cora | produto | inhire | cora | não |
| Dock | produto | inhire | dock | não |
| Cardápio Web | produto | inhire | cardapioweb | não |
| Loggi | produto | inhire | loggi | não |
| LWSA (Locaweb) | produto | inhire | lwsa | não |
| BRQ | consultoria | inhire | brq | não |
| DB1 | consultoria | inhire | db1 | não |
| Programmers | consultoria | inhire | programmers | não |
| MJV Innovation | consultoria | inhire | mjv | não |
| Bling | produto | inhire | lwsa/bling | não |
| Octadesk | produto | inhire | lwsa/octadesk | não |
| Stone / Pagar.me | produto | greenhouse | stone | não |
| iFood | produto | greenhouse | ifoodcarreiras | não |
| Blip | produto | greenhouse | blip-global | não |
| RD Station | produto | greenhouse | rdstation | não |
| Zup | consultoria | greenhouse | zupinnovation | não |
| CI&T | consultoria | lever | ciandt | não |
| Migrate | produto | solides | vemsermigrater | sim |
| Anota AI | produto | solides | anotaai | sim |
| Movidesk | produto | solides | movidesk | sim |
| WK Sistemas | produto | quickin | wksistemas | ? |
| NDD | produto | quickin | nddtech | ? |
| Capgemini | consultoria | capgemini |  | ? |
| GitHub backend-br/vagas | agregador | github | backend-br/vagas | não |
| GitHub frontendbr/vagas | agregador | github | frontendbr/vagas | não |
| Remotar | agregador | remotar |  | não |

## Sem endpoint (conferir à mão ou por WebFetch, 1 vez por semana)

| Empresa | Tipo | Página | Como candidatar |
|---|---|---|---|
| Sankhya | produto | https://www.sankhya.com.br/sobre-a-sankhya/trabalhe-conosco/ | site próprio, sem ATS conhecido |
| Benner | produto | https://ats.abler.com.br/jobs/benner | Abler, só HTML |
| Thomson Reuters / Domínio | produto | https://thomsonreuters.wd5.myworkdayjobs.com/External_Career_Site | Workday, exige conta |
| Fortes | produto | https://fortestecnologia.com.br/trabalhe-conosco/ | candidatura por email (ver pagina de carreira) |
| Bluesoft | produto | https://carreirasblue.rhgestor.com.br | RHGestor, só HTML |
| Tron | produto | https://tron.com.br/carreiras/ | candidatura por email (ver pagina de carreira) |
| Sispro | produto | https://sispro.com.br/trabalhe-conosco/ | formulário próprio |
| Datamace | produto | https://datamace.com.br | candidatura por email (ver pagina de carreira) |
| Zanthus | produto | https://zanthus.com.br/trabalhe-conosco/ | site próprio, sem login |
| Visual Mix | produto | https://visualmix.com.br/trabalhe-conosco | formulário próprio |
| Synchro | produto | https://site.vagas.com.br/synchro | Vagas.com, exige conta |
| Sovos / Taxweb | produto | https://sovos.com/careers/current-openings-south-america/ | Hirebridge |
| Avalara / Oobj | produto | https://app.careerpuck.com/job-board/avalara | CareerPuck |
| PagBank | produto | https://pagseguro.gupy.io | Gupy; muitas vagas, buscar pelo portal Gupy |
| Pismo | produto | https://visa.wd5.myworkdayjobs.com/Visa | Workday da Visa |
| Woovi / OpenPix | produto | https://woovi.com/carreiras/ | Google Forms |
| Pipefy | produto | https://www.pipefy.com/pt-br/carreiras/ | formulário próprio no Pipefy |
| NTT Data | consultoria | https://careers.emeal.nttdata.com/s/jobs?language=pt_BR&pcountry=Brasil | portal próprio |
| Act Digital | consultoria | https://actdigital.com/pt/junte-se-a-nos/ | formulário próprio |
| GFT | consultoria | https://jobs.gft.com | SuccessFactors, exige conta |
| ilegra | consultoria | https://vagas.ilegra.com | site próprio |
| Foursys | consultoria | https://foursys.com.br/carreiras | só LinkedIn |

## Endpoints por ATS (testados em novembro de 2026)

- Gupy por empresa: `https://<slug>.gupy.io/` (vagas no `__NEXT_DATA__`). Busca geral: `https://portal.gupy.io/api/job-search/jobs?jobName=<termo>&workplaceType=remote&limit=&offset=`. O antigo `portal.api.gupy.io/api/v1/jobs` morreu (404).
- InHire: `GET https://api.inhire.app/job-posts/public/pages` com header `X-Tenant: <slug>`.
- Greenhouse: `https://boards-api.greenhouse.io/v1/boards/<slug>/jobs`. Lever: `https://api.lever.co/v0/postings/<slug>?mode=json`. Ashby: `https://api.ashbyhq.com/posting-api/job-board/<slug>`.
- Sólides: `https://apigw.solides.com.br/jobs/v3/home/vacancy?slug=<slug>&page=1&take=N`; portal geral `.../jobs/v3/portal-vacancies?page=1&title=<termo>&take=N`.
- Quickin: `https://api.quickin.io/public/<account_id>/jobs` (account_id no `__NUXT_DATA__` da página).
- TOTVS Atração de Talentos (várias empresas clientes): HTML de `https://atracaodetalentos.totvs.app/<tenant>` e `sitemap.xml`. Candidatura exige conta na Central do Candidato.
- Senior Portal de Talentos (muitas vagas de empresas clientes): POST `searchVacancies` anônimo (ver `scripts/carreiras.py`).
- recrut.ai: `https://<slug>.jobs.recrut.ai/vagas` e `/company/public-jobs/vagas/*/*/*/?search=`. Envio tem reCAPTCHA.
- Agregadores com API: Remotar (`api.remotar.com.br/jobs?search=`), GitHub `backend-br/vagas` e `frontendbr/vagas` (issues), Programathor (`/jobs.rss`).

Homônimos a evitar: Greenhouse `wk` e `blip`, Lever `mega`, Recruitee `dock`, Sólides `brq`, `stone` e `dominio`.
