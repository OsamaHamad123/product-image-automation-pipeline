"""The expansion round: one more search for SKUs the normal flow could not pick (sources package, P3).

Most SKUs with no suggestion had NO correct image anywhere in the Google Images results,
while the correct images mostly live on UAE retailer product pages (Lulu, Carrefour,
amazon.ae, noon, talabat) and on the brand's own site. This round asks those sources
directly, after the normal flow has decided.

run_round(RoundInput) -> RoundReport

When it runs
    * 'expand'   the decision is NOT_FOUND or REVIEW_UNSELECTED (no confident pick), the
                 search providers were not down (PROVIDER_DOWN) and the verifier answered
                 (no VERIFIER_DOWN: a candidate nobody can read is not worth paying for);
    * 'upgrade'  the decision is REVIEW_PRESELECTED / AUTO_PUBLISH but the pick carries the
                 low_resolution warning: one visual search for the same packshot at a higher
                 resolution;
    * never for a row with no usable brand (no_usable_brand: a 'GENERIC / NO BRAND' or empty brand cell and no
      brand found in the name): without a brand nothing can reach tier 1 or 2, so no page or listing the round
      finds could ever be picked, and its paid calls would only be spent (RoundReport.skipped = 'no_brand');
    * never when the caller injected providers or a verifier (tests, the offline eval),
      unless it also passed an Expansion explicitly (pipeline.find_product_image);
    * the paid steps X1-X5 (not X0) only where they can find a pick (scope_gate, EXPANSION_SCOPE_GATE, on by
      default): none for an out-of-scope product (a florist's bouquet, data/expansion_gate.json), one Google
      Shopping probe for an unmapped brand no listing names on a store or brand site, the rest of the round only
      when the probe names it (live runs 2026-10-04/05: 9 bouquet and typo-brand rows spent 27 calls, no pick).

The round ('expand') starts with a free step:
    X0  page recovery: the normal flow's listings whose page names the right product (tier
        1/2 with the brand, no size conflict) but whose IMAGE failed - not downloadable, a
        thumbnail or banner, or read as another brand's pack or as not a single front
        packshot - have their page read (pages.py, no paid call) for its own main image.
        Google Images often files a page under a "related products" picture: the Ansar
        Gallery page of Yumway fries under a Mondelle pack, Tradeling's Green Farm Meat
        Masala under Shan and Double Horse (live run 2026-10-03, rows 13 and 36). At most
        MAX_RECOVER_PAGES distinct pages (one page under different tracking parameters is
        one page), never a social network or stock site, and only a listing whose title,
        page title or own URL slug names the brand (not just the failed image's file name)
        where a brand stands (a common-word brand such as 'Family' elsewhere in the title
        is not enough). Their images go through the stages below with one verifier call,
        which reads the recovered pages' images first; when that gives a pick, the paid
        steps are skipped, and so they are when that call got no answer (a round nobody
        can read is not worth paying for). A page whose own picture has the same bytes
        (sha256) as the picture that failed shows the wrong product itself: that image is
        never read again and never picked (rejected, reason 'x0:store_image_wrong', counted
        in the outcome's reject_counts). A multipack's picture read as several products (UNSURE,
        its normal picture) is not a failed picture: on its own page it is read like any other.
        A page whose main image is no good for the SKU (the picture that failed, by address
        or bytes, or read as wrong: _picture_wrong) offers up to pages.MAX_GALLERY_IMAGES more
        images of its own product gallery (JSON-LD / embedded product JSON image list; never
        og:image duplicates, never a recommendation carousel): provider 'page', page_gallery
        True, through the same stages within X0's RECOVER_VERIFY_CALLS (with no call left they
        are offered unread), pre-checked only on a MATCH (decide.route). A listing that is the
        page's own image (local index) gets its page read for the gallery only when that image
        is wrong. Live misses: Golden Prize 185g (carrefouruae's main image a twin pack) and
        Emirates Coop (the store's placeholder logo). Under a replay cassette a gallery image
        it holds no download of is left out (cassette.can_download): no gallery, never a miss.
Then, within EXPANSION_MAX_CALLS paid calls (every provider call counts):
    X1  serper_web: the SKU's Q1 text (or the staff's custom query) scoped with site: OR
        over the brand's official domains and the main UAE retailers; the result pages
        are fetched (catalog_match.pages) for their product image, name and GTIN;
    X2  serper_shopping: the same text; full-size listing images are direct candidates,
        thumbnail listings are followed to the store page;
    X3, X4  visual search seeded by the best near-matches of the normal flow: brand-
        consistent tier 1/2 candidates the verifier read as UNSURE (or MATCH on an image
        too small to use), tier-1 or 'only the size is missing' tier-2 candidates it never
        read, and right-brand images rejected only for being too small; never a reading
        whose 'no' only the code set aside (decide.no_set_aside: a MISMATCH, no seed, before
        verify.size_close and verify.overruled_flags). SerpApi (about
        15x a Serper call) is asked for at most one seed per product;
    X5  serper_web over the other UAE retailers, only when calls remain, no seed existed
        and the first rounds found no tier 1/2 candidate.
    Page links of web results are fetched only on UAE retailer, brand-official or known
    retail hosts (and any .ae host); hits whose own title or URL already breaks a hard
    identity rule are never fetched.

The round stops as soon as it has a winner: X0 returns on a pick, and so does the step after X1 + X2 (their
candidates go through the stages below first; with a pick whose own label the verifier read as MATCH, the visual
searches X3 / X4 and X5 are not made). A weaker pick (tier 1 left UNSURE) does not stop it: the visual
searches may still find a picture that reads as a MATCH.

Then everything goes through the normal stages with the normal rules: the new candidates
join the SAME pool (deduplicated, evidence merged, reviewer negatives excluded), every
candidate is scored by score.py (a page that states another brand, size or variant is
hard-rejected exactly like a search result), the new tier-1/2 candidates are downloaded
(images within pHash distance 6 of a reviewer negative dropped), quality-assessed, and
the new usable tier-1/2 candidates no verifier read yet are verified (up to 2 calls of 4,
the second only when the first found no MATCH). A new image whose bytes are identical to
an image the verifier already read inherits that reading (same pixels, same reading).
decide.route() then re-decides over the whole pool with the normal results plus the new
ones. Images read from a fetched page are provider 'page', sanctioned False: they can be
pre-checked for review but never auto-published. The same holds for an image a search API
also found once a page's evidence merged into it (scraped text never makes an auto-publish).

The upgrade ('upgrade'): one visual search on the pick's image; new matches in the same
pHash family (distance <= UPGRADE_PHASH_DISTANCE), with a short side >= 500 px and larger
than the pick, at the same or a better identity tier, are downloaded and verified (one
call). The first one read as MATCH is placed just before the pick and route() re-decides;
the upgrade is kept only when it becomes the pick and an AUTO_PUBLISH decision stays
AUTO_PUBLISH. Otherwise the original decision is restored unchanged.

Every paid call is recorded: provider calls in the outcome's provider_health (provider
'serper_web' | 'serper_shopping' | 'lens_serper' | 'lens_serpapi', query_id X1..X5 / XU),
verifier calls in RoundReport.verify_results (the pipeline adds them to vlm_calls). Page
fetches are free and are logged, not recorded as provider calls.

P0 is not part of the round: the normal flow (pipeline step 4) reads the pages of its best trusted tier-1/2
listings while their pictures download and offers each page's own main image next to the listing's picture
(PageMainImages, PAGE_MAIN_IMAGES_MAX_PAGES / PAGE_MAIN_IMAGES_WAIT_S); X0 later finds those pages in the cache.
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from . import decide, settings
from .fetch import phash_distance
from .models import Candidate, ProviderResult, RankedCandidate, SearchOutcome, SkuSpec, VerificationResult
from .pages import (MAX_GALLERY_IMAGES, PROVIDER as PAGE_PROVIDER, PageFetcher, gallery_candidates, is_thumbnail,
                    page_candidates)
from .providers.lens import build_visual_search
from .providers.serper_shopping import SerperShoppingProvider
from .providers.serper_web import SerperWebProvider, site_query
from .quality import LOW_RES_SHORT_SIDE
from .query_plan import build_queries
from .retrieve import norm_image_url, reader_queue
from .score import IDENTITY_KEYS, rank, rank_key, score_candidate, trusted_domains
from .text_norm import domain_matches, tokens, url_host

logger = logging.getLogger(__name__)

PICK_DECISIONS = ("REVIEW_PRESELECTED", "AUTO_PUBLISH")
NO_BRAND = "no_brand"          # RoundReport.skipped for a SKU with no usable brand
# scope_gate (EXPANSION_SCOPE_GATE): RoundReport.skipped when the paid steps X1-X5 were not (all) made
BRAND_NOT_FOUND = "brand_not_found"     # no listing names the brand on a store or brand site: one shopping probe only
OUT_OF_SCOPE_PREFIX = "out_of_scope:"   # 'out_of_scope:flowers' (data/expansion_gate.json)
EXPANSION_GATE_PATH = Path(__file__).resolve().parent / "data" / "expansion_gate.json"
WEB_GROUP_1 = ("luluhypermarket.com", "carrefouruae.com", "amazon.ae", "noon.com", "talabat.com")
MAX_OFFICIAL_SITES = 2
MAX_PAGES = {"web": 5, "shopping": 4, "lens": 4}
MAX_LENS_SEEDS = 2
MAX_SERPAPI_SEEDS = 1
PAGE_WORKERS = 6
VERIFY_BATCH = 4
MAX_VERIFY_CALLS = 2
MAX_RECOVER_PAGES = 3
RECOVER_VERIFY_CALLS = 1
# Readings that say the picture is not this product's single front pack, whatever its page says.
RECOVER_VIEWS = frozenset({"multi_product", "banner", "not_product", "other_side", "lifestyle"})
# X0: the page's own picture is byte for byte the picture that failed (the store shows the wrong image itself)
STORE_IMAGE_WRONG = "x0:store_image_wrong"
UPGRADE_PHASH_DISTANCE = 8
UPGRADE_MAX_FETCH = 6
SMALL_IMAGE_REASONS = frozenset({"short_side<250"})
SERPER_REFUSED_HTTP = (401, 403)
# conflicts that mean more than 'the size is not stated' (a near-match must lack ONLY the size)
_NOT_ONLY_SIZE = ("sub_brand_missing", "unstated_variant", "soft_variant_conflict", "image_variant_conflict",
                  "url_size_conflict", "url_pack_conflict", "pack_ambiguous", "generic_brand_position",
                  "site_name_brand")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class Expansion:
    """The sources of one expansion round. Any of them may be None (not configured)."""

    web: Any = None              # .search(query, hl, spec) -> ProviderResult of page links
    shopping: Any = None         # .search(query, hl, spec) -> ProviderResult of listings
    visual: Any = None           # .search(image_url, spec, query_id, max_calls) -> [ProviderResult]
    pages: Any = None            # .fetch_page(url, referer) -> pages.PageInfo
    max_calls: int = 4

    def active(self) -> bool:
        return self.max_calls > 0 and any(s is not None for s in (self.web, self.shopping, self.visual))


def default_expansion() -> Optional[Expansion]:
    """The round built from settings, or None (disabled, no budget, or no key for any source)."""
    if not settings.expansion_enabled():
        return None
    max_calls = settings.expansion_max_calls()
    if max_calls <= 0:
        return None
    key = settings.serper_api_key()
    exp = Expansion(
        web=SerperWebProvider(api_key=key) if key else None,
        shopping=SerperShoppingProvider(api_key=key) if key else None,
        visual=build_visual_search(),
        pages=PageFetcher(),
        max_calls=max_calls,
    )
    return exp if exp.active() else None


def resolve(expansion: Any, injected: bool) -> Optional[Expansion]:
    """The round for one find_product_image() call.

    None (the default) -> default_expansion(), but only when the caller injected neither
    providers nor a verifier; False -> no round; True -> default_expansion() even with
    injected stages (an explicit opt-in, e.g. a live dry run); an Expansion -> itself.
    """
    if expansion is None:
        return None if injected else default_expansion()
    if expansion is False:
        return None
    if expansion is True:
        return default_expansion()
    return expansion if getattr(expansion, "active", lambda: True)() else None


# ---------------------------------------------------------------------------
# Round input / output
# ---------------------------------------------------------------------------

@dataclass
class RoundInput:
    spec: SkuSpec
    exp: Expansion
    outcome: SearchOutcome
    ranked: List[RankedCandidate]
    results: List[VerificationResult]
    health: List[ProviderResult]
    relaxed_ids: Set[str]
    pool: Any                    # retrieve.CandidatePool of the normal flow
    fetcher: Any
    verifier: Any
    phash_negatives: Sequence[str] = ()
    negatives: Any = None
    custom_query: Optional[str] = None


@dataclass
class RoundReport:
    outcome: SearchOutcome
    ran: str = ""                                   # '' | 'expand' | 'upgrade'
    skipped: str = ""                               # why a round that would have run did not: 'no_brand'
    health: List[ProviderResult] = field(default_factory=list)
    queries: List[str] = field(default_factory=list)
    verify_results: List[VerificationResult] = field(default_factory=list)
    phash_dropped: int = 0
    pages_fetched: int = 0
    recovered_pages: int = 0                        # X0: free page reads of listings whose image failed
    store_image_wrong: int = 0                      # X0: pages whose own picture is the failed picture itself
    gallery_images: int = 0                         # X0: gallery images offered for pages whose main image failed
    new_candidates: int = 0
    upgraded: bool = False

    @property
    def calls(self) -> int:
        return len(self.health)


class _Budget:
    def __init__(self, total: int) -> None:
        self.left = max(0, int(total))

    def take(self, n: int = 1) -> bool:
        if self.left < n:
            return False
        self.left -= n
        return True


# ---------------------------------------------------------------------------
# Trigger
# ---------------------------------------------------------------------------

def _serper_refused(health: Iterable[ProviderResult]) -> bool:
    """The Serper key was refused in the normal flow (credit / key): its other endpoints would be too."""
    for h in health or ():
        if (h.provider or "") != "serper":
            continue
        if h.status in ("quota", "blocked") or (h.status == "error" and h.http_status in SERPER_REFUSED_HTTP):
            return True
    return False


def _visual_ready(exp: Expansion) -> bool:
    visual = exp.visual
    return visual is not None and bool(getattr(visual, "available", lambda: True)())


def no_usable_brand(spec: SkuSpec) -> bool:
    """True when there is no brand to look for: a placeholder cell ('GENERIC / NO BRAND', brand_placeholder) or an
    empty one, with no brand found in the name or learned. Such a SKU is searched by name only, every listing stays
    at tier 3 and none can be picked (decision brand_not_found), so more paid calls cannot help. The one exception
    is GTIN_POLICY 'strict' with a valid barcode, where a page that carries the same GTIN is tier 2 without a brand."""
    if spec.match_brands or spec.discovered_brands or spec.brand_raw or spec.brand_canonical:
        return False
    return not (spec.gtin and settings.gtin_policy() == "strict")


# ---------------------------------------------------------------------------
# Scope gate (EXPANSION_SCOPE_GATE): the paid steps X1-X5 only where they can find a pick
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _out_of_scope_rules() -> Tuple[Tuple[str, frozenset, frozenset], ...]:
    try:
        with open(EXPANSION_GATE_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):             # pragma: no cover - the file ships with the code
        logger.exception("expand: %s unreadable; no product is out of scope", EXPANSION_GATE_PATH.name)
        return ()
    rules = []
    for entry in data.get("out_of_scope") or []:
        words = frozenset(t for w in entry.get("words") or [] for t in tokens(w))
        unless = frozenset(t for w in entry.get("unless") or [] for t in tokens(w))
        if entry.get("key") and words:
            rules.append((str(entry["key"]), words, unless))
    return tuple(rules)


def out_of_scope(spec: SkuSpec) -> str:
    """The data/expansion_gate.json kind the product is ('flowers'), or '' (a grocery the round may help)."""
    words = set(tokens(spec.raw_name)) | set(tokens(spec.name_ar))
    for key, hits, unless in _out_of_scope_rules():
        if words & hits and not words & unless:
            return key
    return ""


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def host_names_brand(spec: SkuSpec, host: str) -> bool:
    """The site is named after the brand ('bisbell.ae', 'nellara.com', 'shop.nellarafoods.com'): a host label holds
    one of the SKU's brand phrases written without spaces (4+ letters, Latin script)."""
    labels = [_compact(label) for label in (host or "").lower().split(".") if label]
    phrases = [c for c in (_compact(p) for p in spec.match_brands) if len(c) >= 4]
    return any(p in label for p in phrases for label in labels)


def names_brand(spec: SkuSpec, cand: Candidate, score: Optional[Any] = None) -> bool:
    """The listing names the SKU's brand anywhere: an identity field or the snippet (score.matched brand_fields, a
    hard-rejected listing too), or the page / image host is the brand's own site."""
    score = score if score is not None else score_candidate(spec, cand)
    if (score.matched or {}).get("brand_fields"):
        return True
    return any(host_names_brand(spec, url_host(u)) for u in (cand.page_url, cand.image_url) if u)


def _store_or_brand_site(spec: SkuSpec, cand: Candidate) -> bool:
    """A UAE retailer, a known retailer, the brand's own (or a learned) site, any .ae host, or a site named after the
    brand: where the paid steps (site: web search, shopping) would look for the product."""
    for url in (cand.page_url, cand.image_url):
        host = url_host(url)
        if host and (_fetchable(spec, url) or domain_matches(host, spec.learned_domains)
                     or host_names_brand(spec, host)):
            return True
    return False


def brand_on_a_store(spec: SkuSpec, ranked: Sequence[RankedCandidate]) -> bool:
    """A listing of the pool (hard-rejected ones too) names the brand on a store or brand site."""
    return any(rc.status != "excluded" and names_brand(spec, rc.candidate, rc.score)
               and _store_or_brand_site(spec, rc.candidate) for rc in ranked)


def _brand_found(ranked: Sequence[RankedCandidate]) -> bool:
    """A listing names the brand and survives the identity rules (tier 1 or 2): explain's brand_not_found reversed."""
    return any(rc.status != "excluded" and rc.score is not None and rc.score.tier in (1, 2)
               and not rc.score.hard_reject for rc in ranked)


def scope_gate(spec: SkuSpec, ranked: Sequence[RankedCandidate]) -> str:
    """Why the paid steps X1-X5 should not run as usual for this product, or '' (they run). Read after X0.

    'out_of_scope:<kind>'  a product no store lists as one pack (a florist's bouquet; data/expansion_gate.json): no
                           paid step.
    'brand_not_found'      a brand the Brands Mapping does not know (brand_conf 'sheet_raw', no official site) that
                           no listing names: none survives with it (tier 1/2) and no listing of the pool, hard-
                           rejected ones included, names it on a store or brand site. The brand cell is most likely
                           a typo or an abbreviation the same query text would not find either ('BARTS TRADITON',
                           'SUP/T', 'SQ SALITED'; live runs 2026-10-04/05: no pick in any such row). One Google
                           Shopping probe (X2) still runs: it alone found the brand's own store for 'BISBELL BB2208
                           ...' (row 91), and the rest of the round follows only when it brings a listing that names
                           the brand. A mapped or learned brand is never gated this way: it exists, and a store
                           page Google Images did not rank is what the round is for.
    A product with no usable brand at all never gets here (run_round skips the round: no_usable_brand).
    """
    kind = out_of_scope(spec)
    if kind:
        return OUT_OF_SCOPE_PREFIX + kind
    known = spec.brand_conf in ("mapped", "learned") or bool(spec.official_domains)
    if not known and not _brand_found(ranked) and not brand_on_a_store(spec, ranked):
        return BRAND_NOT_FOUND
    return ""


def trigger(outcome: SearchOutcome, exp: Optional[Expansion]) -> str:
    """'expand' | 'upgrade' | '' (see the module docstring); run_round also skips a SKU with no usable brand."""
    if exp is None or not exp.active():
        return ""
    if outcome.decision in PICK_DECISIONS:
        w = outcome.winner
        if (w is not None and f"{decide.WARN_PREFIX}low_resolution" in w.reasons and _visual_ready(exp)
                and w.fetched is not None and w.fetched.ok and w.fetched.phash
                and w.candidate.image_url.lower().startswith(("http://", "https://"))):
            return "upgrade"
        return ""
    if outcome.decision == "PROVIDER_DOWN" or outcome.failure_code == "VERIFIER_DOWN":
        return ""
    return "expand"


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

def text_query(spec: SkuSpec, custom_query: Optional[str] = None) -> Tuple[str, str]:
    """(text, hl): the staff's custom query, else the plan's Q1 (brand + written-out name + size)."""
    if custom_query and custom_query.strip():
        text = " ".join(custom_query.split())
        plan = build_queries(spec, text)
        return (plan[0].text, plan[0].hl) if plan else ("", "en")
    q1 = next((q for q in build_queries(spec) if q.query_id == "Q1"), None)
    return (q1.text, q1.hl) if q1 is not None else ("", "en")


def site_groups(spec: SkuSpec) -> List[List[str]]:
    """Two small OR groups: the brand's sites + the main UAE retailers, then the other UAE retailers."""
    retailers = [d.lower() for d in trusted_domains().get("uae_retailers", [])]
    official = [d.strip().lower() for d in spec.official_domains if d and d.strip()]
    first = list(dict.fromkeys(official[:MAX_OFFICIAL_SITES] + [d for d in WEB_GROUP_1 if d in retailers]))
    second = list(dict.fromkeys([d for d in retailers if d not in first]
                                + official[MAX_OFFICIAL_SITES:MAX_OFFICIAL_SITES + 2]))
    return [first, second]


# ---------------------------------------------------------------------------
# Hits -> candidates
# ---------------------------------------------------------------------------

def _fetchable(spec: SkuSpec, page_url: str) -> bool:
    """Pages worth one GET: UAE retailers, the brand's own sites, known retail, any .ae host."""
    host = url_host(page_url)
    if not host:
        return False
    data = trusted_domains()
    if domain_matches(host, data.get("stock_or_clipart", [])) or decide._social_host(host):
        return False
    return (domain_matches(host, spec.official_domains) or host.endswith(".ae")
            or domain_matches(host, data.get("uae_retailers", []))
            or domain_matches(host, data.get("other_retail", [])))


def _prefilter(spec: SkuSpec, hits: List[Candidate], negatives) -> List[Candidate]:
    """Page hits in identity order; a hit whose own title / URL already breaks a hard rule is dropped."""
    scored = []
    for hit in hits:
        s = score_candidate(spec, replace(hit, image_url=""), negatives)
        if s.hard_reject:
            logger.debug("expand: %s not fetched (%s)", hit.page_url, ",".join(s.hard_reject))
            continue
        scored.append((hit, s))
    return [c for c, _ in rank(scored)]


def _call(provider, query: str, hl: str, spec: SkuSpec, query_id: str) -> ProviderResult:
    name = str(getattr(provider, "name", "") or type(provider).__name__)
    try:
        res = provider.search(query, hl, spec)
        if not isinstance(res, ProviderResult):
            raise TypeError(f"provider returned {type(res).__name__}, not ProviderResult")
    except Exception as exc:  # isolate a broken source
        logger.warning("expand: provider=%s query_id=%s raised %s", name, query_id, type(exc).__name__)
        res = ProviderResult(provider=name, status="error", error=f"{type(exc).__name__}"[:300])
    cands = [replace(c, query_id=query_id, provider=c.provider or name) for c in (res.candidates or [])
             if isinstance(c, Candidate)]
    status = res.status if res.status in ("ok", "empty", "error", "quota", "blocked") else "error"
    if status == "ok" and not cands:
        status = "empty"
    return replace(res, provider=res.provider or name, status=status, candidates=cands, query_id=query_id)


class _Collector:
    """Turns provider hits into image candidates: direct images and product pages read with pages.py."""

    def __init__(self, inp: RoundInput, report: RoundReport) -> None:
        self.inp = inp
        self.report = report
        self.spec = inp.spec
        self.seen_pages: Set[str] = set()
        self.infos: Dict[str, Tuple[Candidate, Any]] = {}     # page_key -> (listing, PageInfo) of each page read

    def _fetch_pages(self, hits: List[Candidate]) -> List[Candidate]:
        pages = self.inp.exp.pages
        if pages is None or not hits:
            return []

        def one(hit: Candidate) -> List[Candidate]:
            try:
                info = pages.fetch_page(hit.page_url, "")
            except Exception as exc:  # a broken page must not lose the round
                logger.warning("expand: page fetch raised %s for %s", type(exc).__name__, url_host(hit.page_url))
                return []
            if info is None or not getattr(info, "ok", False):
                return []
            self.infos[page_key(hit.page_url)] = (hit, info)
            return page_candidates(info, title=hit.title, snippet=hit.snippet, query_id=hit.query_id, rank=hit.rank)

        with ThreadPoolExecutor(max_workers=max(1, min(PAGE_WORKERS, len(hits)))) as ex:
            lists = list(ex.map(one, hits))
        self.report.pages_fetched += len(hits)
        return [c for lst in lists for c in lst]

    def follow(self, hits: List[Candidate], query_id: str) -> List[Candidate]:
        """Read the pages of these listings (each page once per round) for their own images."""
        todo: List[Candidate] = []
        for hit in hits:
            key = norm_image_url(hit.page_url)
            if key and key not in self.seen_pages:
                self.seen_pages.add(key)
                todo.append(replace(hit, query_id=query_id))
        return self._fetch_pages(todo)

    def collect(self, results: Iterable[ProviderResult], kind: str) -> List[Candidate]:
        """Candidates from one source's results. kind: 'web' | 'shopping' | 'lens'."""
        direct: List[Candidate] = []
        to_follow: List[Candidate] = []
        for res in results:
            for hit in res.candidates:
                image_ok = bool(hit.image_url) and kind != "web" and not is_thumbnail(hit.image_url, hit.width,
                                                                                      hit.height)
                if image_ok:
                    direct.append(replace(hit, sanctioned=bool(hit.sanctioned)))
                if hit.page_url and not image_ok and _fetchable(self.spec, hit.page_url):
                    key = norm_image_url(hit.page_url)
                    if key and key not in self.seen_pages:
                        to_follow.append(hit)
        follow = _prefilter(self.spec, to_follow, self.inp.negatives)
        picked: List[Candidate] = []
        for hit in follow:
            key = norm_image_url(hit.page_url)
            if key in self.seen_pages:
                continue
            self.seen_pages.add(key)
            picked.append(hit)
            if len(picked) >= MAX_PAGES[kind]:
                break
        return direct + self._fetch_pages(picked)


# ---------------------------------------------------------------------------
# X0: listings whose page is the product but whose image failed
# ---------------------------------------------------------------------------

def _image_failed(rc: RankedCandidate) -> bool:
    """The picture, not the listing, is what failed: not downloadable, a thumbnail or banner, another
    brand's pack on the label, or not a single front packshot."""
    if rc.fetched is not None and not rc.fetched.ok:
        return True
    if rc.quality is not None and not rc.quality.hard_ok:
        return True
    v = rc.verdict
    return v is not None and v.decision in (decide.MISMATCH, decide.UNSURE) and (
        v.brand_match == "no" or v.view in RECOVER_VIEWS)


def _picture_wrong(spec: SkuSpec, rc: RankedCandidate) -> bool:
    """The failed picture is no picture to offer for this SKU on any page: it failed the quality gate, or it
    was read as another product, another brand, or not a single front pack (RECOVER_VIEWS). A multipack read
    as several products is its normal picture (verify.classify reads it UNSURE, not MISMATCH): the page's own
    copy of it is read like any image, never marked STORE_IMAGE_WRONG."""
    if rc.quality is not None and not rc.quality.hard_ok:
        return True
    v = rc.verdict
    if v is None:
        return False
    if v.decision == decide.MISMATCH or v.brand_match == "no":
        return True
    multipack = (spec.pack_count or 1) > 1
    return v.view in RECOVER_VIEWS and not (multipack and v.view == "multi_product")


_TRACKING_PARAMS = frozenset({"srsltid", "gclid", "fbclid", "gbraid", "wbraid", "msclkid", "ref", "ref_"})


def page_key(url: str) -> str:
    """One product page whatever the tracking parameters ('?srsltid=', 'utm_*'): host + path + the rest of the query."""
    from urllib.parse import parse_qsl, urlencode, urlsplit

    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return (url or "").strip().lower()
    host = (parts.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_"))
    return host + (parts.path or "").rstrip("/").lower() + ("?" + urlencode(query) if query else "")


_LISTING_BRAND_FIELDS = ("title", "page_title", "page_slug")


def recovery_pages(spec: SkuSpec, ranked: Sequence[RankedCandidate]) -> List[RankedCandidate]:
    """X0: up to MAX_RECOVER_PAGES listings, best first, whose page is worth reading for its own image."""
    data = trusted_domains()
    out: List[RankedCandidate] = []
    seen: Set[str] = set()
    for rc in ranked:
        s, cand = rc.score, rc.candidate
        if s is None or s.tier not in (1, 2) or s.hard_reject or rc.status == "excluded":
            continue
        if (cand.provider or "") in (PAGE_PROVIDER, "local_index") and not _picture_wrong(spec, rc):
            continue                       # already the image the page itself shows (read again only for its gallery)
        if not cand.page_url.lower().startswith(("http://", "https://")):
            continue
        host = url_host(cand.page_url)
        if not host or decide._social_host(host) or domain_matches(host, data.get("stock_or_clipart", [])):
            continue
        matched = s.matched or {}
        if not matched.get("brand") or s.size_status == "conflict" or not _image_failed(rc):
            continue
        # the listing itself names the brand where a brand stands, not only the failed image's file name
        if not any(f in (matched.get("brand_fields") or {}) for f in _LISTING_BRAND_FIELDS) \
                or any(str(c).startswith("generic_brand_position") for c in s.conflicts):
            continue
        key = page_key(cand.page_url)
        if key in seen:
            continue
        seen.add(key)
        out.append(rc)
        if len(out) >= MAX_RECOVER_PAGES:
            break
    return out


# ---------------------------------------------------------------------------
# P0 (normal flow, free): the page's own main image next to a trusted listing's picture
# ---------------------------------------------------------------------------
# Run exports 2026-10-04/05: in 35 % of the rows a tier-1/2 listing's picture was another brand's pack (Yumway
# read as 'Max Foods', Dr Bone as 'LOCK&LOCK', Fine tissue as Kleenex), 17 of the 48 rows with no pick among
# them; X0 reads such a page only after nothing was picked. P0 reads the pages of the best trusted listings
# while the normal flow downloads their pictures, and offers each page's own main image (JSON-LD image, else
# og:image: pages.page_candidates) as one more candidate, so the reader verifies it in the same batches.

SAME_PICTURE_DISTANCE = 6          # decide.RESOLUTION_PHASH_MAX: the page shows the listing's own picture


def resolve_pages(pages: Any, injected: bool) -> Any:
    """The page reader of P0: None (the default) -> a PageFetcher, unless the caller injected providers or a
    verifier (tests, the offline eval) or PAGE_MAIN_IMAGES_MAX_PAGES is 0; False -> none; anything else ->
    itself (a test double, a dry run)."""
    if pages is False or (pages is None and (injected or settings.page_main_images_max_pages() <= 0)):
        return None
    return PageFetcher() if pages is None else pages


def main_image_pages(ranked: Sequence[RankedCandidate], max_pages: int) -> List[RankedCandidate]:
    """P0: up to max_pages listings, best first, one per page: tier 1/2, not hard-rejected, on a trusted host (the
    brand's own site, a UAE retailer or a reviewed source: score.source_trust >= TRUST_UAE_RETAILER, never another
    country's section of a store), found by a search, and not a page we read ourselves already (its main image is
    in the pool: local index, page)."""
    from .retrieve import PAGE_READ_PROVIDERS
    from .score import TRUST_UAE_RETAILER

    read = {page_key(rc.candidate.page_url) for rc in ranked
            if (rc.candidate.provider or "").lower() in PAGE_READ_PROVIDERS and rc.candidate.page_url}
    out: List[RankedCandidate] = []
    for rc in ranked:
        if len(out) >= max_pages:
            break
        s, cand = rc.score, rc.candidate
        if s is None or s.tier not in (1, 2) or s.hard_reject or rc.status == "excluded":
            continue
        if (cand.provider or "").lower() in PAGE_READ_PROVIDERS:
            continue
        if not cand.page_url.lower().startswith(("http://", "https://")):
            continue
        if int((s.matched or {}).get("source_trust") or 0) < TRUST_UAE_RETAILER:
            continue
        key = page_key(cand.page_url)
        if key in read:
            continue
        read.add(key)
        out.append(rc)
    return out


def _shows_listing_picture(page_rc: RankedCandidate, listing: RankedCandidate) -> bool:
    """The page's main image is the listing's own picture (same bytes, or the same pHash family), and the listing's
    copy is not a low-resolution one a larger page copy would improve on: offering it again only spends a reading."""
    a, b = listing.fetched, page_rc.fetched
    if a is None or not a.ok or b is None or not b.ok:
        return False
    if a.content_sha256 and a.content_sha256 == b.content_sha256:
        return True
    a_short, b_short = min(a.width or 0, a.height or 0), min(b.width or 0, b.height or 0)
    if a_short < LOW_RES_SHORT_SIDE and b_short > a_short:
        return False
    dist = phash_distance(a.phash, b.phash)
    return dist is not None and dist <= SAME_PICTURE_DISTANCE


class PageMainImages:
    """P0: start() reads the pages of main_image_pages() in background threads (pages.PageFetcher: its rate limits
    and its page cache, which X0 and the expansion round reuse), each thread downloading its page's main image as
    soon as the page is read, while the normal flow downloads the listings' pictures. The image offered is the
    page's own main image: provider 'page', sanctioned False (pre-checked at most, never auto-published), scored
    like any candidate (tier 1/2 kept), not already in the pool, not a reviewer negative (URL or pHash). join()
    waits for the threads until PAGE_MAIN_IMAGES_WAIT_S after the start (a page still loading is left out, its
    thread fills the cache), leaves out an image that is the listing's own picture (_shows_listing_picture) and
    hands the rest to the normal stages (quality, rank, the reader)."""

    def __init__(self, spec: SkuSpec, pages: Any = None, listings: Sequence[RankedCandidate] = (),
                 wait_s: float = 0.0, pool: Any = None, fetcher: Any = None, phash_negatives: Sequence[str] = (),
                 negatives: Any = None) -> None:
        import threading
        import time

        self.spec = spec
        self.listings = list(listings) if pages is not None else []
        self.deadline = time.monotonic() + max(0.0, float(wait_s))
        self.results: Dict[int, Tuple[List[RankedCandidate], int]] = {}   # listing -> (downloaded images, dropped)
        self.offered = 0
        self.late = 0
        self._pages, self._fetcher, self._negatives = pages, fetcher, negatives
        self._phash_negatives = list(phash_negatives or ())
        self._pool = pool
        self._known = {key for key, _ in pool.entries()} if pool is not None else set()
        self._threads = []
        for i in range(len(self.listings)):
            thread = threading.Thread(target=self._read, args=(i,), daemon=True, name="p0-page")
            thread.start()
            self._threads.append(thread)

    @classmethod
    def start(cls, spec: SkuSpec, ranked: Sequence[RankedCandidate], pages: Any, pool: Any = None,
              fetcher: Any = None, phash_negatives: Sequence[str] = (), negatives: Any = None) -> "PageMainImages":
        if pages is None or pool is None or fetcher is None:
            return cls(spec)
        max_pages = settings.page_main_images_max_pages()
        listings = main_image_pages(ranked, max_pages) if max_pages > 0 else []
        return cls(spec, pages, listings, settings.page_main_images_wait_s(), pool, fetcher, phash_negatives,
                   negatives)

    def _read(self, i: int) -> None:
        """One listing's page: read it, then download its main image when that image is worth offering."""
        listing = self.listings[i].candidate
        # never queue behind the host's page rate limit (the expansion round's reads keep their turn)
        read = getattr(self._pages, "fetch_page_now", None) or self._pages.fetch_page
        try:
            info = read(listing.page_url, "")
            todo: List[RankedCandidate] = []
            for cand in page_candidates(info, title=listing.title, snippet=listing.snippet,
                                        query_id=listing.query_id, rank=listing.rank):
                key = norm_image_url(cand.image_url)
                if not key or key in self._known or self._pool.is_excluded(cand.image_url):
                    continue
                score = score_candidate(self.spec, cand, self._negatives)
                if score.tier in (1, 2) and not score.hard_reject:
                    todo.append(RankedCandidate(candidate=cand, score=score))
            if todo:
                self.results[i] = _stages()._fetch(self.spec, self._fetcher, todo, self._phash_negatives)
        except Exception as exc:  # a broken page or download must not lose the search
            logger.warning("pages: P0 page read raised %s for %s", type(exc).__name__, url_host(listing.page_url))

    def join(self, ranked: List[RankedCandidate], pool: Any) -> Tuple[List[RankedCandidate], int]:
        """(ranked plus the offered page images, how many page images were reviewer negatives by pHash). Call it
        after the listings' pictures are downloaded (the listing's own picture is compared with the page's)."""
        import time

        if not self.listings:
            return ranked, 0
        for thread in self._threads:
            thread.join(max(0.0, self.deadline - time.monotonic()))
        self.late = sum(1 for thread in self._threads if thread.is_alive())
        known = {norm_image_url(rc.candidate.image_url) for rc in ranked} | {key for key, _ in pool.entries()}
        kept: List[RankedCandidate] = []
        dropped = same = 0
        for i, listing in enumerate(self.listings):
            if self._threads[i].is_alive() or i not in self.results:
                continue                       # still loading (left out), or nothing worth offering
            fetched, n_dropped = self.results[i]
            dropped += n_dropped
            for rc in fetched:
                key = norm_image_url(rc.candidate.image_url)
                if key in known:
                    continue                   # two pages showing one image: offered once
                known.add(key)
                pool.add(rc.candidate)         # a pool entry the ranked list lacks counts as dropped for the round
                if _shows_listing_picture(rc, listing):
                    same += 1
                    continue
                kept.append(rc)
        self.offered = len(kept)
        logger.info("pages sku=%s: P0 read %d trusted listing pages (%d late), %d main images offered, %d the "
                    "listing's own picture", self.spec.sku_key, len(self.listings), self.late, len(kept), same)
        return list(ranked) + kept, dropped


# ---------------------------------------------------------------------------
# Seeds for visual search
# ---------------------------------------------------------------------------

def _lacks_only_size(spec: SkuSpec, rc: RankedCandidate) -> bool:
    s = rc.score
    matched = s.matched or {}
    return (s.tier == 2 and bool(matched.get("brand")) and s.size_status in ("unknown", "ambiguous")
            and set(spec.variants) <= set(matched.get("variants") or ())
            and float(matched.get("coverage") or 0.0) >= 0.5
            and not any(str(c).startswith(_NOT_ONLY_SIZE) for c in s.conflicts))


def near_matches(spec: SkuSpec, ranked: Sequence[RankedCandidate]) -> List[RankedCandidate]:
    """Seeds for visual search: brand-consistent candidates that were close but not confirmed."""
    out: List[RankedCandidate] = []
    for rc in ranked:
        s = rc.score
        if s is None or s.tier not in (1, 2) or s.hard_reject or rc.status == "excluded":
            continue
        if not rc.candidate.image_url.lower().startswith(("http://", "https://")):
            continue
        v = rc.verdict
        if v is not None and (v.decision == decide.MISMATCH or v.brand_match == "no"):
            continue
        if decide.no_set_aside(spec, rc):
            continue                       # the reader's 'no' (a close size, an overruled flag): no paid seed
        if rc.fetched is not None and not rc.fetched.ok:
            continue                       # the image is not there (404, not an image)
        small = rc.quality is not None and not rc.quality.hard_ok
        if small and not set(rc.quality.hard_reasons or ()) <= SMALL_IMAGE_REASONS:
            continue                       # a banner or a blank frame finds nothing useful
        decision = v.decision if v is not None else decide.UNKNOWN
        if small or decision in (decide.UNSURE, decide.MATCH) or s.tier == 1 or _lacks_only_size(spec, rc):
            out.append(rc)
    return out


def _distinct(seeds: List[RankedCandidate], limit: int) -> List[RankedCandidate]:
    picked: List[RankedCandidate] = []
    for rc in seeds:
        ph = rc.fetched.phash if rc.fetched is not None else None
        if ph and any(phash_distance(ph, p.fetched.phash if p.fetched is not None else None) is not None
                      and phash_distance(ph, p.fetched.phash) <= 6 for p in picked):
            continue
        picked.append(rc)
        if len(picked) >= limit:
            break
    return picked


# ---------------------------------------------------------------------------
# Shared stages (the pipeline's own helpers, imported lazily: pipeline imports this module)
# ---------------------------------------------------------------------------

def _stages():
    from . import pipeline
    return pipeline


def _identity_ok(rc: RankedCandidate) -> bool:
    return rc.score is not None and rc.score.tier is not None and not rc.score.hard_reject


def _merge_into_pool(inp: RoundInput, new: List[Candidate]) -> Tuple[List[RankedCandidate], List[RankedCandidate]]:
    """Add the new candidates to the pool; (every ranked candidate, the new ones), all scored.

    A fetched page's evidence (its name, URL, GTIN) merges into an entry with the same
    image like any other evidence, but it is scraped text: an entry a page candidate
    touched is never sanctioned, so a page can pre-check an image for review but can
    never be what makes it auto-publishable (even when a search API also found the image).
    """
    pool = inp.pool
    by_cand = {id(rc.candidate): rc for rc in inp.ranked}
    # an earlier pass of this round may have given an entry's ranked candidate its downloaded rendition
    by_norm = {norm_image_url(rc.candidate.image_url): rc for rc in inp.ranked}
    by_key: Dict[str, RankedCandidate] = {}
    dropped: Set[str] = set()                   # pHash reviewer negatives of the normal flow
    for key, cand in pool.entries():
        rc = by_cand.get(id(cand)) or by_norm.get(key)
        if rc is None:
            dropped.add(key)
        else:
            by_key[key] = rc
    for cand in new:
        pool.add(cand)
    for key in {norm_image_url(c.image_url) for c in new if (c.provider or "") == PAGE_PROVIDER}:
        pool.unsanction(key)
    everything: List[RankedCandidate] = []
    fresh: List[RankedCandidate] = []
    for key, cand in pool.entries():
        if key in dropped:
            continue
        rc = by_key.get(key)
        if rc is None:
            rc = RankedCandidate(candidate=cand, score=score_candidate(inp.spec, cand, inp.negatives))
            fresh.append(rc)
        elif cand is not rc.candidate:
            if rc.fetched is not None and cand.image_url != rc.candidate.image_url:
                # the image that was downloaded and read stays the one offered
                cand = replace(cand, image_url=rc.candidate.image_url, width=rc.candidate.width,
                               height=rc.candidate.height)
            rc.candidate = cand
            rc.score = score_candidate(inp.spec, cand, inp.negatives)
        everything.append(rc)
    return everything, fresh


def _inherit_readings(everything: List[RankedCandidate], fresh: List[RankedCandidate]) -> int:
    """A new image with the same bytes as one the verifier read gets that reading."""
    fresh_ids = {id(rc) for rc in fresh}
    read = {rc.fetched.content_sha256: rc.verdict for rc in everything
            if id(rc) not in fresh_ids and rc.verdict is not None and rc.fetched is not None and rc.fetched.ok
            and rc.fetched.content_sha256}
    n = 0
    for rc in fresh:
        if rc.verdict is None and rc.fetched is not None and rc.fetched.ok:
            verdict = read.get(rc.fetched.content_sha256)
            if verdict is not None:
                rc.verdict = replace(verdict)
                n += 1
    return n


def _mark_store_image_wrong(fetched_now: List[RankedCandidate], failed_shas: Set[str]) -> int:
    """X0: an image downloaded now that is byte for byte the failed listing picture is the store's own wrong
    picture. It is never read again (no verifier call) and never picked: rejected, with the reason
    STORE_IMAGE_WRONG for the reviewer (the outcome counts it in reject_counts)."""
    n = 0
    for rc in fetched_now:
        f = rc.fetched
        if f is None or not f.ok or not f.content_sha256 or f.content_sha256 not in failed_shas:
            continue
        if STORE_IMAGE_WRONG not in rc.reasons:
            rc.reasons.append(STORE_IMAGE_WRONG)
            n += 1
        rc.status = "rejected"
    return n


def _verify_new(inp: RoundInput, everything: List[RankedCandidate],
                max_calls: int = MAX_VERIFY_CALLS, first_ids: Set[int] = frozenset()) -> List[VerificationResult]:
    """Read the unread usable tier-1/2 images, best first (the candidates in first_ids before the others)."""
    p = _stages()
    # one copy per picture first (retrieve.reader_queue): a near-copy waits behind the other pictures, and one of an
    # image read MATCH is not read at all
    todo = [rc for rc in reader_queue([rc for rc in everything if p._usable(rc)])
            if rc.verdict is None and rc.score.tier in (1, 2) and STORE_IMAGE_WRONG not in rc.reasons]
    if first_ids:
        todo.sort(key=lambda rc: id(rc) not in first_ids)       # stable: rank order within each group
    out: List[VerificationResult] = []
    if max_calls <= 0 or not todo:
        return out
    first = todo[:VERIFY_BATCH]
    res = p._verify(inp.spec, inp.verifier, first)
    if res is None:
        return out
    out.append(res)
    if res.status == "ok" and len(out) < max_calls:
        matched = any(rc.verdict is not None and rc.verdict.decision == decide.MATCH for rc in first)
        rest = [rc for rc in todo[VERIFY_BATCH:] if rc.verdict is None]
        if not matched and rest:
            res2 = p._verify(inp.spec, inp.verifier, rest[:VERIFY_BATCH])
            if res2 is not None:
                out.append(res2)
    return out


def _record(report: RoundReport, res: ProviderResult, what: str) -> None:
    report.health.append(res)
    report.queries.append(f"{res.provider}[{res.query_id}]: {what}")


# ---------------------------------------------------------------------------
# The round
# ---------------------------------------------------------------------------

def _grow(inp: RoundInput, report: RoundReport, new: List[Candidate],
          verify_calls: int = MAX_VERIFY_CALLS, new_first: bool = False,
          failed_shas: Set[str] = frozenset()) -> Tuple[List[RankedCandidate], int, int]:
    """The normal stages over the pool grown by `new`: merge, download, quality, verify, route.

    report.outcome is re-decided over everything (the normal readings plus every reading of this
    round). new_first: the verifier reads the new candidates before older unread ones (X0's one call
    is for the images the pages showed). Every image downloaded now (a new candidate, or a pool
    image a page's evidence lifted into the download slots) that is byte for byte an image the
    verifier read inherits that reading; with failed_shas (X0: the failed listing pictures) it is
    marked STORE_IMAGE_WRONG instead of being read. Returns (every ranked candidate, how many were
    new, how many of those were downloaded).
    """
    spec = inp.spec
    p = _stages()
    everything, fresh = _merge_into_pool(inp, new)
    # The new candidates, and the pool's never-downloaded ones that are tier 1/2 now (a page's
    # evidence merged into an image the normal flow ranked below its download slots).
    fresh_ids = {id(rc) for rc in fresh}
    unseen = [rc for rc in everything if id(rc) not in fresh_ids and rc.fetched is None]
    fetch_list = [rc for rc in rank_rcs(fresh + unseen) if _identity_ok(rc) and rc.score.tier in (1, 2)]
    kept, n_dropped = p._fetch(spec, inp.fetcher, fetch_list, inp.phash_negatives) if fetch_list else ([], 0)
    gone = {id(rc) for rc in fetch_list} - {id(rc) for rc in kept}
    everything = [rc for rc in everything if id(rc) not in gone]
    report.phash_dropped += n_dropped
    p._assess(kept, spec)
    everything = p._rerank(everything)
    _inherit_readings(everything, kept)
    if failed_shas:
        report.store_image_wrong += _mark_store_image_wrong(kept, failed_shas)
    report.verify_results.extend(_verify_new(inp, everything, verify_calls,
                                             {id(rc) for rc in fresh} if new_first else frozenset()))
    report.outcome = decide.route(spec, everything, list(inp.results) + report.verify_results,
                                  list(inp.health) + report.health, inp.relaxed_ids)
    return everything, len(fresh), len(kept)


def _main_image_key(listing: Candidate, info: Any) -> str:
    main = page_candidates(info, title=listing.title, snippet=listing.snippet, max_images=1)
    return norm_image_url(main[0].image_url) if main else ""


def _gallery_of(collector: "_Collector", keys: Sequence[str]) -> List[Candidate]:
    """X0: up to MAX_GALLERY_IMAGES gallery images of each of these pages (pages.gallery_candidates). Under a replay
    cassette an image it holds no download of is left out (no gallery, never a miss)."""
    from . import cassette

    out: List[Candidate] = []
    for key in keys:
        listing, info = collector.infos[key]
        for cand in gallery_candidates(info, title=listing.title, snippet=listing.snippet, query_id="X0",
                                       rank=listing.rank, max_images=MAX_GALLERY_IMAGES):
            if cassette.can_download(cand.image_url):
                out.append(cand)
    return out


def _main_failed(spec: SkuSpec, everything: Sequence[RankedCandidate], main_key: str) -> bool:
    """The page's main image, as the first X0 pass left it, is no picture for this SKU: the same bytes as the
    picture that failed (STORE_IMAGE_WRONG), or read / checked as wrong (_picture_wrong)."""
    rc = next((r for r in everything if norm_image_url(r.candidate.image_url) == main_key), None)
    return rc is not None and (STORE_IMAGE_WRONG in rc.reasons or _picture_wrong(spec, rc))


def _recover(inp: RoundInput, report: RoundReport, collector: "_Collector") -> Optional[List[RankedCandidate]]:
    """X0 (free): read the pages of right-product listings whose image failed; None when nothing new.

    A page whose main image is no good for the SKU offers up to MAX_GALLERY_IMAGES more images of its own
    product gallery (provider 'page', page_gallery True, pre-checked only on a MATCH reading): with the main
    images when the main image is known bad before any reading (it is the picture that failed, or the listing
    was the page's own image), else in a second pass once the first pass read it as wrong. Both passes share
    X0's RECOVER_VERIFY_CALLS; a gallery pass with no call left still downloads and offers its images (the
    paid steps' reads, within their own budgets, may read them; unread they are never pre-checked).
    """
    if inp.exp.pages is None:
        return None
    spec = inp.spec
    pages = recovery_pages(spec, inp.ranked)
    hits = [rc.candidate for rc in pages]
    if not hits:
        return None
    new = collector.follow(hits, "X0")
    report.recovered_pages = len(hits)
    if not new:
        logger.info("expand sku=%s: X0 read %d pages, no image of their own", spec.sku_key, len(hits))
        return None
    # the pictures that failed: a page whose own picture is one of them shows the wrong product itself
    failed = {rc.fetched.content_sha256 for rc in pages
              if rc.fetched is not None and rc.fetched.ok and rc.fetched.content_sha256
              and _picture_wrong(spec, rc)}
    main_keys: Dict[str, str] = {}
    known_bad: List[str] = []
    for rc in pages:
        key = page_key(rc.candidate.page_url)
        if key not in collector.infos or key in main_keys:
            continue
        main_keys[key] = _main_image_key(*collector.infos[key])
        own = (rc.candidate.provider or "") in (PAGE_PROVIDER, "local_index")
        if main_keys[key] and (own or main_keys[key] == norm_image_url(rc.candidate.image_url)):
            known_bad.append(key)
    first_gallery = _gallery_of(collector, known_bad)
    calls_before = len(report.verify_results)
    everything, n_new, n_kept = _grow(inp, report, new + first_gallery, RECOVER_VERIFY_CALLS, new_first=True,
                                      failed_shas=failed)
    report.new_candidates += n_new
    report.gallery_images += len(first_gallery)
    logger.info("expand sku=%s: X0 read %d pages, %d new candidates (%d fetched, %d the same wrong picture, "
                "%d gallery) -> %s", spec.sku_key, len(hits), n_new, n_kept, report.store_image_wrong,
                len(first_gallery), report.outcome.decision)
    if report.outcome.decision in PICK_DECISIONS or report.outcome.failure_code == "VERIFIER_DOWN":
        return everything
    later = [key for key, main in main_keys.items()
             if key not in known_bad and main and _main_failed(spec, everything, main)]
    second_gallery = _gallery_of(collector, later)
    if not second_gallery:
        return everything
    calls_left = max(0, RECOVER_VERIFY_CALLS - (len(report.verify_results) - calls_before))
    everything, n_new, n_kept = _grow(replace(inp, ranked=everything), report, second_gallery, calls_left,
                                      new_first=True, failed_shas=failed)
    report.new_candidates += n_new
    report.gallery_images += len(second_gallery)
    logger.info("expand sku=%s: X0 gallery of %d pages whose main image failed, %d images (%d fetched, %d verifier "
                "calls left) -> %s", spec.sku_key, len(later), n_new, n_kept, calls_left, report.outcome.decision)
    return everything


def _winner_read_as_match(outcome: SearchOutcome) -> bool:
    """A pick whose own label the verifier read as MATCH: the product is found, more paid calls cannot improve it.
    A weaker pick (a tier-1 candidate left UNSURE, a corroborated tier-2 one) is not: the visual searches may still
    find a picture that reads as a MATCH, so the round goes on, as it always did."""
    w = outcome.winner
    return (outcome.decision in PICK_DECISIONS and w is not None and w.verdict is not None
            and w.verdict.decision == decide.MATCH)


def _expand(inp: RoundInput, report: RoundReport) -> RoundReport:
    exp, spec = inp.exp, inp.spec
    collector = _Collector(inp, report)

    # X0 (free): when the pages of the listings already found give a pick, no paid call is made
    recovered = _recover(inp, report, collector)
    if recovered is not None:
        if report.outcome.decision in PICK_DECISIONS or report.outcome.failure_code == "VERIFIER_DOWN":
            # a pick, or nobody could read X0's images: the paid steps would not be read either
            _append_health(report)
            return report
        inp = replace(inp, ranked=recovered)

    # the paid steps only where they can find a pick (EXPANSION_SCOPE_GATE; X0 above is free and always ran)
    gate = scope_gate(spec, inp.ranked) if settings.expansion_scope_gate() else ""
    if gate.startswith(OUT_OF_SCOPE_PREFIX):
        report.skipped = gate
        logger.info("expand sku=%s: paid steps skipped (%s)", spec.sku_key, gate)
        _append_health(report)
        return report
    probe = gate == BRAND_NOT_FOUND

    budget = _Budget(exp.max_calls)
    serper_ok = not _serper_refused(inp.health)
    text, hl = text_query(spec, inp.custom_query)
    groups = site_groups(spec)
    new: List[Candidate] = []

    # X1 + X2 in parallel (a brand no store names: the X2 probe alone first, X1 only once it names the brand)
    jobs: List[Tuple[str, Any, str, str]] = []
    if text and serper_ok:
        if exp.web is not None and groups[0] and not probe and budget.take():
            jobs.append(("X1", exp.web, site_query(text, groups[0]), "web"))
        if exp.shopping is not None and budget.take():
            jobs.append(("X2", exp.shopping, text, "shopping"))
    if probe and not jobs:
        report.skipped = gate
        logger.info("expand sku=%s: paid steps skipped (%s, no shopping probe)", spec.sku_key, gate)
        _append_health(report)
        return report
    if jobs:
        with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
            futs = [(qid, query, kind, ex.submit(_call, prov, query, hl, spec, qid)) for qid, prov, query, kind in jobs]
            done = [(qid, query, kind, f.result()) for qid, query, kind, f in futs]
        for qid, query, kind, res in done:  # noqa: B007
            _record(report, res, query)
            new.extend(collector.collect([res], kind))
    if probe:
        hits = [c for res in report.health for c in res.candidates]
        if not any(names_brand(spec, c) for c in hits + new):
            report.skipped = gate
            logger.info("expand sku=%s: the shopping probe names the brand nowhere either; the other paid steps "
                        "skipped (%s)", spec.sku_key, gate)
            _append_health(report)
            return report
        if exp.web is not None and groups[0] and budget.take():
            query = site_query(text, groups[0])
            res = _call(exp.web, query, hl, spec, "X1")
            _record(report, res, query)
            new.extend(collector.collect([res], "web"))

    # X3, X4: visual search from the normal flow's near-matches
    seeds = _distinct(near_matches(spec, inp.ranked), MAX_LENS_SEEDS) if _visual_ready(exp) else []
    skip = ("lens_serper",) if not serper_ok else ()

    # Stop as soon as there is a winner: when a paid step could still follow (a visual search, or X5), what X1 + X2
    # found goes through the normal stages now, and a pick spares those calls (each a paid call and seconds of
    # waiting). Without a pick the round goes on: the seeds above stay the normal flow's near-matches, and the
    # later finds are grown over the pool as it is now. With no step left to spare, one grow at the end, as ever.
    visual_next = bool(seeds) and _next_backend(exp.visual, skip) is not None
    x5_next = (not seeds and bool(text) and serper_ok and exp.web is not None and len(groups) > 1 and bool(groups[1])
               and not _promising(spec, new, inp.negatives))
    found_early: List[Candidate] = []
    routed = 0                                  # paid calls the outcome's re-route already holds
    if new and budget.left > 0 and (visual_next or x5_next):
        everything, n_new, n_kept = _grow(inp, report, new)
        report.new_candidates += n_new
        routed = len(report.health)
        logger.info("expand sku=%s: X1/X2 %d calls, %d pages, %d new candidates (%d fetched) -> %s",
                    spec.sku_key, report.calls, report.pages_fetched, n_new, n_kept, report.outcome.decision)
        if _winner_read_as_match(report.outcome) or report.outcome.failure_code == "VERIFIER_DOWN":
            return report                       # a winner: no more paid calls (the re-route holds the ones made)
        found_early, new = new, []
        inp = replace(inp, ranked=everything)
    serpapi_used = 0
    for i, seed in enumerate(seeds):
        if budget.left <= 0:
            break
        nxt = _next_backend(exp.visual, skip)
        if nxt is None or (nxt == "lens_serpapi" and serpapi_used >= MAX_SERPAPI_SEEDS):
            break
        results = _visual(exp.visual, seed.candidate.image_url, spec, f"X{3 + i}", budget, skip,
                          serpapi_left=MAX_SERPAPI_SEEDS - serpapi_used)
        for res in results:
            _record(report, res, seed.candidate.image_url)
            serpapi_used += 1 if res.provider == "lens_serpapi" else 0
        new.extend(collector.collect(results, "lens"))

    # X5: the other UAE retailers, only when nothing promising turned up
    if (not seeds and text and serper_ok and exp.web is not None and len(groups) > 1 and groups[1]
            and budget.left > 0 and not _promising(spec, found_early + new, inp.negatives) and budget.take()):
        query = site_query(text, groups[1])
        res = _call(exp.web, query, hl, spec, "X5")
        _record(report, res, query)
        new.extend(collector.collect([res], "web"))

    if not new:
        _append_health(report, routed)
        logger.info("expand sku=%s: %d calls, nothing new", spec.sku_key, report.calls)
        return report

    # the normal stages over the grown pool
    _, n_new, n_kept = _grow(inp, report, new)
    report.new_candidates += n_new
    logger.info("expand sku=%s: %d calls, %d pages, %d new candidates (%d fetched), %d verifier calls -> %s",
                spec.sku_key, report.calls, report.pages_fetched, n_new, n_kept,
                sum(int(r.calls or 0) for r in report.verify_results), report.outcome.decision)
    return report


def rank_rcs(rcs: List[RankedCandidate]) -> List[RankedCandidate]:
    by_id = {id(rc.candidate): rc for rc in rcs}
    return [by_id[id(c)] for c, _ in rank([(rc.candidate, rc.score) for rc in rcs])]


def _promising(spec: SkuSpec, cands: List[Candidate], negatives) -> bool:
    return any(score_candidate(spec, c, negatives).tier in (1, 2) for c in cands)


def _next_backend(visual, skip: Sequence[str]) -> Optional[str]:
    names = getattr(visual, "backends", None)
    if names is None:
        return getattr(visual, "name", "visual")
    for backend in names:
        if backend.name in skip:
            continue
        if getattr(visual, "_usable", lambda b: True)(backend):
            return backend.name
    return None


def _visual(visual, image_url: str, spec: SkuSpec, query_id: str, budget: _Budget, skip: Sequence[str],
            serpapi_left: int) -> List[ProviderResult]:
    """One seed through the visual search, within the call budget; SerpApi only while allowed."""
    results: List[ProviderResult] = []
    backends = getattr(visual, "backends", None)
    if backends is None:                       # a test double with its own search()
        if not budget.take():
            return results
        try:
            out = visual.search(image_url, spec, query_id, 1)
        except Exception as exc:
            out = [ProviderResult(provider="visual", status="error", error=type(exc).__name__)]
        return [_stamp(r, query_id) for r in out or []][:1]
    for backend in backends:
        if backend.name in skip or not getattr(visual, "_usable", lambda b: True)(backend):
            continue
        if backend.name == "lens_serpapi" and serpapi_left <= 0:
            continue
        if not budget.take():
            break
        res = _call(backend, image_url, "en", spec, query_id)
        results.append(res)
        if res.provider == "lens_serpapi":
            serpapi_left -= 1
        if res.status in ("ok", "empty"):
            break
    return results


def _stamp(res: ProviderResult, query_id: str) -> ProviderResult:
    cands = [replace(c, query_id=query_id, provider=c.provider or res.provider) for c in res.candidates
             if isinstance(c, Candidate)]
    return replace(res, query_id=query_id, candidates=cands)


def _append_health(report: RoundReport, skip: int = 0) -> None:
    """Paid calls of a round that did not re-route still belong in the outcome's provider_health. skip: how many of
    report.health an earlier re-route (decide.route over the pool grown by them) already put there."""
    if report.health[skip:]:
        report.outcome.provider_health.extend(r.health() for r in report.health[skip:])


def _identity_key(rc: RankedCandidate) -> Tuple:
    """score.rank_key's identity part: tier, size, variants, class coverage, no soft conflict, source trust
    (no quality)."""
    return rank_key(rc.candidate, rc.score)[:IDENTITY_KEYS]


def _upgrade(inp: RoundInput, report: RoundReport) -> RoundReport:
    exp, spec, outcome = inp.exp, inp.spec, inp.outcome
    winner = outcome.winner
    # Identity before image quality: a sharper copy may replace the pick only when its own identity
    # evidence is at least as strong (a Lulu pick is never swapped for an amazon.in copy) and it
    # brings no review warning the pick did not have (other than losing low_resolution).
    winner_key = _identity_key(winner)
    winner_warnings = set(decide.warning_codes(winner.reasons))
    budget = _Budget(min(1, exp.max_calls))
    skip = ("lens_serper",) if _serper_refused(inp.health) else ()
    results = _visual(exp.visual, winner.candidate.image_url, spec, "XU", budget, skip,
                      serpapi_left=MAX_SERPAPI_SEEDS)
    for res in results:
        _record(report, res, winner.candidate.image_url)
    collector = _Collector(inp, report)
    cands = collector.collect(results, "lens")
    known = {norm_image_url(rc.candidate.image_url) for rc in inp.ranked} | {k for k, _ in inp.pool.entries()}
    fresh: List[RankedCandidate] = []
    for c in cands:
        key = norm_image_url(c.image_url)
        if not key or key in known or inp.pool.is_excluded(c.image_url):
            continue
        known.add(key)
        rc = RankedCandidate(candidate=c, score=score_candidate(spec, c, inp.negatives))
        if _identity_ok(rc) and _identity_key(rc) <= winner_key:
            fresh.append(rc)
    report.new_candidates = len(fresh)
    w_short = min(winner.fetched.width or 0, winner.fetched.height or 0)
    family: List[RankedCandidate] = []
    if fresh:
        p = _stages()
        kept, n_dropped = p._fetch(spec, inp.fetcher, rank_rcs(fresh)[:UPGRADE_MAX_FETCH], inp.phash_negatives)
        report.phash_dropped += n_dropped
        p._assess(kept, spec)
        for rc in kept:
            if not p._usable(rc):
                continue
            d = phash_distance(rc.fetched.phash, winner.fetched.phash)
            short = min(rc.fetched.width or 0, rc.fetched.height or 0)
            if d is not None and d <= UPGRADE_PHASH_DISTANCE and short >= LOW_RES_SHORT_SIDE and short > w_short:
                family.append(rc)
        if family:
            res = p._verify(spec, inp.verifier, family[:VERIFY_BATCH])
            if res is not None:
                report.verify_results.append(res)
    good = [rc for rc in family[:VERIFY_BATCH]
            if rc.verdict is not None and rc.verdict.decision == decide.MATCH and _identity_key(rc) <= winner_key]
    health = list(inp.health) + report.health
    if good:
        up = good[0]
        trial = list(inp.ranked)
        trial.insert(next(i for i, rc in enumerate(trial) if rc is winner), up)
        out = decide.route(spec, trial, list(inp.results) + report.verify_results, health, inp.relaxed_ids)
        new_warnings = set(decide.warning_codes(up.reasons)) - winner_warnings - {"low_resolution"}
        keep = (out.winner is up and out.decision in PICK_DECISIONS and not new_warnings
                and not (outcome.decision == "AUTO_PUBLISH" and out.decision != "AUTO_PUBLISH"))
        if keep:
            inp.pool.add(up.candidate)
            report.outcome = out
            report.upgraded = True
            logger.info("expand sku=%s: low-resolution pick upgraded to %s (%sx%s)", spec.sku_key,
                        up.candidate.image_url, up.fetched.width, up.fetched.height)
            return report
    # restore the original decision exactly (route() is idempotent over the same inputs)
    if report.health or report.verify_results:
        report.outcome = decide.route(spec, inp.ranked, inp.results, health, inp.relaxed_ids)
    logger.info("expand sku=%s: no higher-resolution copy of the pick (%d matches, %d in its pHash family)",
                spec.sku_key, len(cands), len(family))
    return report


def run_round(inp: RoundInput) -> RoundReport:
    """Run the expansion round when the outcome calls for it (see the module docstring). Never raises."""
    report = RoundReport(outcome=inp.outcome)
    kind = trigger(inp.outcome, inp.exp)
    if kind == "expand" and no_usable_brand(inp.spec):
        report.skipped = NO_BRAND
        logger.info("expand sku=%s: skipped, no usable brand (nothing the stores list could be picked)",
                    inp.spec.sku_key)
        return report
    if not kind:
        return report
    report.ran = kind
    snapshot = [(rc, rc.candidate, rc.score, rc.fetched, rc.quality, rc.verdict) for rc in inp.ranked]
    try:
        return _upgrade(inp, report) if kind == "upgrade" else _expand(inp, report)
    except Exception:  # the normal decision stands; the paid calls already made stay recorded
        logger.exception("expand sku=%s: the %s round failed; the normal decision stands", inp.spec.sku_key, kind)
        for rc, cand, score, fetched, quality, verdict in snapshot:
            rc.candidate, rc.score, rc.fetched, rc.quality, rc.verdict = cand, score, fetched, quality, verdict
        safe = RoundReport(outcome=decide.route(inp.spec, inp.ranked, inp.results,
                                                list(inp.health) + report.health, inp.relaxed_ids),
                           ran=kind, health=report.health, queries=report.queries,
                           verify_results=report.verify_results)
        return safe
