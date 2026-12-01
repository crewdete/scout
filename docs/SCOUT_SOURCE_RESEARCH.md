# Scout — Phase 02: Rental Source Research

**Status:** Research only. Nothing in this document has been implemented.
**Research date:** 2026-12-01
**Governing document:** [`SCOUT_SPEC.md`](./SCOUT_SPEC.md) (not modified by this phase)
**Decision status:** Awaiting user approval before any implementation (see §10).

---

## 0. How to read this document

Every finding carries an evidence label:

| Label | Meaning |
|---|---|
| **[C]** Confirmed | Read directly from the source's own server on 2026-12-01 (robots.txt, terms page, or public page), quoted or summarized from that text. |
| **[S]** Secondary | Reported by a web-search result, news article, directory, or third-party portal. Plausible but not verified against the source itself. |
| **[U]** Unknown | Not determined. Must be verified before relying on it. |
| **[E]** Estimate | My judgment from the evidence; explicitly an opinion. |

### Method and its limits

- **Primary documents** (robots.txt, terms of use, a small number of public pages) were fetched from this research environment with a self-identifying client string (`scout-research/0.1 (… compliance check)`). No browser impersonation, no login, no CAPTCHA or bot-wall bypass. Where a site served a bot challenge, that is recorded as the finding and nothing further was attempted.
- To read these sources at all, the research environment's network allowlist was extended (with user approval) to 12 source hosts. Some agency domains redirected to hosts outside that list, which therefore could not be read (noted per source).
- **Not done:** no bulk collection, no listing pages from any site whose terms prohibit automated extraction, no account creation, no alert subscriptions, no contact with any company.
- **This is not legal advice.** Terms of use are contracts; Brazilian law (LGPD, copyright law 9.610/98, unfair-competition doctrine) also applies. A short review by a Brazilian lawyer is recommended before any automated collection from a commercial site.

---

## 1. Executive summary

1. **The major portals cannot be legitimately automated today.**
   - **QuintoAndar's** current terms (updated 22/10/2026) explicitly prohibit web scraping **[C]**.
   - **Loft's** terms prohibit "scrapping" of Loft content **[C]**.
   - **ZAP Imóveis** and **Viva Real** sit behind Cloudflare, which **blocked even robots.txt** for a self-identified client **[C]**.
   - **Imovelweb** served a Cloudflare challenge on its terms page **[C]**.
   - None of these offers a public API for *reading* listings **[S]**. Their documented integrations are for agencies *publishing* listings into the portal **[S]**.
2. **QuintoAndar can still be a priority source, through its own alert feature ("Farejar imóvel")**, which sends you matching new listings by email, WhatsApp or app notification **[S]**. Scout would read the alert *emails you receive* (WhatsApp is excluded by the spec) and would not scrape QuintoAndar.
3. **Agency websites are the only sources where automated collection currently looks permissible**, and only some of them:
   - **Lopes:** permissive robots.txt and no anti-automation clause found **[C]**. Its pages show rent, condomínio and IPTU in server-rendered HTML **[C]**.
   - **Sergio Castro Imóveis:** robots.txt allows everything **[C]**; it was founded 1949 and has a Copacabana branch **[C]**. Its terms page was not yet read **[U]**.
4. **The premium agencies you named are mostly a poor match for a R$6,000 all-in budget [E].**
   - **Bossa Nova Sotheby's** and **Judice & Araujo** appear to be sales-focused, multi-million-real luxury brokers **[S]**.
   - **Coelho da Fonseca** operates in São Paulo, and its homepage never mentions Rio de Janeiro **[C]**.
   - **RJardim** could not be identified at all **[S]**.
   - The most relevant professional inventory for your budget is more likely to come from **established Zona Sul rental administrators** (e.g. Apsa, Lucrum, Sergio Castro, Patrimóvel, the Lopes network) **[E]**.
5. **Recommended strategy:** a few channels working together, each fully honest about what it covers:
   - email alerts from portals and agencies, which you subscribe to yourself;
   - permitted, polite collection from a short list of vetted agency sites;
   - listing links you forward to Scout yourself;
   - optionally, formal permission or partnership requests to the portals.

   All channels feed one shared step that merges duplicates and records where each listing came from.

---

## 2. Scout requirements that shape source selection

From `SCOUT_SPEC.md`, the requirements that matter most for choosing sources:

- **Hard budget ceiling:** R$ 6,000 for aluguel + condomínio + IPTU. An unknown component means the listing cannot pass (§4.2). Sources that **show all three** are far more valuable.
- **Pets allowed, and unfurnished or semi-furnished** (§4.3). These must be stated or verified, because silence does not count as a pass. Sources with **structured pet and furnishing fields** are far more valuable.
- **Beach distance under 5 minutes, in a desirable area** (§4.1). Sources with a **street name or coordinates** are far more valuable.
- **No circumventing access restrictions; no claims of coverage Scout doesn't have** (§3.6, §3.7). This rules out any source whose terms forbid automation, or which blocks automated clients.
- **Preserve the original URL and provenance** (§3.3).

---

## 3. Source-by-source findings

### 3.1 QuintoAndar — professional platform (priority per user)

| Question | Finding |
|---|---|
| Official API (read) | None public **[S]**. "For Business" / Marketplace is B2B for partner agencies; in Sept 2026 the Marketplace was extended to rentals **[S]**. |
| Official feed / integration | Partner-agency programme (Marketplace); no consumer data feed found **[S]**. |
| Automated requests permitted? | **No.** Terms, section 4, "Proibições": *"É proibido usar a plataforma para fins ilegais (como lavagem de dinheiro), se passar por outra pessoa ou **tentar extrair dados (web scraping) e copiar nosso conteúdo**."* — <https://www.quintoandar.com.br/termos/>, "Data da última alteração: 22/10/2026" **[C]**. The summary page refers to a fuller version (PDF on `publicfiles.quintoandar.com.br`, not read) **[U]**. |
| Ownership of content | *"Nossa Propriedade: nossas marcas, plataforma, logotipos, algoritmos (incluindo o QPreço) são de nossa propriedade exclusiva. Você recebe uma licença limitada apenas para usar os serviços, não para copiá-los."* **[C]** |
| robots.txt | `User-agent: *` / `Allow: /`. It disallows `/busca`, `/alertas`, `/favoritos`, `/auth`, listing sub-pages (`/imovel/*/descricao`, `/imovel/*/detalhes-imovel`, `/imovel/*/detalhes-condominio`, `/imovel/*/furniture`) and filtered search variants (`/alugar/imovel/*?filters=true$`). It publishes a sitemap (`/sitemap-v3.xml`) **[C]**. robots.txt guides search crawlers; it **does not override the terms prohibition**. |
| Access without login | Search and listing pages are public and indexed by search engines **[S]**. |
| Photos | Shown on listings **[S]**. Storing or reproducing them is restricted by the terms clause above **[C]**. |
| Costs | Listings show **aluguel, condomínio, IPTU, seguro incêndio, taxa de serviço and a "total"** **[S]**. Example: 50 m², Rua Raimundo Correia: aluguel R$ 3.700 + cond. 820 + IPTU 189 + seguro 48 + taxa 95 = total R$ 4.852 **[S]**. **QuintoAndar's "total" is not Scout's package:** it adds fire insurance and a service fee (see spec Q-C5). |
| Area / bedrooms / pets / furnishing | Structured: area, bedrooms, parking, "aceita pet", "mobiliado" **[S]**. Among the best-structured sources for Scout's hard constraints **[E]**. |
| Address | Street level on listings **[S]**; building number often withheld **[U]**. |
| Update frequency | Continuous; new listing IDs appear daily **[S]**. |
| Technical obstacles | Prohibition in the terms (decisive). Bot defences were not tested **[U]**. |
| Agency vs. individual | **Both.** Owners list directly and QuintoAndar intermediates and manages; partner agencies also list through the Marketplace **[S]**. The responsible party is QuintoAndar itself (a registered intermediary), not always a third-party agency **[E]**. |
| Identity of broker verifiable | QuintoAndar is the intermediary of record; individual owner identity is not shown **[S]**. |
| **Alerts** | **"Farejar imóvel"**: create one or more saved searches; QuintoAndar notifies *"por WhatsApp, e-mail, ou notificações dentro do próprio aplicativo"* **[S]** (QuintoAndar guides). Email fields and format are unknown **[U]**. |
| **Verdict** | **Viable only via email alerts you subscribe to, plus links you forward yourself.** No automated collection. Optionally, ask QuintoAndar for written permission or partner access. |

Also relevant: QuintoAndar has **owned Imovelweb since December 2021** (Navent acquisition) **[S]**. Any permission request could cover both.

### 3.2 ZAP Imóveis and Viva Real — professional marketplaces (Grupo OLX)

| Question | Finding |
|---|---|
| Official API (read) | None found for third-party reading **[S]**. Documented integration (`developers.grupozap.com`) is an XML feed that **agencies publish into** the portals **[S]**; that host was not reachable from this environment **[U]**. |
| Automated requests permitted? | **Unknown, and the practical answer is no.** Both `www.zapimoveis.com.br/robots.txt` and `www.vivareal.com.br/robots.txt` returned **HTTP 403 "Sorry, you have been blocked … This website is using a security service (Cloudflare)"** to a self-identified client **[C]**. The terms of use could not be read for the same reason **[U]**. |
| Company posture | The group runs a commercial data business (DataZAP) built on its listing data **[S]**, and has sued QuintoAndar over alleged poaching of listings (TJSP; dismissed for lack of evidence) **[S]**. Expect active protection of listing data **[E]**. |
| Data quality | Listings show aluguel, condomínio, IPTU, area, bedrooms, amenities, photos and the advertiser with a **CRECI number** (e.g. "Apsa Locação Rj, Creci 00253-J-RJ") **[S]**. Advertiser profile pages (`/imobiliaria/{id}/`) state CRECI and "anunciando desde" **[S]**. Strong for identifying professional advertisers **[E]**. |
| Agency vs. individual | **Both**, with a large share of professional agencies **[S]**. Grupo OLX also owns OLX classifieds (de-prioritized by user). |
| Alerts | Consumer saved-search email alerts are **not confirmed** **[U]**; the apps mention email updates **[S]**. Needs verifying by you in the app or site. |
| **Verdict** | **Not viable for automated collection.** Possibly viable through **email alerts**, if they exist. Their advertiser and CRECI data is the best public index of which agencies are active in Copacabana; you could use it manually to choose agencies **[E]**. |

### 3.3 Imovelweb — professional marketplace (QuintoAndar group)

| Question | Finding |
|---|---|
| robots.txt | Reachable **[C]**. `User-agent: *` disallows APIs (`/users-api/`, `/avisos-api/`, `/leads-api/`), `/panel/`, `/tracking/`, photo, video and floor-plan sub-pages (`*-fotos.html`, `*-plantas.html`), and pagination beyond page 5 (`Disallow: /*pagina-*.html` with pages 2–5 allowed). Publishes listing sitemaps **[C]**. |
| Terms of use | **Could not be read:** `/noticias/termos-e-condicoes-de-uso/` returned a Cloudflare **"Just a moment"** challenge (HTTP 403) **[C]**. |
| Ownership | QuintoAndar since 2021; operates independently under its own brand **[S]**. |
| Data | Listings show aluguel, condomínio, area, bedrooms and the advertiser; agencies such as Patrimóvel list Copacabana rentals there, some via an "Arbo + Patrimóvel" partnership **[S]**. |
| Agency vs. individual | Predominantly agencies; sold to agencies as a visibility product inside "QuintoAndar For Business" **[S]**. |
| **Verdict** | **Not viable for automated collection** until the terms can be read and the bot challenge is absent. Possibly email alerts **[U]**. |

### 3.4 Loft — professional platform / technology provider

| Question | Finding |
|---|---|
| robots.txt | Permissive: `User-agent: *` disallows only `/health_check`, `/*?*pagina=` and `/*?*Boundary=`; publishes sitemaps including `/sitemap/listings.xml` and `/sitemap/agencies.xml` **[C]**. |
| Terms | <https://loft.com.br/institucional/termos-e-condicoes-de-uso> **[C]**. These T&C are addressed to **partner agencies ("PARCEIRO")** **[C]**, and state: *"É proibido ao PARCEIRO usar, copiar, reproduzir, modificar, … explorar, **fazer scrapping** e/ou engenharia reversa do Conteúdo LOFT, para qualquer finalidade, sem o consentimento prévio e expresso da LOFT."* **[C]**. A separate consumer terms document was not found **[U]**. The intent against scraping is explicit **[E]**. |
| Business model | Loft today presents itself largely as a technology and services provider to imobiliárias ("Para Imobiliárias", "Selo de Tecnologia Loft", "Clube Loft") **[C]**. Rio de Janeiro is listed among its cities **[C]**. |
| Copacabana rentals | Copacabana listing pages exist (e.g. a 60 m² unit on Rua Barata Ribeiro); search snippets show the price as "R$ 0" **[S]**. Whether Loft has meaningful **rental** inventory in Rio is unknown **[U]**. |
| **Verdict** | **Low priority / not viable for automation.** Inventory relevance unproven; scraping is prohibited in spirit. |

### 3.5 Lopes — national professional network (additional candidate)

| Question | Finding |
|---|---|
| Identity | "LPS SÃO PAULO CONSULTORIA DE IMÓVEIS LTDA – CRECI 024073-J – CNPJ 15.673.605/0001-10" (site footer) **[C]**. A national franchise and affiliate network ("associado" agencies) **[S]**. |
| robots.txt | `User-agent:*` / `Disallow:/campanhas/*` / `Disallow:/associado/*` / Sitemap index **[C]**. Search (`/busca/…`) and listing (`/imovel/…`) pages are **not disallowed** **[C]**. |
| Terms | `/paginas/termos-e-condicoes` is a **privacy policy** ("atualizada pela última vez em 08 de junho de 2021") with **no clause on robots, scraping or reproduction** found **[C]**. |
| Copacabana rentals | `/busca/aluguel/br/rj/rio-de-janeiro/copacabana/tipo/apartamento` loads without login; the server-rendered HTML shows cards with **area, bedrooms, "Aluguel: R$ …", "Condo.: R$ … + IPTU: R$ …"** **[C]**. |
| Data-quality warning | That "Copacabana" page also returned listings on **Rua Visconde de Pirajá (Ipanema), Rua Paissandu (Flamengo) and Rua Dona Mariana (Botafogo)** **[C]**. **Source neighborhood filters cannot be trusted**; Scout must re-check location itself. |
| Listing page fields | Sample listing: street name, aluguel, condomínio, IPTU, area, free-text description (furnishing mentioned in the text: "cozinha americana totalmente mobiliada"), "27 fotos", map **[C]**. Pets: not seen as a structured field **[C, one sample]**. Responsible affiliate agency: not visible in the extracted text **[U]**. |
| Alerts | Unknown **[U]**. |
| **Verdict** | **Viable candidate for permitted, low-rate automated collection,** subject to your approval and ideally a short email to Lopes. Moderately premium, mixed inventory **[E]**. |

### 3.6 Sergio Castro Imóveis — established agency (named by user)

| Question | Finding |
|---|---|
| Identity | "77 anos de tradição no Rio de Janeiro", founded 1949; footer "Creci 0250"; founder was registered no. 22 at CRECI 1ª Região **[C]**. Branch at **Rua Constante Ramos, 61 Loja B – Copacabana**, plus Centro, Laranjeiras, Gamboa and Leblon **[C]**. Self-described as Rio's largest property advertiser (Diário do Rio) **[S]**. |
| robots.txt | `User-agent: *` / `Disallow:` (empty), so **everything is allowed** **[C]**. |
| Terms | A "Termos e Condições de Uso" link exists in the footer **[C]**; its contents were **not read** **[U]**. Must be read before implementation. |
| Site platform | Built on **Inforce Data** (`sergiocastro.inforcedata.com.br`, `lin01-api-site-release.inforcedata.com.br`) **[C]**. The rental search index (`/aluguel/imoveis`) renders listings client-side, so the HTML contains none **[C]**. Listing pages (`/imovel/aluguel+…/ID-nnnnn`) are server-rendered with street, area ("50 m² Área Útil"), bedrooms and a free-text description; IPTU and condomínio appear inside the description text **[C, one sample]**. |
| Inventory fit | The homepage sample was dominated by commercial properties, Centro/Zona Norte rentals and Zona Sul *sales* **[C]**. Copacabana residential rental volume is unknown **[U]**. Not obviously premium for rentals **[E]**. |
| Agency vs. individual | Professional agency; states it lists only with written owner authorization and after legal review of documents **[S]** (sergiocastro.com.br, English page). |
| **Verdict** | **Viable candidate** (permissive robots.txt, strong identity), pending the terms reading and a check of Copacabana rental volume. Listing collection would need the listing sitemap or listing pages, since the search index is client-side. |

### 3.7 Judice & Araujo — premium agency (named by user)

| Question | Finding |
|---|---|
| Identity | ZAP advertiser profile: founded 1975, office **Rua Aníbal de Mendonça, 27 – 5º andar, Leblon**, CRECI **005244-J-RJ**, high-end focus, sale and rental of "exclusive properties" in Zona Sul, Barra and Região Serrana **[S]**. Claims to be Christie's International Real Estate's exclusive affiliate in Brazil **[S]**. |
| Official domain | **Not verified.** `www.judiceearaujo.com.br` did not resolve **[C]**; the correct domain is unknown **[U]**. |
| Copacabana rentals within budget | None found **[S]**. Positioning suggests rentals far above R$ 6,000 **[E]**. |
| **Verdict** | **Low expected yield** for this budget. Possible to monitor via its ZAP profile or email alerts. Needs the correct domain from you before any further evaluation. |

### 3.8 Coelho da Fonseca — premium agency (named by user)

| Question | Finding |
|---|---|
| Identity | "Coelho da Fonseca Empreendimentos Imobiliários LTDA – CRECI 0961-J" (site footer) **[C]**. São Paulo luxury broker, about 50 years in business, focused on sales and land **[S]**. |
| Rio de Janeiro presence | The homepage text contains **no mention of "Rio de Janeiro", "Copacabana", "locação" or "aluguel"** **[C]**. All news coverage is about São Paulo **[S]**. |
| robots.txt | Allows `/` except `/interno` and `/search`; explicit allow groups for OAI-SearchBot, Googlebot and bingbot **[C]**. |
| **Verdict** | **Not relevant**: no evidence of Rio rentals. Exclude unless you know of a Rio operation. |

### 3.9 Bossa Nova Sotheby's International Realty — premium agency (named by user)

| Question | Finding |
|---|---|
| Identity | Rio office at Rua Visconde de Pirajá, 572, 4º andar, Ipanema **[S]**. Operating in Brazil since 2015 **[S]**. |
| Domain | `www.bossanovasir.com.br` **redirects to `www.bnsir.com.br`** **[C]**, which was outside the research allowlist, so it was not read **[U]**. |
| Rentals | All Copacabana listings found (Av. Atlântica, Rua Rodolfo Dantas, Rua Bolívar, …) are **for sale**, often multi-million **[S]**. No rental listings found **[S]**. |
| **Verdict** | **Not relevant for a R$ 6,000 rental** unless you know they handle rentals. Exclude by default. |

### 3.10 Patrimóvel — established agency (named by user)

| Question | Finding |
|---|---|
| Identity | Patrimóvel / Patrimóvel Administradora, CRECI-RJ **9272-J** **[S]** (apto.vc profile). Active in Ipanema, Copacabana and Botafogo **[S]**. |
| Domain | `www.patrimovel.com.br` **redirects to `patrimovel.com.br`** **[C]**, which was outside the allowlist, so it was not read **[U]**. |
| Copacabana rentals | Present on Imovelweb via an **Arbo + Patrimóvel** partnership, including furnished units (example: R$ 10.000 + R$ 1.400 condomínio) **[S]**. |
| **Verdict** | **Promising as a professional Copacabana administrator**; its own site still needs reading (robots.txt, terms, inventory, alerts). Many listings may be furnished, which conflicts with hard constraint H9 **[E]**. |

### 3.11 RJardim Imóveis (named by user)

No agency by this name was found in search results, on ZAP/Viva Real advertiser pages, or under `rjardim.com.br` **[S]**. The closest match was "RJC Imobiliária, Creci 043388-J-RJ" (Copacabana) **[S]**, which may be a different company. **Please confirm the exact name or domain.**

### 3.12 Additional established Rio agencies identified

These came from search results only **[S]**. None has been verified against its own site, robots.txt or terms. They are candidates for the same per-source review.

| Agency | Evidence | Relevance [E] |
|---|---|---|
| **Apsa** (Apsa Locação RJ) | CRECI 00253-J-RJ; 582 listings on Viva Real; over 80 years in business; publishes monthly Rio rental-market reports; executive is a Secovi Rio vice-president **[S]** | **High.** A large, established rental administrator with Copacabana inventory. |
| **Lucrum Imobiliária** | CRECI 4134-J-RJ; "especializada em aluguel, administração e venda em Copacabana, Ipanema, Leblon"; claims 1992 founding (unverified) **[S]** | **High.** Copacabana specialist. |
| **Administradora Renascença** | "Over 45 years", self-described rental leader in Rio **[S]** | Medium; mostly Zona Norte inventory seen. |
| **Cipa** | Described as one of Rio's main property administrators **[S]** | Medium; unverified. |
| **Selecta Imobiliária** (Ipanema) | High-end sale, rent and administration; rentals seen from R$ 4.500 **[S]** | Medium. |
| **Quintal Carioca Imóveis** | Rentals in Ipanema, Leblon, Copacabana, Botafogo **[S]** | Medium. |
| **Apartamentos Rio**, **Sua Casa Digital**, **Frassetti** | Zona Sul agencies including Copacabana **[S]** | Unknown. |
| **Grupo GMA**, **Invexo** | Leblon/Ipanema high-end rentals, R$ 12.000+ **[S]** | Low (above budget). |

---

## 4. Professionalism and property-standard evaluation

Scores are **[E] judgments**, from 1 (weak) to 5 (strong), based only on the evidence above. A professional appearance alone was **not** treated as proof of trustworthiness.

| Source | Type | Established identity | Rio rental specialization | Premium inventory | Listing completeness | Cost transparency | Copacabana inventory within budget | Evidence strength |
|---|---|---|---|---|---|---|---|---|
| QuintoAndar | Professional platform (intermediary) | 5 | 5 | 3 | 5 | 5 (itemized) | 4 | Medium (S) |
| ZAP / Viva Real | Professional marketplace | 5 | 4 | 3 | 4 | 4 | 4 | Low (blocked) |
| Imovelweb | Professional marketplace | 4 | 3 | 3 | 3 | 3 | 3 | Low (blocked) |
| Loft | Platform / agency tech | 4 | 2 | 3 | 2 | 2 | 1 | Low |
| Lopes | Agency network | 5 (CRECI-J in footer) | 3 | 3 | 4 | 4 | 3 | **High (C)** |
| Sergio Castro | Professional agency | 5 (1949, CRECI) | 4 | 2 | 3 | 3 (in text) | ? | **High (C)** for identity |
| Apsa | Professional administrator | 5 | 5 | 2–3 | ? | ? | 3 | Low (S) |
| Lucrum | Professional agency | 3 | 4 | 3 | ? | ? | 3 | Low (S) |
| Patrimóvel | Professional administrator | 4 | 4 | 3–4 | ? | ? | 2 (often furnished/above budget) | Low (S) |
| Judice & Araujo | Premium agency | 4 | 2 | 5 | ? | ? | 1 | Low (S) |
| Bossa Nova SIR | Premium agency (sales) | 4 | 1 | 5 | ? | ? | 1 | Low (S) |
| Coelho da Fonseca | Premium agency (São Paulo) | 5 | 0 (no Rio) | 5 | — | — | 0 | **High (C)** for no-Rio |

**Key finding [E]:** "premium agency" and "fits a R$ 6,000 all-in 1-bedroom" barely overlap. Your aesthetic bar (modern, clean, well lit, minimalist) is better served by **filtering professionally listed mid-market units on quality signals** (photos, recent renovation, complete data) than by limiting Scout to luxury brokers.

---

## 5. Alternative discovery methods

| Method | Legitimacy | Coverage | Data richness | Notes |
|---|---|---|---|---|
| **Official read APIs** | Ideal | — | — | **None found** for any portal **[S]**. Only publish-in feeds for advertisers. |
| **Partnership / written permission** | Ideal | High | High | Ask QuintoAndar/Imovelweb and Grupo OLX for personal, non-commercial read access. Low likelihood, low cost to ask **[E]**. Needs your approval, since it means contacting companies. |
| **Email alerts you subscribe to** | **Strong.** The platform sends you the data it chooses to share | Medium–high for portals that offer alerts | Low–medium; alert emails usually carry title, price, link and a photo **[E]** | QuintoAndar "Farejar imóvel" confirmed to support email **[S]**. ZAP/Viva Real/Imovelweb and agency alerts **[U]**. Scout would parse emails from a **dedicated inbox you own**. |
| **Agency newsletters / "encomende seu imóvel" forms** | Strong | Low–medium | Varies | A human relationship; brokers may send off-market listings. Could also be routed to the inbox. |
| **Permitted automated collection from agency sites** | OK **only** where robots.txt *and* terms permit, at low rate with an honest client name | Low per source, high professional share | Medium–high | Lopes and Sergio Castro are the current candidates. Each new source needs the same review. |
| **Listing sitemaps** | Same rules as the site | Good for detecting new listings | URLs only | Loft, Imovelweb, QuintoAndar and Lopes publish sitemaps **[C]**, but that does **not** override terms prohibitions. |
| **Search-engine results** | Scraping Google/Bing results pages breaches *their* terms **[E]**; official search APIs exist but cost money and still return links to sites whose terms apply | Low | Very low | **Not recommended** as a primary channel. |
| **User-forwarded links** | Strong | You decide | Depends on what Scout may fetch | Always available. Scout records the link and evaluates what it can legitimately read. |
| **OLX classifieds** | — | — | — | **Excluded** (user preference: informal listings). |

### Can email alerts serve as a discovery channel? — Yes, with caveats [E]

- **Pros:** legitimate by construction; works for the portals Scout can't automate; you already consent; it captures QuintoAndar, your stated priority.
- **Cons:**
  - Scout only sees what the platform puts in the email.
  - Alert matching uses the portal's own filters, which are coarse (e.g. Lopes' neighborhood filter leak).
  - Fields required by Scout's hard constraints (IPTU, pets, furnishing) **may be missing**.
  - Under spec §5.3 those listings land in *needs verification* and are not recommended normally.
- **Implication:** with alerts as the main QuintoAndar channel, Scout needs a policy for verification. Options:
  - you open the link and confirm the missing details;
  - Scout fetches that single page only with permission;
  - Scout sends the listing as clearly flagged "needs verification".

  This is decision D3 in §10.

---

## 6. Source quality versus Scout's requirements

| Field Scout needs | Best sources | Weak / unreliable |
|---|---|---|
| Total cost (aluguel + cond. + IPTU) | QuintoAndar (itemized) **[S]**; Lopes cards **[C]**; ZAP/Viva Real **[S]** | Sergio Castro (inside description text) **[C]**; email alerts (often rent only) **[E]** |
| Area | All portals; Lopes; Sergio Castro ("Área Útil") **[C]** | — |
| Bedrooms | All | — |
| Furnishing | QuintoAndar structured "mobiliado" **[S]** | Lopes and Sergio Castro (free text) **[C]** |
| Pet policy | QuintoAndar structured "aceita pet" **[S]** | Agencies: rarely stated; treat as unknown **[E]** |
| Address / location | Street name: QuintoAndar, Lopes, Sergio Castro **[C/S]** | **Neighborhood labels unreliable** (Lopes "Copacabana" search returned Ipanema, Flamengo, Botafogo) **[C]** |
| Photos / interior condition | Portals and Lopes (27 photos in sample) **[C]** | Email alerts (1 thumbnail) **[E]** |
| Responsible agency / broker | ZAP/Viva Real advertiser + CRECI **[S]**; agency sites (self) **[C]** | QuintoAndar (platform is the intermediary) |
| Building features | Lopes condo pages; QuintoAndar condo pages **[S]** | — |

**Most useful for modern, well-kept units in good parts of Copacabana within budget [E]:** QuintoAndar (via alerts), then established rental administrators (Apsa, Lucrum, Sergio Castro, Patrimóvel) and the Lopes network. The luxury brokers are mostly off-budget.

---

## 7. Comparison table

| Source | Category | Professional positioning | Premium rentals | Copacabana presence | Official access method | Automated access status | Available info | Photos | Reliability [E] | Restrictions | Recommended approach |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **QuintoAndar** | Professional platform (owners + agencies, platform-intermediated) | High | Some | Strong **[S]** | None for reading; Marketplace B2B **[S]** | **Prohibited** by terms **[C]** | Full itemized cost, pets, furnishing, area **[S]** | Yes **[S]** | High | No scraping or copying **[C]** | **Email alerts (Farejar) + user-forwarded links; request permission** |
| **ZAP Imóveis** | Professional marketplace (mostly agencies + owners) | High | Some | Strong **[S]** | Publish-in XML only **[S]** | **Blocked** (Cloudflare 403 on robots.txt) **[C]** | Cost, area, CRECI **[S]** | Yes **[S]** | High | Terms unreadable **[U]** | Email alerts if available; manual agency discovery |
| **Viva Real** | Professional marketplace | High | Some | Strong **[S]** | Publish-in XML only **[S]** | **Blocked** (Cloudflare 403) **[C]** | As ZAP **[S]** | Yes **[S]** | High | Terms unreadable **[U]** | As ZAP |
| **Imovelweb** | Professional marketplace (QuintoAndar group) | Medium–high | Some | Present **[S]** | None found | **Bot challenge** on terms page **[C]** | Cost, area, agency **[S]** | Yes **[S]** | Medium | robots disallows photo pages, deep pagination, APIs **[C]** | Email alerts if available; include in QuintoAndar permission request |
| **Loft** | Platform / agency-tech provider | Medium | Unclear | A few listings **[S]** | None for reading | Terms prohibit scraping **[C]** | Sparse in snippets **[S]** | Yes **[S]** | Low (for this use) | "fazer scrapping" prohibited **[C]** | **Deprioritize** |
| **Lopes** | Professional agency network | High | Some | Yes, filter leaks **[C]** | Website | **Allowed by robots; no clause found** **[C]** | Rent, cond., IPTU, area, beds, street, photos **[C]** | Yes (27 in sample) **[C]** | Medium–high | None found | **Permitted low-rate collection** (after approval) |
| **Sergio Castro** | Professional agency (1949) | High | Low | Branch in Copacabana **[C]** | Website (Inforce Data platform) | **Allowed by robots** **[C]**; terms unread **[U]** | Street, area, beds, text **[C]** | Yes **[C]** | Medium | Terms unread | **Candidate**: read terms, check Copacabana volume |
| **Apsa** | Professional administrator | High | Low–mid | Yes **[S]** | Website (unverified) | **[U]** | **[U]** | **[U]** | Medium | **[U]** | Review site; alerts |
| **Lucrum** | Professional agency | Medium–high | Mid | Specialist **[S]** | Website (unverified) | **[U]** | **[U]** | **[U]** | Medium | **[U]** | Review site; alerts |
| **Patrimóvel** | Professional administrator | Medium–high | Mid–high | Yes **[S]** | Website (apex domain) | **[U]** | **[U]** | **[U]** | Medium | **[U]** | Review site; alerts |
| **Judice & Araujo** | Premium agency | High | Yes (above budget) | Low **[S]** | Domain unverified | **[U]** | **[U]** | **[U]** | — | **[U]** | Low priority; verify domain |
| **Bossa Nova SIR** | Premium agency (sales) | High | Sales only seen | Sales only **[S]** | `bnsir.com.br` | **[U]** | **[U]** | **[U]** | — | **[U]** | **Exclude** by default |
| **Coelho da Fonseca** | Premium agency (São Paulo) | High | n/a | **None** **[C]** | Website | Allowed by robots **[C]** | n/a | n/a | — | — | **Exclude** |
| **OLX** | Individual-landlord classifieds | Low | — | — | — | — | — | — | — | — | **Excluded** by user |

---

## 8. Recommended discovery architecture

### 8.1 Source priorities

**Tier 1: primary channels**
1. **QuintoAndar via email alerts ("Farejar imóvel")**: your priority source, reached legitimately.
2. **Permitted collection from vetted agency sites**: initially **Lopes** and **Sergio Castro**, each subject to a final terms review and your approval.
3. **Links you forward to Scout yourself**, via the future frontend.

**Tier 2: secondary channels**
4. Email alerts from **ZAP, Viva Real and Imovelweb**, if they exist (to be confirmed by you).
5. **Established Copacabana rental administrators**: Apsa, Lucrum, Patrimóvel. Each needs a per-source review (robots.txt, terms, inventory). Each is then onboarded via permitted collection or via its alerts/newsletter.

**Tier 3: optional / long-shot**
6. Written permission or partner access from QuintoAndar (covering Imovelweb) and Grupo OLX.
7. Premium brokers (Judice & Araujo) via their newsletters, only if you want occasional stretch listings.

**Excluded:** OLX; Coelho da Fonseca (no Rio); Bossa Nova SIR (sales); search-engine scraping; anything behind a bot wall.

### 8.2 Multiple methods together: yes

```
 ┌───────────────────────── Discovery channels ──────────────────────────┐
 │ Email-alert inbox  │ Permitted site collectors │ User-forwarded links │
 │ (QuintoAndar, …)   │ (Lopes, Sergio Castro, …) │ (frontend / API)     │
 └─────────┬──────────┴──────────────┬────────────┴──────────┬───────────┘
           ▼                         ▼                       ▼
                 Source registry  (per source: access mode, permission
                 evidence, robots/terms snapshot + date, status, health)
                                     ▼
                 Normalize → keep raw + provenance per field (verified /
                 estimated / unknown)
                                     ▼
                 Duplicate merge → one canonical Apartment, many
                 SourceListings
                                     ▼
                 Hard-constraint check → scoring (incl. source
                 professionalism) → curation (spec §5)
```

Each channel is a **pluggable adapter** with a declared access mode: `email_alert`, `permitted_crawl`, `user_submitted`, `partner_api`. Adapters never share credentials or circumvent each other's limits.

### 8.3 Source registry and compliance gate

For every source, Scout should store:
- the access mode;
- the robots.txt text and the date it was fetched;
- the terms URL and a snapshot or summary of it;
- the **permission basis** (e.g. "robots allows + no clause found, reviewed 2026-12-01" or "user-subscribed alert");
- the request-rate limit;
- the client string used;
- the last success or failure.

The registry should also enforce these rules:
- **A source can't be collected unless its registry entry says collection is permitted.**
- Re-check robots.txt and terms on a schedule. If either changes, **suspend the source automatically** and ask you.

### 8.4 Identifying and ranking professional sources

A **source-professionalism score** feeds ranking as a *soft preference* (never a hard filter, per your instruction). Signals:
- **Verifiable CRECI-J**, checked against the CRECI-RJ public registry. Never assumed from a logo.
- **Years active and a physical office**, ideally in the Zona Sul.
- **Listing completeness**: all three cost components, area, street, photo count.
- **Photo quality**, from image assessment.
- **Internal consistency**: area versus photos, price versus area, no contradictory fields.
- **Track record inside Scout**: the share of an agency's listings that turned out stale, inaccurate or removed quickly; your feedback on that agency.

**Anti-signals:**
- missing CRECI;
- prices far below market for the area (a possible scam);
- recycled photos across unrelated listings;
- requests for payment before a visit.

A private landlord is never excluded; it just doesn't receive the professional-representation boost.

### 8.5 Inaccessible sources

- Record the failure with its cause: `blocked_by_bot_protection`, `terms_prohibit`, `http_error`, `timeout` or `domain_not_found`.
- **Never retry around a block**: no user-agent spoofing, proxies or headless-browser workarounds.
- Report coverage honestly in each run summary, e.g. "checked 3 sources; 1 blocked". Never claim a source was checked when it wasn't.
- If a source stays inaccessible, move it to alert-only or user-submitted mode, or suspend it.

### 8.6 Preventing duplicates across platforms

The same apartment commonly appears on QuintoAndar, ZAP, Viva Real, Imovelweb and the agency's own site.

- **Canonical model:** one `Apartment` with many `SourceListing`s (as in spec §9).
- **Match signals,** combined into a confidence score:
  - normalized street and number;
  - building or condomínio name;
  - floor and unit when given;
  - area within ±2 m²;
  - bedroom count;
  - condomínio and IPTU values (very distinctive);
  - agency listing codes, especially the same agency's code across portals;
  - **perceptual hashes of photos** (store hashes, not the photos);
  - text similarity of descriptions.
- **Conservative merging:** auto-merge only at high confidence; otherwise link as a "possible duplicate", record the reason, and never resend it as new.
- **Changes over time:** price changes and reposts update the existing `Apartment`'s observation history (spec §8). Whether they resurface is spec question Q-D2.

### 8.7 Preserving original listing URLs

- Store the **exact URL as received** (raw), plus a normalized form for matching, with tracking parameters such as `utm_*`, `gclid` and `portfolio_ref` removed. **Always deliver the original, never a rewritten or proxied link.**
- For email alerts, the links are often tracking redirects. Store the raw link and, where resolving it is permitted, the final listing URL, along with the email's message-ID and timestamp as provenance.
- Keep every source URL for a merged `Apartment`, so you can open whichever portal you prefer.
- **Photos:** store image URLs and derived assessments, not copies. Several sources' terms restrict reproduction (QuintoAndar, Loft **[C]**), and Imovelweb's robots.txt disallows photo sub-pages **[C]**.

---

## 9. Technical limitations and risks

1. **Bot protection** (Cloudflare) on ZAP, Viva Real and Imovelweb **[C]**. Treat as a hard stop.
2. **Terms prohibitions** on QuintoAndar and Loft **[C]**. Treat as a hard stop for automated collection.
3. **Client-side rendering** on some agency sites (Sergio Castro's search index uses the Inforce Data API) **[C]**. Collecting from such sites means reading the listing pages or the sitemap; calling a private JSON API is not covered by robots.txt intent and should not be done without permission **[E]**.
4. **Unreliable neighborhood filters** at the source **[C]**. Scout must verify location independently.
5. **Unstructured fields** (pets, furnishing, IPTU in free text) on agency sites **[C]**. Extraction will often yield "unknown".
6. **Email-alert sparseness**: alert emails may carry too few fields to pass the hard constraints **[E]**.
7. **Terms drift**: terms change, e.g. QuintoAndar updated 22/10/2026 **[C]**. The registry must re-check them.
8. **LGPD**: listing data about a property is generally not personal data, but **broker and owner names, phones and emails are** **[S]**. Scout should not collect or store contact details beyond the agency's business identity.
9. **Domain uncertainty** for Judice & Araujo, Patrimóvel (apex), Bossa Nova (bnsir) and RJardim **[C/U]**.
10. **Research-environment limits**: the web-fetch tool could not reach the sources, so primary documents were read with plain HTTP requests. The ZAP developer portal, the Imovelweb terms and several agency sites remain unread.

---

## 10. Decisions requiring your approval (before implementation)

| # | Decision | Options | My recommendation |
|---|---|---|---|
| **D1** | Accept that QuintoAndar is reached only via **email alerts plus your forwarded links** (no scraping) | Accept / request permission first / drop | **Accept now, and also request permission** |
| **D2** | Create a **dedicated email inbox** that only receives rental alerts, which Scout reads | Gmail or other provider; forwarding rules from your main inbox | Dedicated inbox; you create it (Scout never creates accounts) |
| **D3** | When an alert lacks a hard-constraint field (IPTU, pets, furnishing), what should Scout do? | (a) mark *needs verification* and send it flagged; (b) hold it until you confirm; (c) Scout fetches that one page (would breach QuintoAndar's terms, **not recommended**) | **(a)**, delivered in a separate, clearly labeled "needs verification" group (spec Q-P1) |
| **D4** | Approve **permitted low-rate collection** from Lopes and Sergio Castro | Approve / approve after I read Sergio Castro's terms / reject | **Approve after a final terms read** |
| **D5** | Contact companies (QuintoAndar/Imovelweb, Grupo OLX, agencies) to request permission or partner access | Yes / no | Yes, but you send it or approve each message |
| **D6** | Add **Apsa, Lucrum, Patrimóvel** to the per-source review queue | Yes / pick some / no | Yes |
| **D7** | Drop Coelho da Fonseca and Bossa Nova SIR; keep Judice & Araujo only as optional | Agree / override | Agree |
| **D8** | Identify **"RJardim"** (exact name or domain) | — | Needed from you |
| **D9** | Confirm whether **seguro incêndio and taxa de serviço** (QuintoAndar's "total") count toward the R$ 6,000 | Count / don't count | Your call (spec Q-C5) |
| **D10** | Obtain a quick **legal review** of automated collection from agency sites | Yes / no | Recommended, low cost |
| **D11** | Keep or revert the **network allowlist** I added to the `scout` cloud environment (12 source hosts, read-only research) | Keep / remove | Keep for now; it will need adjusting for the real hosting anyway |

---

## 11. What remains uncertain

- ZAP, Viva Real and Imovelweb terms text, and whether they offer consumer email alerts.
- Exact fields in QuintoAndar alert emails.
- The official domains and contents of the Judice & Araujo, Patrimóvel and Bossa Nova SIR sites; RJardim's identity.
- Sergio Castro's terms text and its Copacabana residential rental volume.
- Apsa, Lucrum and other administrators: robots.txt, terms, site structure and alert features.
- Whether Loft has any meaningful Rio rental inventory.
- Realistic weekly volume of qualifying listings (1 bedroom, 60 m²+, ≤ R$ 6,000 all-in, pets, unfurnished, under 5 minutes to the beach). It may be **very low**. That fits the spec's "never pad batches" rule, but you should expect many empty runs **[E]**.

---

## 12. Citations and primary sources

### Primary documents read on 2026-12-01 [C]
- QuintoAndar Terms (summary; "Data da última alteração: 22/10/2026"): <https://www.quintoandar.com.br/termos/>
- QuintoAndar robots.txt: <https://www.quintoandar.com.br/robots.txt>
- ZAP Imóveis robots.txt (HTTP 403, Cloudflare block): <https://www.zapimoveis.com.br/robots.txt>
- Viva Real robots.txt (HTTP 403, Cloudflare block): <https://www.vivareal.com.br/robots.txt>
- Imovelweb robots.txt: <https://www.imovelweb.com.br/robots.txt>
- Imovelweb terms (HTTP 403, "Just a moment" challenge): <https://www.imovelweb.com.br/noticias/termos-e-condicoes-de-uso/>
- Loft robots.txt: <https://loft.com.br/robots.txt>
- Loft Termos e Condições de Uso: <https://loft.com.br/institucional/termos-e-condicoes-de-uso>
- Lopes robots.txt: <https://www.lopes.com.br/robots.txt>
- Lopes terms / privacy (updated 08/06/2021): <https://www.lopes.com.br/paginas/termos-e-condicoes>
- Lopes Copacabana rental search: <https://www.lopes.com.br/busca/aluguel/br/rj/rio-de-janeiro/copacabana/tipo/apartamento>
- Lopes sample listing: <https://www.lopes.com.br/imovel/REO1005676/aluguel-apartamento-3-quartos-rio-de-janeiro-ipanema>
- Sergio Castro homepage and robots.txt: <https://www.sergiocastro.com.br/>, <https://www.sergiocastro.com.br/robots.txt>
- Sergio Castro sample listing: <https://www.sergiocastro.com.br/imovel/aluguel+apartamento+1-quarto+higienopolis+rio-de-janeiro+rj+50m2+rs800.00/ID-11915>
- Coelho da Fonseca homepage, robots.txt and privacy policy (updated 01/11/2020): <https://www.coelhodafonseca.com.br/>, <https://www.coelhodafonseca.com.br/robots.txt>, <https://www.coelhodafonseca.com.br/institucional/privacidade>
- Redirects observed: `www.bossanovasir.com.br` → `www.bnsir.com.br`; `www.patrimovel.com.br` → `patrimovel.com.br`; `www.judiceearaujo.com.br`: did not resolve.

### Secondary sources [S]
- QuintoAndar "Farejar imóvel" alerts (email/WhatsApp/app): <https://www.quintoandar.com.br/guias/?p=2441888>, <https://www.quintoandar.com.br/guias/?p=2442529>
- QuintoAndar Marketplace extended to rentals (2026): <https://www.quintoandar.com.br/newsroom/?p=6047>
- QuintoAndar For Business (Imovelweb, Marketplace): <https://quintoandar.com.br/forbusiness>
- QuintoAndar data-protection programme (2026): <https://tiinside.com.br/15/04/2026/quintoandar-lanca-programa-para-reforcar-a-protecao-de-dados-de-proprietarios-e-imobiliarias/>
- QuintoAndar acquires Navent / Imovelweb (2021): <https://forbes.com.br/forbes-money/2021/12/quintoandar-adquire-grupo-argentino-navent-e-expande-na-america-latina/>
- QuintoAndar sample Copacabana listings (cost breakdown, pets, furnishing): <https://www.quintoandar.com.br/imovel/893087362/alugar/apartamento-1-quarto-copacabana-rio-de-janeiro>, <https://www.quintoandar.com.br/imovel/895434551/alugar/studio-1-quarto-copacabana-rio-de-janeiro>
- Grupo OLX / ZAP / DataZAP context: <https://www.bloomberglinea.com.br/tech/dono-de-zap-e-vivareal-grupo-olx-usa-ia-para-acelerar-giro-de-imoveis-e-elevar-margem/>, <https://www.datazap.com.br/wp-content/uploads/2023/01/Midia-Kit-DataZAP-2023.pdf>
- ZAP XML publish-in integration (indirect): <https://www.workana.com/pt/job/ferramenta-de-web-scraping-geracao-de-xml-imobiliario-grupo-zap>
- Judice & Araujo ZAP profile: <https://www.zapimoveis.com.br/imobiliaria/51066/>; Clutch profile: <https://clutch.co/profile/judice-araujo-im-veis>
- Sergio Castro (founder page; listing policy; Diário do Rio): <https://www.sergiocastro.com.br/a-word-from-the-founder>, <https://www.sergiocastro.com.br/en/services/purchase-and-sale>, <https://www.diariodorio.com/sergio-castro-se-torna-maior-anunciante-de-imoveis-do-rio/>
- Coelho da Fonseca (São Paulo focus): <https://portas.com.br/empresas/imobiliarias/coelho-da-fonseca/>, <https://www.infomoney.com.br/?p=3142779>
- Bossa Nova SIR listings (sales): <https://sothebysrealty.ca/en/property/global/region-brazil/rio-de-janeiro-real-estate/3164087/avenida-atlantica-copacabana>, <https://www.luxuryestate.com/a11399745-bossa-nova-sotheby-s-international-realty?pag=26>
- Patrimóvel profile: <https://apto.vc/empresas/patrimovel>
- Apsa (Viva Real advertiser; market reports): <https://www.vivareal.com.br/imovel/apartamento-2-quartos-copacabana-zona-sul-rio-de-janeiro-75m2-aluguel-RS4400-id-2903370039/>, <https://apsa.com.br/wp-content/uploads/2025/09/RII-Rio-de-Janeiro-Agosto-2025.pdf>
- Zona Sul agencies (Lucrum, Selecta, Quintal Carioca, Invexo, GMA, etc.): <https://lucrum.com.br/>, <https://selectaimobiliaria.com.br/>, <https://www.quintalcarioca.com/>, <https://aluguel.invexo.com.br/>, <https://www.grupogma.com.br/>, <https://apartamentosrio.com.br/>, <https://suacasadigital.com.br/imoveis/aluguel/rio-de-janeiro/ipanema/-/apartamento>, <https://www.frassetti.com.br/>
- Renascença: <https://diariodorio.com/imobiliaria-carioca-inaugura-filial-em-florianopolis/>
- Legal context (scraping, LGPD, unfair competition): <https://jus.com.br/artigos/87950/web-sscraping-na-lei-geral-protecao-de-dados-pessoais>, <https://jus.com.br/artigos/87036/venda-e-locacao-de-imoveis-e-protecao-dos-dados-pessoais>, <https://www.conjur.com.br/dl/anuncios-frete.pdf>, <https://monitormercantil.com.br/data-scraping-e-a-responsabilidade-do-controlador/>
- CRECI verification guidance: <https://nradvocacia.com.br/consultar-creci-corretor-imoveis/>

---

## Change log

| Date | Change |
|---|---|
| 2026-12-01 | Initial Phase 02 source research. |
