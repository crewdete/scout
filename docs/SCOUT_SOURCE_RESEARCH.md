# Scout — Phase 02: Rental Source Research

**Status:** Research only. Nothing in this document has been implemented.
**Research dates:** 2026-12-01 (initial pass and final update, same day)
**Governing document:** [`SCOUT_SPEC.md`](./SCOUT_SPEC.md) (not modified by this phase; §12 lists the amendments proposed for Phase 03)
**Decision status:** User decisions D1–D11 are recorded in §2. Phase 03 awaits user approval.

---

## 0. How to read this document

Every finding carries an evidence label:

| Label | Meaning |
|---|---|
| **[C]** Confirmed | Read directly from the source's own server on 2026-12-01 (robots.txt, terms/policy page, or public page), quoted or summarized from that text. |
| **[S]** Secondary | Reported by a web-search result, news article, directory, or third-party portal. Plausible but not verified against the source itself. |
| **[U]** Unknown | Not determined. Must be verified before relying on it. |
| **[E]** Estimate | My judgment from the evidence; explicitly an opinion. |

### Method and its limits

- **Primary documents** (robots.txt, terms and privacy pages, a small number of public pages) were fetched with a self-identifying client string (`scout-research/0.1 (… compliance check)`). There was no browser impersonation, no login and no CAPTCHA or bot-wall bypass. Where a site refused the client, the refusal is the finding and nothing further was attempted.
- **Network access:** with user approval, the research environment's allowlist was extended to the hosts under study. Hosts dropped by decisions D7 and D8 have since been removed (see §2, D11).
- **Not done:** no bulk collection; no listing pages from any site whose terms prohibit automated extraction; no calls to private or undocumented JSON APIs; no accounts; no subscriptions; no contact with any company.
- **This is not legal advice.** A legal review is required before production deployment (D10).

---

## 1. Executive summary

1. **The major portals cannot be legitimately automated today.**
   - **QuintoAndar** prohibits web scraping in its terms (updated 22/10/2026) **[C]**.
   - **Loft** prohibits "scrapping" **[C]**.
   - **ZAP Imóveis**, **Viva Real** and **Imovelweb** are behind Cloudflare bot walls **[C]**.
   - Per D1, QuintoAndar is used **only through information and links you provide yourself**.
2. **The agency websites examined have very little Copacabana rental inventory, and none of it currently meets Scout's criteria** **[C]**:
   - **Lucrum:** 6 Copacabana rentals; 0 qualify.
   - **Lopes:** its "4 Copacabana rentals" are really 1 Copacabana rental (over budget) plus listings in Ipanema, Botafogo and Flamengo, one of them a sale.
   - **Sergio Castro:** no Copacabana residential rentals visible.
   - **Patrimóvel:** its own site has no rental section at all.
   - **APSA:** its server refused all requests, including robots.txt.
3. **Terms and access status:**
   - **Lopes** and **Lucrum** allow crawling in robots.txt. Their published policies contain no clause against automated access **[C]**.
   - **Sergio Castro** publishes **no terms of use or privacy policy that could be found** **[C]**. Its robots.txt allows everything, but its listing search loads through a private third-party API **[C]**.
   - **Correction:** the first version of this document said Sergio Castro's footer linked to a Terms page. That was wrong; the match came from Loft's page. It is fixed in §4.2.
4. **Sources worth pursuing:**
   - **Lucrum** is the best agency candidate: a Copacabana specialist with high-quality, complete listings.
   - **Lopes** is a secondary, low-yield candidate.
   - **Sergio Castro**, **Patrimóvel** and **APSA** are not worth integrating now.
   - Most qualifying apartments will realistically come from **links you share**, unless portal permission is obtained later (requires your approval under D5) **[E]**.
5. **Communication architecture (your requirement):**
   - All discoveries and conversation live **inside Scout's own chat frontend**.
   - Scheduled runs write discoveries to persistent backend storage.
   - The frontend retrieves anything you missed when you return.
   - Optional device notifications may only say "new discoveries" and carry no listing details.
   - **No email, WhatsApp, Telegram or other messaging integration.** Email alerts have been removed from the proposed architecture.

---

## 2. Recorded user decisions (2026-12-01)

| # | Decision | Effect on this research / architecture |
|---|---|---|
| **D1** | QuintoAndar only through **information you explicitly provide or links you share**. **No email-alert integration.** | QuintoAndar has no automated channel. See §7.3 for how shared links are handled. |
| **D2** | **Rejected:** no dedicated email inbox. | The email-alert channel is removed entirely. |
| **D3** | Approved with a distinction: listings with unknown hard requirements go to a separate **"Needs verification"** category and are **never presented as fully qualified matches**. | Two separate delivery categories (§7.5). Proposed amendment to spec §5.3 and Q-P1 (§12). |
| **D4** | Conditional: investigate Lopes and Sergio Castro further, including terms, before recommending integration. | Done (§4.1, §4.2). |
| **D5** | **No contact with companies or external requests without your explicit approval.** | Partnership requests appear only as options for you to approve. |
| **D6** | Investigate APSA, Lucrum and Patrimóvel. | Done (§4.3–§4.5). |
| **D7** | Remove Coelho da Fonseca and Bossa Nova Sotheby's from the priority list. | Removed; their hosts were dropped from the allowlist. |
| **D8** | Remove RJardim for now. | Removed. |
| **D9** | The **R$ 6,000 maximum includes rent, condomínio, IPTU and mandatory recurring rental charges**, including **mandatory fire insurance and service fees**. Personal utilities remain excluded. | Budget check must include seguro incêndio and taxa de serviço when mandatory. If a source doesn't say whether such charges apply, the listing is **unknown**, not passing. Resolves spec Q-C5 (§12). |
| **D10** | Legal review **before production deployment**. | Recorded as a deployment gate. |
| **D11** | Keep the network allowlist temporarily; review and minimize it after research. | Allowlist now: QuintoAndar, ZAP, Viva Real, ZAP developers, Imovelweb, Loft, Lopes, Sergio Castro, Patrimóvel (www + apex), APSA (www + apex), Lucrum (www + apex). Minimization proposal in §11. |

---

## 3. Scout requirements that shape source selection

From `SCOUT_SPEC.md`, as amended by the decisions above:

- **Hard budget ceiling R$ 6,000** for aluguel + condomínio + IPTU + mandatory recurring rental charges (D9). If any component is unknown, the listing cannot be fully qualified (spec §4.2, D3).
- **One bedroom, 60 m² or more, pets allowed, unfurnished or semi-furnished**, plus the aesthetic hard constraints (spec §4.3).
- **Under 5 minutes' walk to the beach, in a desirable area** (spec §4.1). Scout needs a street name or coordinates and must verify location itself (see the Lopes findings in §4.1).
- **No circumvention, honest coverage reporting** (spec §3.6, §3.7).
- **Original URL and provenance preserved** (spec §3.3).
- **All communication inside Scout's own frontend** (new requirement; §7).

---

## 4. Final investigation: Lopes, Sergio Castro, Lucrum, Patrimóvel, APSA

### 4.1 Lopes — national agency network

| Question | Finding |
|---|---|
| Identity | Footer: "LPS SÃO PAULO CONSULTORIA DE IMÓVEIS LTDA – CRECI 024073-J – CNPJ 15.673.605/0001-10" **[C]**. A national network with associated agencies and brokers **[S]**. |
| robots.txt | `User-agent:*` · `Disallow:/campanhas/*` · `Disallow:/associado/*` · `Sitemap: https://www.lopes.com.br/sitemaps/sitemap-index.xml` **[C]**. Search (`/busca/…`) and listing (`/imovel/…`) pages are not disallowed. |
| Terms of use | The only legal link on the homepage is `/paginas/termos-e-condicoes` **[C]**. Despite its name, it is a **privacy policy** ("Esta política foi atualizada pela última vez em 08 de junho de 2021") and contains **no clause on robots, scraping, automated collection or content reproduction** **[C]**. A separate "Termos de uso e política de privacidade" for **associated brokers** exists at `/campanha/termos-corretor-associado` **[S]**; it governs brokers, not site visitors. |
| Access | Pages load without login and are **server-rendered**: cost data is in the HTML, with no private API needed **[C]**. |
| Copacabana rental inventory | The page `/busca/aluguel/br/rj/rio-de-janeiro/copacabana/tipo/apartamento` says **"4 Apartamentos para alugar em Copacabana"** **[C]**. The four listings it actually returns **[C]**: |
| | • REO919805: **Copacabana**, Rua Anita Garibaldi, 103 m², 3 bedrooms, aluguel R$ 5.000 + cond. R$ 1.897 + IPTU R$ 344 = **R$ 7.241** (over budget; 3 bedrooms) |
| | • REO1005676: **Ipanema**, Rua Visconde de Pirajá, 110 m², 3 bedrooms, R$ 8.000 + 1.500 + 528 |
| | • REO969248: **Botafogo**, 2 bedrooms (rental) |
| | • REO923162: **Flamengo**, 3 bedrooms, **a sale** listed among rentals |
| Listing detail | Street, aluguel, condomínio, IPTU, area, free-text description, photo count (27 in sample), map **[C]**. Pets and furnishing appear only in free text **[C]**. Mandatory insurance and service fees: not shown **[C, sample]**. The responsible associated agency was not visible **[U]**. |
| Data reliability | Its neighborhood and transaction filters **leak** (other neighborhoods, a sale among rentals) **[C]**. Scout must check location and rental status itself. |
| **Assessment** | **Permissible and technically easy, but very low yield**: 1 actual Copacabana rental, which doesn't qualify **[C]**. **Recommendation:** a low-priority secondary source. Integrate only if a cheap, permitted adapter is justified. Re-check inventory before building it. |

### 4.2 Sergio Castro Imóveis — established agency

| Question | Finding |
|---|---|
| Identity | Founded 1949 ("77 anos de tradição no Rio de Janeiro"); footer "Creci 0250"; Copacabana branch at **Rua Constante Ramos, 61, Loja B** **[C]**. Member links to Secovi Rio, ABADI, ADEMI, FIABCI **[C]**. Reclame Aqui: 27 complaints, including an alleged unreturned rental deposit; not enough reviews for a reputation score **[S]**. |
| robots.txt | `User-agent: *` / `Disallow:` (empty): **everything allowed**; no sitemap **[C]**. |
| **Terms of use: verified absent** | **Correction to the initial version:** the homepage has **no link to terms of use or a privacy policy** **[C]**. The earlier statement came from mixed-up command output (it was Loft's footer). Requests to `/termos-de-uso`, `/termos-e-condicoes`, `/termos`, `/politica-de-privacidade`, `/privacidade`, `/politica-privacidade`, `/lgpd` and `/aviso-de-privacidade` all return **HTTP 200 with content identical to a deliberately non-existent path** (`/pagina-inexistente-xyz123`), i.e. a catch-all "not found" page **[C]**. A web search found no terms document on the domain **[S]**. **Result: no published terms, so no explicit permission and no explicit prohibition.** |
| Site architecture | Built on **Inforce Data** **[C]**. Rental search (`/aluguel/imoveis`) and the Copacabana page (`/copacabana`) contain **no listings in their server HTML**; the Copacabana page renders "Ops! Nenhum imóvel encontrado" until client-side code loads results from `lin01-api-site-release.inforcedata.com.br` **[C]**. Collecting from search would mean calling a **private third-party API**, which this research does not do and does not recommend without permission **[E]**. Individual listing pages are server-rendered (street, area, bedrooms, description with condomínio and IPTU in text) **[C]**. |
| Copacabana rental inventory | Homepage showcase: **no Copacabana residential rentals** (rentals shown were commercial, Centro, Barra and Higienópolis) **[C]**. Search-indexed Copacabana items were sales and an 800 m² commercial floor **[S]**. A search snippet mentioned an 85 m², 3-bedroom Copacabana rental showcase **[S]**, not seen in the HTML today. |
| **Assessment** | **Not recommended for integration now.** The legal basis is unclear (no terms), listing discovery requires a private API, and the visible Copacabana residential rental inventory is about zero. Reconsider only with written permission from Sergio Castro (needs D5 approval). |

### 4.3 Lucrum Imobiliária — Copacabana specialist (D6)

| Question | Finding |
|---|---|
| Identity | "Lucrum Imobiliária – CRECI: 4134J" (site footer) **[C]**. Self-described: "especializada em aluguel, administração e venda em Copacabana, Ipanema, Leblon, Zona Sul, Barra e Região" **[C]**. Office map pin in Copacabana, near Posto 6 **[C]**. The claimed 1992 founding is unverified **[S]**. |
| robots.txt | `User-agent: *` / `Disallow:` (empty): **everything allowed**; `Sitemap: https://lucrum.com.br/sitemap_index.xml` (Yoast/WordPress) **[C]**. |
| Terms / policy | Only a **privacy policy** (`/politica-de-privacidade/`, "atualizada pela última vez em 01 de outubro de 2021") **[C]**. **No clause on robots, scraping, automated collection or content reproduction** **[C]**. No separate terms of use found **[C]**. |
| Site architecture | WordPress with an "impacto-imoveis" plugin, backed by the **Imoview** real-estate CRM **[C]**. The rental search URL `/aluguel/apartamento/rio-de-janeiro:copacabana/?ordenar=valor_asc` is **server-rendered** with result count, rent, area and bedrooms **[C]**. Listing pages (`/imovel/{code}/`) are server-rendered **[C]**. |
| Copacabana rental inventory | **"6 Imóveis encontrados"** **[C]**: |
| | • 6880: 1 bedroom, **20 m²**, R$ 3.300 (fails ≥ 60 m²) |
| | • (no code): 1 bedroom, **30 m²**, R$ 3.600 (fails ≥ 60 m²) |
| | • 6866: 2 bedrooms, 75 m², R$ 5.600 (fails 1-bedroom; total over budget once condomínio is added) |
| | • 6839: 3 bedrooms, 90 m², Rua Constante Ramos, R$ 5.800 + cond. 1.403,00 + IPTU 316,70 = **R$ 7.519,70** (fails) |
| | • 6883: 3 bedrooms, 90 m², R$ 6.990 (fails) |
| | • 6785: 5 bedrooms, 300 m², R$ 14.500 (fails) |
| | **0 of 6 qualify today.** |
| Listing quality | Sample (6839): street, condomínio, IPTU, total area, **31 photos**, and a detailed description noting **"piso taco de madeira"**, "claro e arejado", "banheiro social reformado" **[C]**. These are exactly the aesthetic signals Scout ranks on. Pets and furnishing are not structured fields and appear only in text, if at all **[C]**. Mandatory insurance and service fees: not shown **[C, sample]**. |
| **Assessment** | **Best agency candidate.** A Copacabana specialist, permissive robots.txt, no prohibitive terms, server-rendered pages, rich descriptions. Inventory is small (about 6 Copacabana rentals) and nothing qualifies today, so expected yield is **occasional** **[E]**. **Recommendation:** primary automated agency source, subject to the D10 legal review and your approval. |

### 4.4 Patrimóvel — agency (D6)

| Question | Finding |
|---|---|
| Identity | Footer: "© 2025 Patrimóvel Imobiliária – CRECI CJ 9272" **[C]**. |
| robots.txt | `User-agent: *` / `Disallow:` (empty), Yoast sitemap **[C]**. |
| Terms / policy | Privacy policy only (`/politica-de-privacidade/`); no clause on automated collection found **[C]**. |
| Business focus | The site covers **launches and sales only**: "Lançamentos" by neighborhood (including Copacabana), "Prontos" (ready units for sale) and "Lojas" **[C]**. The homepage text contains **zero occurrences of "aluguel", "alugar" or "locação"** **[C]**. |
| Rentals | Patrimóvel-branded Copacabana rentals seen earlier were on **Imovelweb via an "Arbo + Patrimóvel Administradora" partnership** **[S]**, i.e. not on its own site, and Imovelweb is bot-walled **[C]**. |
| **Assessment** | **Not viable as a rental source.** Its own site has no rental inventory, and its rentals appear only on a portal Scout cannot access. Remove from the integration list. |

### 4.5 APSA — rental administrator (D6)

| Question | Finding |
|---|---|
| Identity | CRECI 00253-J-RJ (as shown on Viva Real); 582 listings on Viva Real; publishes Rio rental-market reports **[S]**. |
| Access | **Both `www.apsa.com.br` and `apsa.com.br` return HTTP 403 for every path, including `/robots.txt`**, served by APSA's own AWS load balancer (`server: awselb/2.0`) **[C]**. This is the site refusing this client, not the research environment. Per Scout's rules, no workaround was attempted. |
| Terms / inventory | Not readable **[U]**. |
| **Assessment** | **Not viable for automated access** as things stand. APSA's listings appear on ZAP and Viva Real **[S]**, which are also inaccessible. APSA remains reachable **only through links you share**. Asking APSA for access would need your approval (D5). |

---

## 5. Earlier findings (initial pass, unchanged unless noted)

### 5.1 QuintoAndar — professional platform (user priority; D1 applies)

- **Terms prohibit scraping** **[C]**: *"É proibido usar a plataforma para fins ilegais (como lavagem de dinheiro), se passar por outra pessoa ou **tentar extrair dados (web scraping) e copiar nosso conteúdo**."* — <https://www.quintoandar.com.br/termos/>, "Data da última alteração: 22/10/2026".
- **Content ownership** **[C]**: *"Você recebe uma licença limitada apenas para usar os serviços, não para copiá-los."*
- **robots.txt** allows most paths but disallows `/busca`, `/alertas`, `/favoritos` and listing sub-pages (`/imovel/*/descricao`, `/imovel/*/detalhes-imovel`, …) **[C]**. robots.txt does not override the terms.
- **Data quality:** itemized aluguel, condomínio, IPTU, **seguro incêndio**, **taxa de serviço** and total; structured "aceita pet" and "mobiliado" **[S]**. Under D9, **QuintoAndar's total is close to Scout's budget definition**, because it includes the mandatory fees.
- **Relevance:** Copacabana 1-bedroom listings of 80–85 m² exist on QuintoAndar **[S]**. It is likely the richest pool of qualifying candidates **[E]**.
- **Channel (D1):** only information and links you provide. No automated access, no email alerts.

### 5.2 ZAP Imóveis and Viva Real — professional marketplaces (Grupo OLX)

- robots.txt and pages returned **HTTP 403 Cloudflare "Sorry, you have been blocked"** to a self-identified client **[C]**. Terms unreadable **[U]**.
- No public read API; the documented XML integration is for agencies publishing listings in **[S]**.
- Advertiser profiles show agency CRECI numbers **[S]**.
- **Channel:** links you share only.

### 5.3 Imovelweb — marketplace (QuintoAndar group since 2021 [S])

- robots.txt readable **[C]** (disallows APIs, photo, video and floor-plan sub-pages, and deep pagination). The terms page served a **Cloudflare "Just a moment" challenge** **[C]**.
- **Channel:** links you share only.

### 5.4 Loft

- Partner T&C: *"É proibido ao PARCEIRO … fazer scrapping e/ou engenharia reversa do Conteúdo LOFT … sem o consentimento prévio e expresso da LOFT."* **[C]** Rio rental inventory unproven **[U]**.
- **Channel:** links you share only; low priority.

### 5.5 Removed from the research list

- **Coelho da Fonseca** (D7): São Paulo only; its homepage has no Rio mention **[C]**.
- **Bossa Nova Sotheby's** (D7): sales-focused; the domain redirects to `bnsir.com.br` **[C/S]**.
- **RJardim** (D8): not identified.
- **Judice & Araujo:** off-budget luxury broker; domain unverified **[S]**. Not pursued; reachable via links you share.

---

## 6. Copacabana inventory and relevance (summary)

Counts are from the server-rendered pages on 2026-12-01 **[C]**, except where marked.

| Source | Copacabana residential rentals visible | Qualifying under Scout's hard constraints | Data completeness for Scout | Automated access status |
|---|---|---|---|---|
| Lucrum | 6 | **0** | High (street, cond., IPTU, area, 31 photos, rich text) | Permitted by robots; no prohibitive terms |
| Lopes | 1 (search claims 4) | **0** | Medium–high (cost trio, street, photos) | Permitted by robots; no prohibitive terms |
| Sergio Castro | ~0 visible | **0** | Medium (detail pages) | Robots allows; **no terms**; search via private API |
| Patrimóvel | 0 (no rental section) | — | — | Robots allows; irrelevant inventory |
| APSA | Unknown | Unknown | Unknown | **Refused by server** |
| QuintoAndar | Many **[S]** | Some plausible (1-bedroom, 80–85 m²) **[S]** | Very high (itemized incl. mandatory fees, pets, furnishing) **[S]** | **Prohibited**; links you share only |
| ZAP / Viva Real / Imovelweb | Many **[S]** | Unknown | High **[S]** | **Bot-walled**; links you share only |

**Interpretation [E]:**
- The apartments you want are rare: 1 bedroom, 60 m² or more, all-in at most R$ 6,000, pets allowed, unfurnished, under 5 minutes from the beach.
- The **permissible automated sources hold a small fraction of Copacabana's rental market**, and none of their current listings qualify.
- Scout's scheduled 08:00/16:00 runs over Lucrum (and optionally Lopes) will usually find **nothing new**. That is consistent with the "never pad batches" rule, but it means:
  - most real candidates will come from **links you share** (QuintoAndar, ZAP, Viva Real, other portals);
  - meaningfully better autonomous coverage would require **permission from a portal** (needs your D5 approval), or more vetted Copacabana agencies with permissive terms (§9, option B).

---

## 7. Discovery and communication architecture (revised)

### 7.1 Principles

- **One communication channel: Scout's own chat frontend.** No email, WhatsApp, Telegram, SMS or third-party messaging, inbound or outbound.
- **Discovery channels are inbound-only data sources.** Delivery to you is always through the Scout backend and frontend.
- **Every source must have a recorded permission basis** before Scout touches it.

### 7.2 Discovery channels

| Channel | Sources | Mode |
|---|---|---|
| **A. Permitted agency collection** (scheduled 08:00 and 16:00 America/Sao_Paulo) | **Lucrum** (primary); **Lopes** (optional, secondary) | Server-rendered public pages only; honest client identity; low rate (twice daily, a handful of pages); no private APIs |
| **B. User-provided listings** (any time, via the chat) | QuintoAndar (D1), ZAP, Viva Real, Imovelweb, APSA, Sergio Castro, any other site | You paste a link, text or screenshots into the chat; Scout records and evaluates them (see §7.3) |
| **C. Future, only with your approval** | Portal or agency permission or partnership (D5) | Added to the source registry only after written permission |

**Removed:** email-alert ingestion, dedicated inbox, newsletter parsing, search-engine scraping.

### 7.3 Handling links you share (D1)

- Scout stores the **exact URL you shared**, with a timestamp and "shared by user" provenance.
- **For sites whose terms prohibit automated extraction (QuintoAndar, Loft) or that block automated clients (ZAP, Viva Real, Imovelweb, APSA), Scout should not fetch the page itself** **[E]**. It works from what you provide: pasted listing text, screenshots or photos you upload, and your own notes. Fields you don't provide are **unknown**, so the listing goes to **Needs verification** (D3).
- For sites in the source registry with a permitted access basis (e.g. Lucrum), Scout may fetch the shared page.
- **Open question for you:** whether Scout may fetch a single page you explicitly share from a site that prohibits scraping. My recommendation is **no**, pending the D10 legal review (decision P3-1 in §10).

### 7.4 Source registry and compliance gate

For every source, Scout should store:
- its access mode (`permitted_crawl`, `user_provided`, `partner`);
- the permission basis (e.g. "robots.txt allows all; privacy policy 01/10/2021 has no automation clause; reviewed 2026-12-01");
- robots.txt and policy snapshots with dates;
- its rate limit and client identity;
- its health (last success or failure and the reason).

Enforcement rules:
- **No collection without a registry entry that permits it.**
- **Auto-suspend** a source if its robots.txt or terms change, or if it starts refusing requests; then tell you in the chat.

### 7.5 Delivery to the Scout frontend (persistent, in-app)

**Flow:**
1. **A scheduled run** (08:00 and 16:00):
   1. collect → normalize → merge duplicates;
   2. hard-constraint check (pass, fail or unknown, with the D9 budget definition);
   3. score → curate;
   4. write the results to persistent storage as a **discovery batch**.
2. **The discovery batch becomes part of the conversation.** It is stored as a Scout message in your persistent chat thread, referencing **apartment cards** (listing snapshot, photos as source URLs, cost breakdown with provenance, beach distance, the reason it was selected, uncertainties, original URL).
3. **Two strictly separate categories** (D3):
   - **Qualified discoveries**: every hard constraint passed with verified data; up to 5 per batch; never padded.
   - **Needs verification**: promising listings with one or more **unknown** hard requirements (never a failed one). These are clearly labelled, list exactly what is missing, are **never presented as qualified**, and are kept separate from the qualified group and from its count of 5.
4. **Persistence and catch-up:**
   - Everything (batches, cards, chat messages, feedback, preference changes) is stored server-side, independent of whether you're online.
   - The frontend fetches **everything since its last-seen position** when you return (a cursor or "unread since" query), so **missed discoveries are always retrievable**.
   - Each card's status (new, seen, saved, rejected, discussed) is stored server-side.
5. **Live updates (optional):** while the app is open, the backend may push new messages over a live connection. This is a convenience only: the stored conversation is the source of truth.
6. **Device notifications (optional, later):** an OS or browser push may say only *"Scout has N new discoveries"* and open the app. **No listing details, photos or conversation content in the notification.** It is not a communication channel.
7. **Conversation and learning:**
   - You reply in the same thread: ask about a card, reject, save, discuss, change preferences.
   - The backend stores the message, turns relevant feedback into structured preference updates (spec §7), and confirms the change in the chat.
   - Later runs use the updated profile.

**Backend interfaces implied** (for Phase 03 design; no technology chosen here):
- a conversation history API (paginated, with a resume cursor);
- a discoveries / apartment-card API with status;
- a send-message API;
- a per-listing feedback API;
- preference profile and change-history APIs;
- an optional live update stream;
- an optional notification-token registration.

### 7.6 Professionalism signals (ranking, not filtering)

These carry over from the initial version:
- a verifiable CRECI-J, checked against the CRECI-RJ registry;
- years active and a physical Zona Sul office;
- listing completeness, photo count and quality;
- internal consistency;
- Scout's own track record with that agency;
- your feedback.

Anti-signals:
- no CRECI;
- prices far below market;
- recycled photos;
- requests for payment before a visit.

A private landlord is never excluded; it simply gets no professional-representation boost.

Current CRECI evidence: Lucrum 4134-J **[C]**; Lopes 024073-J **[C]**; Patrimóvel CJ 9272 **[C]**; Sergio Castro 0250 **[C]**; APSA 00253-J **[S]**.

### 7.7 Inaccessible sources

- Record the cause (`blocked_by_server`, `bot_protection`, `terms_prohibit`, `no_terms_private_api`, `http_error`, `timeout`).
- Never work around a block.
- Report coverage honestly in each run's summary message in the chat, e.g. *"Checked Lucrum and Lopes; no new qualifying listings."*

### 7.8 Duplicates and original URLs

These are unchanged from the initial version:
- One canonical `Apartment` with many `SourceListing`s, including links you shared.
- Match signals: street and number, building, area ±2 m², bedrooms, condomínio and IPTU values, agency codes, photo perceptual hashes (hashes only), description similarity.
- Conservative merging; recorded reasons.
- Always store and deliver the **exact original URL**, plus a normalized form used only for matching.
- Store photo URLs and derived assessments, not copies.

---

## 8. Comparison table (final)

| Source | Category | Professional positioning | Copacabana rental presence | Access status | Info quality | Photos | Restrictions | **Recommendation** |
|---|---|---|---|---|---|---|---|---|
| **Lucrum** | Professional agency (Copacabana specialist) | CRECI 4134-J; Copacabana office **[C]** | 6 listings, 0 qualifying **[C]** | Robots allows all; no automation clause **[C]** | High | 31 in sample **[C]** | Privacy policy only | **Pursue: primary automated source** |
| **Lopes** | Professional agency network | CRECI 024073-J **[C]** | 1 real listing, 0 qualifying; filter leaks **[C]** | Robots allows search and listings; no automation clause **[C]** | Medium–high | 27 in sample **[C]** | Privacy policy only | **Optional secondary**; low yield |
| **Sergio Castro** | Professional agency (1949) | Creci 0250; Copacabana branch **[C]** | ~0 visible **[C]** | Robots allows all; **no terms published**; search via private API **[C]** | Medium | Yes **[C]** | Unclear legal basis | **Do not integrate now** |
| **Patrimóvel** | Agency (launches and sales) | CRECI CJ 9272 **[C]** | **None on own site** **[C]** | Robots allows all **[C]** | — | — | — | **Drop** |
| **APSA** | Rental administrator | CRECI 00253-J **[S]** | Unknown | **Server refuses (403) incl. robots.txt** **[C]** | — | — | — | **Links you share only** |
| **QuintoAndar** | Professional platform | High | Many **[S]** | **Terms prohibit scraping** **[C]** | Very high **[S]** | Yes **[S]** | No scraping or copying | **Links you share only (D1)** |
| **ZAP / Viva Real** | Professional marketplaces | High | Many **[S]** | **Cloudflare block** **[C]** | High **[S]** | Yes **[S]** | Unknown terms | **Links you share only** |
| **Imovelweb** | Marketplace | Medium–high | Present **[S]** | **Bot challenge** **[C]** | Medium **[S]** | Yes **[S]** | Unknown terms | **Links you share only** |
| **Loft** | Platform / agency tech | Medium | Few **[S]** | **Terms prohibit scraping** **[C]** | Low **[S]** | Yes **[S]** | No scraping | **Links you share only** |
| **OLX** | Individual classifieds | Low | — | — | — | — | — | **Excluded** |

---

## 9. Sources worth pursuing: recommendation

**Pursue:**
1. **Lucrum**: primary automated agency source.
2. **Links you share**: the main path for QuintoAndar and all portals.

**Optional:**
3. **Lopes**: a secondary automated source if a simple adapter is justified despite the low yield. Re-check inventory first.

**Not now:** Sergio Castro (no terms, private API, no visible inventory); Patrimóvel (no rentals); APSA (refuses access); all bot-walled or prohibiting portals.

**Options to improve autonomous coverage** (each requires your explicit approval; nothing has been done):
- **A.** Ask QuintoAndar, Grupo OLX or APSA for written permission or partner access (D5).
- **B.** Run the same per-source review on **more Copacabana-focused agencies** with permissive robots and terms, to grow channel A. The candidates are from earlier search results and remain unverified **[S]**: Quintal Carioca, Selecta, Apartamentos Rio, Sua Casa Digital, Frassetti.
- **C.** Accept low autonomous yield and rely mainly on links you share.

---

## 10. Decisions requiring your approval before Phase 03

| # | Decision | Recommendation |
|---|---|---|
| **P3-1** | May Scout fetch a single page **you explicitly share** from a site whose terms prohibit scraping (QuintoAndar, Loft) or that blocks automated clients? | **No.** Work from the text and screenshots you provide, until the legal review (D10). |
| **P3-2** | Approve **Lucrum** as the first automated source (subject to D10 before production). | Approve |
| **P3-3** | Include **Lopes** as an optional secondary source? | Defer; re-check its inventory at the start of implementation |
| **P3-4** | Pursue option A, B or C (§9) to improve autonomous coverage? | **B now** (research only); A only if you choose to |
| **P3-5** | Approve the spec amendments in §12 (communication channel, D3 categories, D9 budget definition, source-access rules). | Approve; applied at the start of Phase 03 |
| **P3-6** | Network allowlist minimization (§11). | Approve after Phase 03 planning |

---

## 11. Network allowlist minimization proposal (D11)

The current research allowlist is listed in §2, D11. Proposed minimal set once research ends:

- **Keep for development:** `lucrum.com.br`, `www.lucrum.com.br` (and `www.lopes.com.br` if P3-3 is approved).
- **Remove:** `www.quintoandar.com.br`, `www.zapimoveis.com.br`, `www.vivareal.com.br`, `developers.grupozap.com`, `www.imovelweb.com.br`, `loft.com.br`, `www.sergiocastro.com.br`, `www.patrimovel.com.br`, `patrimovel.com.br`, `apsa.com.br`, `www.apsa.com.br`.

These rules apply only to this cloud research and development environment. The production host's network policy will be designed in Phase 03.

---

## 12. Proposed `SCOUT_SPEC.md` amendments (not applied; for Phase 03 approval)

1. **§6 Notifications → "In-app delivery":** all discoveries and conversation are delivered exclusively inside Scout's own frontend through persistent backend storage. Missed discoveries are retrievable via a catch-up query. Optional device notifications carry no listing content. Email, WhatsApp, Telegram and other messaging integrations are prohibited.
2. **§4.2 Budget:** the total includes **mandatory recurring rental charges** (e.g. mandatory fire insurance, service fees) in addition to aluguel, condomínio and IPTU (D9). This resolves Q-C5.
3. **§5.3 Unknowns / Q-P1:** listings with unknown hard requirements go to a separate **Needs verification** category, never presented as qualified (D3).
4. **New §: Source access policy:** every source needs a recorded permission basis; no collection from sites whose terms prohibit it or that block automated clients; no private APIs without permission; QuintoAndar only via user-provided information and links (D1); no external contact without approval (D5); legal review before production (D10).
5. **§2 Exclusions:** add email alerts and dedicated inboxes as excluded discovery channels (D1, D2).

---

## 13. What remains uncertain

- Whether Scout may fetch user-shared pages from scraping-prohibiting sites (P3-1; legal review).
- Lopes' responsible affiliate agency per listing, and whether Lopes shows mandatory fees.
- Whether Lucrum and Lopes list mandatory insurance or service fees. If not, budget status under D9 is **unknown** unless their listings state that no such fees apply. This may push many agency listings into Needs verification **[E]**.
- APSA's site contents, terms and inventory (server refuses access).
- Sergio Castro's actual Copacabana inventory behind its private API.
- Realistic qualifying volume. Today's permitted sources show **0 qualifying listings**; it is unknown how often one appears.

---

## 14. Citations and primary sources

### Primary documents read on 2026-12-01 [C]

**Final update**
- Lucrum robots.txt: <https://lucrum.com.br/robots.txt>
- Lucrum homepage (CRECI 4134J): <https://lucrum.com.br/>
- Lucrum privacy policy (updated 01/10/2021): <https://lucrum.com.br/politica-de-privacidade/>
- Lucrum Copacabana rentals: <https://lucrum.com.br/aluguel/apartamento/rio-de-janeiro:copacabana/?ordenar=valor_asc>
- Lucrum sample listing: <https://lucrum.com.br/imovel/6839/>
- Patrimóvel robots.txt, homepage and privacy policy: <https://patrimovel.com.br/robots.txt>, <https://patrimovel.com.br/>, <https://patrimovel.com.br/politica-de-privacidade/>
- APSA (HTTP 403 from `awselb/2.0` on all paths): <https://www.apsa.com.br/robots.txt>, <https://apsa.com.br/robots.txt>
- Sergio Castro homepage, robots.txt and Copacabana page: <https://www.sergiocastro.com.br/>, <https://www.sergiocastro.com.br/robots.txt>, <https://www.sergiocastro.com.br/copacabana>
- Sergio Castro catch-all test (identical content): <https://www.sergiocastro.com.br/termos-de-uso>, <https://www.sergiocastro.com.br/politica-de-privacidade>, <https://www.sergiocastro.com.br/lgpd>, <https://www.sergiocastro.com.br/pagina-inexistente-xyz123>
- Lopes Copacabana rental search: <https://www.lopes.com.br/busca/aluguel/br/rj/rio-de-janeiro/copacabana/tipo/apartamento>

**Initial pass**
- QuintoAndar terms (22/10/2026) and robots.txt: <https://www.quintoandar.com.br/termos/>, <https://www.quintoandar.com.br/robots.txt>
- ZAP and Viva Real robots.txt (Cloudflare 403): <https://www.zapimoveis.com.br/robots.txt>, <https://www.vivareal.com.br/robots.txt>
- Imovelweb robots.txt and terms (challenge): <https://www.imovelweb.com.br/robots.txt>, <https://www.imovelweb.com.br/noticias/termos-e-condicoes-de-uso/>
- Loft robots.txt and T&C: <https://loft.com.br/robots.txt>, <https://loft.com.br/institucional/termos-e-condicoes-de-uso>
- Lopes robots.txt, policy (08/06/2021) and sample listing: <https://www.lopes.com.br/robots.txt>, <https://www.lopes.com.br/paginas/termos-e-condicoes>, <https://www.lopes.com.br/imovel/REO1005676/aluguel-apartamento-3-quartos-rio-de-janeiro-ipanema>
- Sergio Castro sample listing: <https://www.sergiocastro.com.br/imovel/aluguel+apartamento+1-quarto+higienopolis+rio-de-janeiro+rj+50m2+rs800.00/ID-11915>
- Coelho da Fonseca homepage and robots.txt (removed, D7): <https://www.coelhodafonseca.com.br/>

### Secondary sources [S]
- Lopes associated-broker terms: <https://www.lopes.com.br/campanha/termos-corretor-associado>
- Sergio Castro on Reclame Aqui: <https://www.reclameaqui.com.br/empresa/sergio-castro-imoveis/lista-reclamacoes/>; search-indexed Copacabana pages: <https://www.sergiocastro.com.br/copacabana>, <https://www.sergiocastro.com.br/imovel/aluguel+andar+copacabana+rio-de-janeiro+rj+800m2+rs96000/ID-5782>
- APSA as advertiser (CRECI 00253-J-RJ): <https://www.vivareal.com.br/imovel/apartamento-2-quartos-copacabana-zona-sul-rio-de-janeiro-75m2-aluguel-RS4400-id-2903370039/>
- Patrimóvel profile and Imovelweb partnership: <https://apto.vc/empresas/patrimovel>, <https://www.imovelweb.com.br/apartamentos-aluguel-copacabana-rio-de-janeiro-areap-frente-para-o-mar.html>
- QuintoAndar Copacabana listings (itemized costs, pets, furnishing): <https://www.quintoandar.com.br/imovel/893087362/alugar/apartamento-1-quarto-copacabana-rio-de-janeiro>, <https://www.quintoandar.com.br/imovel/895457100>, <https://www.quintoandar.com.br/imovel/894898258>
- QuintoAndar acquires Navent/Imovelweb: <https://forbes.com.br/forbes-money/2021/12/quintoandar-adquire-grupo-argentino-navent-e-expande-na-america-latina/>
- Grupo OLX data business: <https://www.bloomberglinea.com.br/tech/dono-de-zap-e-vivareal-grupo-olx-usa-ia-para-acelerar-giro-de-imoveis-e-elevar-margem/>
- Additional Zona Sul agencies (option B candidates): <https://www.quintalcarioca.com/>, <https://selectaimobiliaria.com.br/>, <https://apartamentosrio.com.br/>, <https://suacasadigital.com.br/imoveis/aluguel/rio-de-janeiro/ipanema/-/apartamento>, <https://www.frassetti.com.br/>
- Legal context: <https://jus.com.br/artigos/87950/web-sscraping-na-lei-geral-protecao-de-dados-pessoais>, <https://jus.com.br/artigos/87036/venda-e-locacao-de-imoveis-e-protecao-dos-dados-pessoais>, <https://www.conjur.com.br/dl/anuncios-frete.pdf>

---

## Change log

| Date | Change |
|---|---|
| 2026-12-01 | Initial Phase 02 source research. |
| 2026-12-01 | Final update. Recorded decisions D1–D11. Investigated Lucrum, Patrimóvel and APSA; verified Sergio Castro and Lopes terms and access. **Corrected the erroneous Sergio Castro terms-link claim.** Evaluated actual Copacabana inventory. Removed email alerts and external messaging; added the in-app persistent delivery architecture. Proposed spec amendments and allowlist minimization. |
