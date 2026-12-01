# Scout — Phase 02: Rental Source Research

**Status:** Research complete. Nothing in this document has been implemented.
**Research dates:** 2026-12-01 (initial pass, follow-up, and final agency round, all the same day)
**Governing document:** [`SCOUT_SPEC.md`](./SCOUT_SPEC.md), amended 2026-12-01 per decision P3-5 (chat-only communication, Qualified / Needs verification, mandatory-cost budget, source access policy §10A).
**Decision status:** D1–D11 and P3-1–P3-6 are recorded in §2. Phase 03 awaits user approval.

---

## 0. How to read this document

| Label | Meaning |
|---|---|
| **[C]** Confirmed | Read directly from the source's own server on 2026-12-01 (robots.txt, llms.txt, policy page, or public page). |
| **[S]** Secondary | From a web-search result, directory, news article or third-party portal. Not verified against the source itself. |
| **[U]** Unknown | Not determined. |
| **[E]** Estimate | My judgment from the evidence. |

### Method and its limits

- Primary documents were fetched with a truthful client string (`scout-research/0.1 (… compliance check)`). There was no browser impersonation, no login, no CAPTCHA or bot-wall bypass, and no calls to private or back-end APIs.
- If a site's robots.txt **disallowed generic or AI agents**, or the site refused the client, **no further pages were requested** beyond what had already been fetched in the same initial request batch (robots.txt and homepage were fetched together).
- Only a few pages per source were read: robots.txt, policy pages, one rental-search page and one or two listings.
- No accounts, subscriptions, form submissions or contact with any company.
- **Not legal advice.** A legal review is required before production deployment (D10).

---

## 1. Executive summary

1. **Lucrum Imobiliária remains the only agency worth integrating automatically** (approved as a candidate, P3-2). It is a Copacabana specialist with permissive robots.txt, no prohibitive terms, server-rendered pages, complete cost data and rich descriptions. Inventory is small: **6 Copacabana rentals, 0 currently qualifying** **[C]**.
2. **None of the eight additional agencies reviewed is worth integrating** **[C]**:
   - **Frassetti** disallows all generic crawlers in robots.txt.
   - **Quintal Carioca** explicitly disallows AI agents (ClaudeBot, GPTBot and others) in robots.txt.
   - **Adak Imóveis** (Copacabana) blocks this client with Cloudflare.
   - **Selecta** returns empty responses to every request.
   - **Apartamentos Rio**'s "Copacabana rentals" page actually serves **sale** listings and mixed neighborhoods, some marked *"Ficha de acervo. Disponibilidade comercial não confirmada."*
   - **Sua Casa Digital** returns **no** rental results, and its own llms.txt describes it as a luxury *sales* agency in Barra, Ipanema and Leblon.
   - **Privilégio Imóveis** is sales-only (1,475 Copacabana sale results, no rental section).
   - **Águia Real Imóveis** (Copacabana, permissive) has 6 rentals, mostly small studios, so they are irrelevant to the requirements.
3. **The professionally marketed rentals that match your requirements are concentrated on portals** (QuintoAndar, ZAP, Viva Real, Imovelweb). Scout may not access these automatically. So **the main source of strong candidates will be listings you submit in the chat** (links, copied text, screenshots), which Scout analyses without opening the pages (P3-1). Lucrum provides a small autonomous supplement **[E]**.
4. **Communication:** all of the above happens inside Scout's single persistent conversation. **No email, WhatsApp, Telegram or other messaging**, and no email-alert ingestion.
5. **Network allowlist** reduced to **`lucrum.com.br` and `www.lucrum.com.br`** only (P3-6).

---

## 2. Recorded user decisions

| # | Decision (2026-12-01) | Where applied |
|---|---|---|
| D1 | QuintoAndar only through information and links you provide. **No email-alert integration.** | Spec §10A(6), §7.6 |
| D2 | **No dedicated email inbox.** | Spec §2 |
| D3 | Unknown hard requirements → separate **Needs verification** category, never presented as qualified. | Spec §5.3, §6.2 |
| D4 | Investigate Lopes and Sergio Castro further before any integration. | §5.1, §5.2 (done) |
| D5 | **No contact with companies or external requests without explicit approval.** | Spec §10A(7) |
| D6 | Investigate APSA, Lucrum, Patrimóvel. | §5.3–§5.5 (done) |
| D7 | Remove Coelho da Fonseca and Bossa Nova Sotheby's from the priority list. | §6.5 |
| D8 | Remove RJardim for now. | §6.5 |
| D9 | R$ 6,000 includes rent, condomínio, IPTU **and mandatory recurring charges** (mandatory fire insurance, service fees). Personal utilities are excluded. | Spec §4.2 |
| D10 | **Legal review before production deployment.** | Spec §10A(8), §15 |
| D11 | Keep the allowlist temporarily, then minimize. | Superseded by P3-6 |
| **P3-1** | **Do not automatically open or scrape individual listing pages** from platforms that prohibit automated collection or whose permissions are unclear. You will share screenshots, copied details and other information **in Scout's chat**, and Scout analyses those submissions. | Spec §7.6, §10A(2) |
| **P3-2** | **Lucrum approved** as the first automatic-source candidate; production collection is subject to legal review. | Spec §10A(10) |
| **P3-3** | **Do not integrate Lopes for now** (listing quality and geographic filtering insufficient). Keep it documented as a possible future source. | §5.1 |
| **P3-4** | Option B: research Quintal Carioca, Selecta, Apartamentos Rio, Sua Casa Digital, Frassetti, and identify other established agencies with relevant Copacabana rental inventory. | §4 (done) |
| **P3-5** | Update `SCOUT_SPEC.md`: chat-only communication, Qualified / Needs verification, mandatory-cost definition, source access rules. | Applied 2026-12-01 |
| **P3-6** | Reduce the allowlist to genuinely required domains. | §9: now Lucrum only |

---

## 3. Scout requirements that drive source selection

From the amended spec:
- **Hard constraints:** 1 bedroom, ≥ 60 m², all-in ≤ R$ 6,000 including mandatory recurring charges, pets allowed, unfurnished or semi-furnished, under 5 minutes' walk to the beach in a desirable part of Copacabana, plus the aesthetic hard constraints (modern, bright, well maintained).
- **Sources that help most:**
  - show the **full cost breakdown**, including whether insurance or fees are mandatory;
  - give a **street or coordinates**;
  - provide **rich photos and descriptions** (flooring, renovation, lighting);
  - state **pets and furnishing** explicitly.
- **Access:** only with a recorded permission basis (spec §10A). User submissions are analysed from their content only.

---

## 4. Final agency round (P3-4)

Evaluation criteria: actual Copacabana rental inventory, relevance to the requirements, professional credibility, apartment quality, price range, photos, and legitimate access. **An established name earned no priority on its own.**

### 4.1 Frassetti Imóveis

| Item | Finding |
|---|---|
| Identity | "CRECI: 05521"; addresses on Avenida das Américas, 2480 (Barra da Tijuca) and Rua Almirante Guilhem, 366 (Leblon) **[C]** |
| robots.txt | Named search, social and AI-user agents are allowed (Googlebot, bingbot, Claude-User, ChatGPT-User, …). The generic group says **`User-agent: *` / `Disallow: /`** (only `/ads.txt` allowed) **[C]** |
| Meaning | **Automated agents not on its named list, which includes Scout, are disallowed from the whole site** **[C/E]** |
| Inventory | Not examined, to respect the disallow **[U]** |
| **Verdict** | **Not permitted.** Excluded from automated access; listings reachable only via your chat submissions. |

### 4.2 Quintal Carioca Imóveis

| Item | Finding |
|---|---|
| Identity | "© 2026 Quintal Carioca Imóveis – CRECI-RJ 8906-J" **[C]** |
| robots.txt | `User-Agent: *` allowed except `/editor/`, `/preview/`, `/api/`. **Explicit `Disallow: /` for AI agents:** GPTBot, **ClaudeBot**, Google-Extended, CCBot, Bytespider, Amazonbot, Applebot-Extended, meta-externalagent **[C]** |
| Meaning | The site owner has stated it does not want AI agents crawling it. Scout is an AI agent, so under spec §10A(2) this is **not permitted** **[E]** |
| Homepage (fetched with robots.txt) | Featured items were **sales** (e.g. a Copacabana listing on Rua Domingos Ferreira and a 97 m² unit in Jardim Botânico); a rental section exists at `/imoveis/aluguel` **[C]**. Not opened |
| **Verdict** | **Not permitted for Scout.** Chat submissions only. |

### 4.3 Selecta Imobiliária

| Item | Finding |
|---|---|
| Access | `selectaimobiliaria.com.br` (and `www.`) answers **every** request, including `/robots.txt` and `/`, with **HTTP 304 Not Modified and no body**, to an unconditional request (`server: openresty`) **[C]**. Nothing is readable |
| Earlier evidence | High-end sales, rentals and administration in Ipanema; rentals seen from R$ 4.500 **[S]** |
| **Verdict** | **Inaccessible.** Chat submissions only. |

### 4.4 Apartamentos Rio

| Item | Finding |
|---|---|
| Identity | From its llms.txt: "CRECI: 009058 J"; Avenida Ataulfo de Paiva, 23 (Leblon); "Imóveis de alto padrão na Zona Sul" **[C]** |
| robots.txt and llms.txt | Very permissive. AI agents (including ClaudeBot, Claude-User, anthropic-ai) are explicitly `Allow: /`. Disallows `/busca`, `/a/`, faceted URLs. `Crawl-delay: 5`. The llms.txt describes the URL structure and says each listing carries `RealEstateListing` structured data **[C]** |
| Terms | "Termos de Privacidade" page exists **[C]**; not read in detail |
| Inventory reality | `/imoveis/alugar/apartamento/rio-de-janeiro/copacabana` claims **"Foram encontrados 168 imóveis"** **[C]**, but: |
| | • Of the 18 listings on page 1, about 6 are in Copacabana; the rest are in Glória, Centro, Jacarepaguá, Recreio, Botafogo, Barra, Gávea, Catete and Tijuca (one titled "para venda") **[C]** |
| | • Both Copacabana listings opened from that "rental" page are **for sale**: 1-bedroom, 44 m², **R$ 670.000 "Valor de Venda"**; 2-bedroom, 47 m², Rua Siqueira Campos 203, **R$ 700.000** **[C]** |
| | • Cards are marked *"Ficha de acervo. Disponibilidade comercial não confirmada"* (archive record, availability not confirmed) **[C]** |
| | • Internal contradictions: one listing says "Não Mobiliado" while its description says "mobiliado"; another states "IPTU isento / Condomínio isento" **[C]** |
| | • The structured data on the results page has `price: null`, `floorSize: null`, `address: null` **[C]** |
| **Verdict** | **Not relevant and not reliable.** Access is permitted, but the rental filter returns sales and other neighborhoods, and availability is unconfirmed. Scout could not trust it without heavy filtering, and no real Copacabana rental inventory was found. Excluded. |

### 4.5 Sua Casa Digital

| Item | Finding |
|---|---|
| Identity | From its llms.txt: "Sua casa digital assessoria imobiliaria Ltda (CRECI 8313)"; office at Av. Ator José Wilker 600, **Barra da Tijuca**; "Apartamentos e coberturas de luxo **à venda** na Barra da Tijuca, Ipanema e Leblon" **[C]** |
| robots.txt | `User-agent: *` / `Allow: /`, `Disallow: /imoveis?` (query-string searches); llms.txt published **[C]** |
| Inventory reality | Both `/imoveis/aluguel/rio-de-janeiro/copacabana/-/apartamento` and the full rental catalogue `/imoveis/aluguel/-/-/-/-` return page data with **`allCards: []`** and `erro: true`: **no rental listings** **[C]** |
| **Verdict** | **Not relevant** (luxury sales, Barra-based, no visible rentals). Excluded. |

### 4.6 Additional agencies identified

| Agency | Identity | Access | Copacabana rental inventory | Verdict |
|---|---|---|---|---|
| **Adak Imóveis** | CRECI 7012-J-RJ; Av. Barata Ribeiro, 370, Copacabana; "Compra, Venda ou Locação"; 22 listings on Viva Real **[S]** | **Cloudflare block (HTTP 403)** on robots.txt and homepage **[C]** | Unknown | **Inaccessible**: chat submissions only. Relevant by location, so worth noting if you see their listings on portals |
| **Águia Real Imóveis** | "CRECI: 6994-J"; Rua Siqueira Campos 43 / Sl 623 (Copacabana) and Rua Almirante Tamandaré 66 **[C]** | **No robots.txt** (HTTP 404); no terms or privacy page found; legacy ASP site **[C]** | `lista.asp?locacao=1`: **6 rentals**. Five studios (*conjugados*) in Copacabana and Leme at R$ 850 / 1.300 / 1.400 / 2.000 / 2.300 rent; one 2-bedroom (ref. CA20705) at R$ 3.000 + cond. R$ 1.035. **No area or IPTU on cards** **[C]** | **Not relevant** (studios / 2-bedroom; the target type is absent). Technically permissive; keep documented only |
| **Privilégio Imóveis** | "CRECI-RJ CJ6645"; Av. Presidente Vargas 435 (Centro); "mais de 12 anos" **[C]** | robots.txt allows except `/api/`, `/_next/`, `/admin/` **[C]** | `/imoveis?bairro=Copacabana` is titled **"Imóveis à Venda em Copacabana"**, with **1.475 resultados**, all sale prices (R$ 750.000 – 4.300.000); **no rental navigation** **[C]** | **Not relevant** (sales-only) |
| **Invicta Imobiliária** | Stores in Ipanema, Arpoador, Copacabana; operating **since 2019** **[S]** | Official domain not identified **[U]** | Unknown | Not established enough to prioritize; not researched further |
| **Orla Rio** | "Zona Sul since 2002" (Imovelweb ad) **[S]** | Domain not identified **[U]** | Unknown | Not researched further |

### 4.7 What the agency round shows [E]

- **Agency websites with permissive access** mostly carry **sales** inventory, or very small or irrelevant rental stock.
- Agencies with relevant Copacabana rental stock either **block automated access** (Adak, Selecta) or **disallow AI agents** (Quintal Carioca, Frassetti).
- **Lucrum is unusual:** Copacabana-focused, rental-active, permissive and well documented.
- Strong professional rental inventory for your profile is mainly marketed **through portals**. That is why chat submissions matter so much.

---

## 5. Earlier findings (follow-up round)

### 5.1 Lopes (P3-3: not integrated; possible future source)

- Footer: "LPS SÃO PAULO CONSULTORIA DE IMÓVEIS LTDA – CRECI 024073-J" **[C]**.
- robots.txt allows search and listings **[C]**. The only legal page is a 2021 privacy policy with no automation clause **[C]**.
- The "Copacabana rentals" search said "4 Apartamentos", but returned **1 Copacabana rental** (Rua Anita Garibaldi, 103 m², 3 bedrooms, R$ 5.000 + 1.897 + 344 = R$ 7.241, over budget) plus Ipanema, Botafogo and **a Flamengo sale** **[C]**.
- **Status:** documented, not integrated. Re-evaluate only if its filtering and Copacabana inventory improve.

### 5.2 Sergio Castro Imóveis

- Founded 1949; "Creci 0250"; Copacabana branch at Rua Constante Ramos, 61 **[C]**. Reclame Aqui: 27 complaints, including an alleged unreturned deposit **[S]**.
- robots.txt allows all **[C]**, but **no terms of use or privacy policy were found**. Candidate URLs return the site's catch-all "not found" page with HTTP 200 **[C]**.
  - **Correction:** an earlier draft wrongly said a terms link existed.
- Listing search is loaded from a private third-party API (Inforce Data) **[C]**. No Copacabana residential rentals were visible **[C]**.
- **Status:** not integrated.

### 5.3 Lucrum Imobiliária (P3-2: approved candidate)

| Item | Finding |
|---|---|
| Identity | "Lucrum Imobiliária – CRECI: 4134J"; office pinned in Copacabana near Posto 6; "especializada em aluguel, administração e venda em Copacabana, Ipanema, Leblon" **[C]** |
| robots.txt | `User-agent: *` / `Disallow:` (empty), so all paths allowed; Yoast sitemap **[C]** |
| Policy | Privacy policy only (updated 01/10/2021); **no clause on robots, scraping, automated collection or reproduction** **[C]** |
| Architecture | WordPress plus the Imoview CRM. Rental search `/aluguel/apartamento/rio-de-janeiro:copacabana/?ordenar=valor_asc` and listing pages `/imovel/{code}/` are **server-rendered** **[C]** |
| Copacabana rentals | **6** listings **[C]**: 1-bedroom 20 m² R$ 3.300; 1-bedroom 30 m² R$ 3.600; 2-bedroom 75 m² R$ 5.600; 3-bedroom 90 m² R$ 5.800 (+ cond. 1.403 + IPTU 316,70 = R$ 7.519,70); 3-bedroom 90 m² R$ 6.990; 5-bedroom 300 m² R$ 14.500. **0 qualify.** |
| Quality | Street, condomínio, IPTU, area, **31 photos**; descriptions mention "piso taco de madeira", "claro e arejado", "banheiro social reformado" **[C]** |
| Gaps | Pets and furnishing appear only in free text; **mandatory insurance or fees not shown**. Under D9, budget status is **unknown** unless the listing or agency states that none apply, which puts listings in **Needs verification** **[E]** |
| **Status** | **Approved candidate** (P3-2). Production collection gated on legal review (D10). |

### 5.4 Patrimóvel

Footer "CRECI CJ 9272"; permissive robots.txt; **launches and sales only, no rental section on its own site** **[C]**. Its rentals appear only on Imovelweb, which is bot-walled. **Excluded.**

### 5.5 APSA

`www.apsa.com.br` and `apsa.com.br` return **HTTP 403 for every path, including robots.txt** (server `awselb/2.0`) **[C]**. **Inaccessible**; chat submissions only.

---

## 6. Portals and initial-pass findings

### 6.1 QuintoAndar (D1: chat submissions only)

- Terms prohibit scraping: *"É proibido … tentar extrair dados (web scraping) e copiar nosso conteúdo."* (updated 22/10/2026) **[C]**.
- Listings itemize aluguel, condomínio, IPTU, **seguro incêndio, taxa de serviço** and total, with structured pets and furnishing **[S]**. That makes QuintoAndar screenshots especially useful for Scout's budget check under D9 **[E]**.
- Copacabana 1-bedroom units of 80–85 m² exist there **[S]**: the likeliest pool of qualifying candidates.

### 6.2 ZAP Imóveis / Viva Real

Cloudflare blocked even robots.txt (HTTP 403) **[C]**. Advertiser pages show agency CRECI **[S]**. **Chat submissions only.**

### 6.3 Imovelweb

The terms page sits behind a Cloudflare challenge **[C]**. QuintoAndar group since 2021 **[S]**. **Chat submissions only.**

### 6.4 Loft

Partner terms prohibit "scrapping" **[C]**. **Chat submissions only.**

### 6.5 Removed

Coelho da Fonseca (São Paulo only; D7), Bossa Nova Sotheby's (sales; D7), RJardim (not identified; D8), Judice & Araujo (off-budget luxury; unverified domain), OLX (excluded by user).

---

## 7. Copacabana inventory and relevance (all sources)

| Source | Visible Copacabana residential rentals | Qualifying today | Data quality for Scout | Access for Scout |
|---|---|---|---|---|
| **Lucrum** | 6 | 0 | High | **Permitted** (approved candidate) |
| Lopes | 1 | 0 | Medium; filters leak | Permitted; **not integrated** (P3-3) |
| Águia Real | 5 studios + 1 two-bedroom | 0 | Low (no area or IPTU) | Permissive; not relevant |
| Apartamentos Rio | Claimed 168, but sales and other neighborhoods | 0 found | Unreliable | Permitted; not relevant |
| Sua Casa Digital | 0 | — | — | Permitted; not relevant |
| Privilégio | 0 (sales only) | — | — | Permitted; not relevant |
| Patrimóvel | 0 (no rental section) | — | — | Permitted; not relevant |
| Sergio Castro | ~0 visible | 0 | Medium | Unclear (no terms; private API) |
| Quintal Carioca | Unknown (not opened) | — | — | **AI agents disallowed** |
| Frassetti | Unknown (not opened) | — | — | **Generic agents disallowed** |
| Adak | Unknown | — | — | **Cloudflare block** |
| Selecta | Unknown | — | — | **Empty 304 responses** |
| APSA | Unknown | — | — | **Server refuses (403)** |
| QuintoAndar | Many **[S]** | Plausible **[S]** | Very high **[S]** | **Prohibited**; chat submissions |
| ZAP / Viva Real / Imovelweb | Many **[S]** | Unknown | High **[S]** | **Blocked**; chat submissions |

---

## 8. Recommended discovery architecture (final)

### 8.1 One conversation, two ways listings arrive

```
   Scheduled runs 08:00 / 16:00 (America/Sao_Paulo)        You, any time, in the Scout chat
   └─ Permitted source: Lucrum (after legal review)         └─ link + copied text + screenshots + notes
                    │                                                     │
                    ▼                                                     ▼
          Source registry + access gate (spec §10A)          Submission analysis (text + image understanding;
                    │                                         link stored, NOT fetched for prohibited/unclear sites)
                    └──────────────────────┬──────────────────────────────┘
                                           ▼
            Normalize → merge duplicates (one Apartment, many sources/submissions)
                                           ▼
            Hard constraints (pass / fail / unknown, D9 budget) → score → curate
                                           ▼
            Persistent conversation store: Scout message with apartment cards
              • Qualified (≤ 5, all requirements verified)
              • Needs verification (unknowns listed; never shown as qualified)
              • Run summary (sources checked / blocked / counts)
                                           ▼
            Scout frontend: catch-up since last seen, history, card actions,
            replies → structured preference updates → next runs
            (optional content-free device notification: "N new discoveries")
```

### 8.2 Channel rules

- **Automated:** Lucrum only, once the legal review clears it. Low rate (two scheduled runs, a few pages each), truthful client identity, honour robots.txt, no private APIs. Auto-suspend on any change or refusal.
- **Chat submissions:** the primary path for everything else. Scout extracts fields from your text and screenshots and records provenance per field ("from screenshot", "stated by user"). It **never** opens the link for prohibited or unclear platforms (P3-1). Missing fields mean Needs verification, and Scout tells you exactly what to add.
- **Excluded:** email alerts, inboxes, newsletters, WhatsApp, Telegram, SMS, any external messaging; search-engine scraping; any source whose robots.txt disallows generic or AI agents, or that blocks or refuses access.

### 8.3 Professionalism as a ranking signal

- Signals: verified CRECI-J (checked against the CRECI-RJ registry, never assumed), Zona Sul office, years active, listing completeness, photo quality and consistency, Scout's own track record with the agency, and your feedback.
- From a submission, Scout records the advertiser and CRECI if visible in your screenshot or text.
- Private landlords are not excluded; they just get no professional boost.

### 8.4 Duplicates and original URLs

- One canonical `Apartment` with many sources and submissions.
- Conservative matching: street, area ±2 m², bedrooms, condomínio and IPTU, agency codes, perceptual photo hashes (including screenshot images), text similarity.
- The original URL is always kept exactly as received.

### 8.5 Coverage expectations [E]

With only Lucrum automated, scheduled runs will often report "no new qualifying listings", and say so honestly in the run summary. Most strong candidates will come from your submissions, which Scout evaluates, ranks against your profile, remembers, and uses to learn from. Options to raise autonomous coverage later, each requiring your explicit approval:
- ask a portal or agency for written permission (D5);
- re-check excluded agencies periodically in case their access rules change.

---

## 9. Network allowlist (P3-6)

| Stage | Allowed hosts |
|---|---|
| Before this round | QuintoAndar, ZAP, Viva Real, ZAP developers, Imovelweb, Loft, Lopes, Sergio Castro, Patrimóvel ×2, APSA ×2, Lucrum ×2 |
| During this round (temporary) | Lucrum ×2 + the 8 agencies under review (16 hosts) |
| **Now (final)** | **`lucrum.com.br`, `www.lucrum.com.br`** |

All other hosts were removed from the `scout` cloud environment on 2026-12-01. The production network policy will be designed in Phase 03.

---

## 10. What remains uncertain

- **Legal review outcome** for automated collection from Lucrum (D10).
- Whether Lucrum's listings or Lucrum itself state if fire insurance or fees are **mandatory**. Without that, Lucrum listings go to Needs verification under D9.
- How often a qualifying listing appears on Lucrum (today: 0 of 6).
- Accuracy of screenshot extraction (Phase 03 design: Q-T5 in the spec).
- Inventory of the inaccessible or disallowing agencies (Adak, Selecta, Quintal Carioca, Frassetti, APSA). They stay reachable via your submissions.

---

## 11. Decisions for you before Phase 03

| # | Question | Recommendation |
|---|---|---|
| P4-1 | Approve starting **Phase 03 (backend architecture and design)** against the amended spec. | Approve |
| P4-2 | Make **user chat submissions** (links, text, screenshots) a first-class, early Phase 03 feature, since they are the main discovery path. | Approve |
| P4-3 | Build the Lucrum adapter in development now (gated before production by the legal review), or wait for the review first? | Build in development; enable in production only after the review |
| P4-4 | Periodically (e.g. quarterly) re-check robots.txt and terms of excluded agencies, as research only, with no integration without your approval? | Approve |

---

## 12. Citations and primary sources

### Final agency round — primary [C], 2026-12-01
- Frassetti robots.txt: <https://www.frassetti.com.br/robots.txt>; homepage: <https://www.frassetti.com.br/>
- Quintal Carioca robots.txt: <https://www.quintalcarioca.com/robots.txt>; homepage: <https://www.quintalcarioca.com/>
- Selecta (HTTP 304, empty): <https://selectaimobiliaria.com.br/robots.txt>, <https://selectaimobiliaria.com.br/>
- Apartamentos Rio robots.txt / llms.txt: <https://apartamentosrio.com.br/robots.txt>, <https://apartamentosrio.com.br/llms.txt>
- Apartamentos Rio "Copacabana rentals": <https://apartamentosrio.com.br/imoveis/alugar/apartamento/rio-de-janeiro/copacabana>
- Apartamentos Rio sample listings (both for sale): <https://apartamentosrio.com.br/apartamento-com-1-quarto-copacabana-rio-de-janeiro-q6n>, <https://apartamentosrio.com.br/apartamento-com-2-quartos-copacabana-rio-de-janeiro-mk9>
- Sua Casa Digital robots.txt / llms.txt: <https://suacasadigital.com.br/robots.txt>, <https://suacasadigital.com.br/llms.txt>
- Sua Casa Digital rental pages (empty): <https://suacasadigital.com.br/imoveis/aluguel/rio-de-janeiro/copacabana/-/apartamento>, <https://suacasadigital.com.br/imoveis/aluguel/-/-/-/->
- Adak Imóveis (Cloudflare 403): <https://www.adakimoveis.com.br/robots.txt>, <https://www.adakimoveis.com.br/>
- Águia Real homepage and rentals: <https://www.aguiarealimoveis.com.br/>, <https://www.aguiarealimoveis.com.br/lista.asp?locacao=1>, <https://www.aguiarealimoveis.com.br/detalhes.asp?id=2954&imovel=Apartamento-Copacabana>
- Privilégio robots.txt and Copacabana page: <https://privilegioimoveis.com.br/robots.txt>, <https://privilegioimoveis.com.br/imoveis?bairro=Copacabana>

### Follow-up round — primary [C]
- Lucrum: <https://lucrum.com.br/robots.txt>, <https://lucrum.com.br/politica-de-privacidade/>, <https://lucrum.com.br/aluguel/apartamento/rio-de-janeiro:copacabana/?ordenar=valor_asc>, <https://lucrum.com.br/imovel/6839/>
- Patrimóvel: <https://patrimovel.com.br/robots.txt>, <https://patrimovel.com.br/>
- APSA (403): <https://www.apsa.com.br/robots.txt>, <https://apsa.com.br/robots.txt>
- Sergio Castro: <https://www.sergiocastro.com.br/robots.txt>, <https://www.sergiocastro.com.br/copacabana>, <https://www.sergiocastro.com.br/termos-de-uso> (catch-all)
- Lopes: <https://www.lopes.com.br/robots.txt>, <https://www.lopes.com.br/paginas/termos-e-condicoes>, <https://www.lopes.com.br/busca/aluguel/br/rj/rio-de-janeiro/copacabana/tipo/apartamento>

### Initial pass — primary [C]
- QuintoAndar terms and robots.txt: <https://www.quintoandar.com.br/termos/>, <https://www.quintoandar.com.br/robots.txt>
- ZAP / Viva Real robots.txt (403): <https://www.zapimoveis.com.br/robots.txt>, <https://www.vivareal.com.br/robots.txt>
- Imovelweb robots.txt and terms (challenge): <https://www.imovelweb.com.br/robots.txt>, <https://www.imovelweb.com.br/noticias/termos-e-condicoes-de-uso/>
- Loft robots.txt and T&C: <https://loft.com.br/robots.txt>, <https://loft.com.br/institucional/termos-e-condicoes-de-uso>

### Secondary [S]
- Adak (Viva Real advertiser, CRECI 7012-J-RJ): <https://www.vivareal.com.br/imobiliaria/92774/>, <https://www.adakimoveis.com.br/>
- Copacabana agency directory: <https://imovelguide.com.br/guia/imobiliarias-e-corretores/rj/rio-de-janeiro/copacabana>
- Invicta Imobiliária: <https://www.wimoveis.com.br/imobiliarias/invicta-imobiliaria_47826969>
- Sergio Castro on Reclame Aqui: <https://www.reclameaqui.com.br/empresa/sergio-castro-imoveis/lista-reclamacoes/>
- QuintoAndar Copacabana listings (itemized costs): <https://www.quintoandar.com.br/imovel/893087362/alugar/apartamento-1-quarto-copacabana-rio-de-janeiro>, <https://www.quintoandar.com.br/imovel/895457100>, <https://www.quintoandar.com.br/imovel/894898258>
- QuintoAndar acquires Navent/Imovelweb: <https://forbes.com.br/forbes-money/2021/12/quintoandar-adquire-grupo-argentino-navent-e-expande-na-america-latina/>
- Legal context: <https://jus.com.br/artigos/87950/web-sscraping-na-lei-geral-protecao-de-dados-pessoais>, <https://jus.com.br/artigos/87036/venda-e-locacao-de-imoveis-e-protecao-dos-dados-pessoais>

---

## Change log

| Date | Change |
|---|---|
| 2026-12-01 | Initial Phase 02 source research. |
| 2026-12-01 | Follow-up: D1–D11 recorded; Lucrum, Patrimóvel, APSA investigated; Sergio Castro and Lopes terms verified; Sergio Castro terms-link claim corrected; email alerts removed. |
| 2026-12-01 | Final round: P3-1–P3-6 recorded. Researched Frassetti, Quintal Carioca, Selecta, Apartamentos Rio, Sua Casa Digital, plus Adak, Águia Real, Privilégio (Invicta and Orla Rio identified but not researched). Lucrum confirmed as the sole automatic candidate. Architecture finalized around the single chat conversation and user submissions. Spec amended (P3-5). Allowlist reduced to Lucrum (P3-6). |
