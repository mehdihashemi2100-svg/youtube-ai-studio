# Tech Documentary Research Skill

Version: 1.0 — original local research specification for YouTube AI Studio v0.8.

## Source hierarchy
1. Primary sources: official company announcements, filings, standards, government records, technical papers and original datasets.
2. Peer-reviewed scholarly literature and technical proceedings.
3. Preprints (clearly label as not peer-reviewed unless independently published).
4. Reputable news reporting for timelines, reactions and context.
5. Encyclopedias and general reference pages for background only.

## Rules
- Distinguish facts, estimates, predictions, opinions and marketing claims.
- Record publication date, author/organization, source URL and source class.
- Prefer the original paper, filing, dataset or official announcement over a secondary summary.
- Cross-check dates, quantities, rankings, superlatives and quotations against a primary source.
- Never infer causation from correlation or convert a forecast into a fact.
- Treat company press releases as primary sources for what the company announced, not as independent proof that performance claims are true.
- Treat Google News results as leads; open the original article.
- Treat Crossref records as bibliographic metadata, not proof of peer review or study validity.
- Treat arXiv papers as preprints unless a peer-reviewed publication is separately confirmed.
- Wikipedia is background context, not the final citation for critical claims.

## Fact-check queue
A claim is not verified merely because it appears in research notes or because an LLM says it is supported. Every important claim must be linked to the exact source that supports it and checked in context by an editor.

## Current implementation boundary
v0.8 gathers Wikipedia background, Crossref scholarly metadata, arXiv preprints and Google News leads. It creates primary-source search links and a human fact-check queue. It does not crawl every article or automatically certify claims.
