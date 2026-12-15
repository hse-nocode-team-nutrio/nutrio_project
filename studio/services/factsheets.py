"""Look up nutrition references in WHO fact sheets and NIH/NIDDK patient materials."""
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from bs4 import BeautifulSoup
from django.core.cache import cache


WHO = "https://www.who.int/news-room/fact-sheets"
NIH = "https://www.niddk.nih.gov"
NIH_PUBLIC = NIH + "/health-information/"
TTL = 12 * 3600


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        if dest.scheme != "https" or dest.netloc != urlsplit(req.full_url).netloc:
            raise OSError("Unexpected catalog redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    request = Request(url, headers={"User-Agent": "Nutrio/1.0 (nutrition reference lookup)"})
    with build_opener(OfficialRedirect).open(request, timeout=7) as response:
        data = response.read(1500001)
    if len(data) > 1500000:
        raise ValueError("Catalog response is too large")
    return data


def catalog(provider):
    key = "factsheets:catalog:" + provider
    urls = cache.get(key)
    if urls is not None:
        return urls
    if provider == "WHO":
        page = BeautifulSoup(fetch(WHO), "html.parser")
        links = (urljoin(WHO, a["href"]) for a in page.select("a[href]"))
        pattern = re.escape(WHO + "/detail/") + r"[a-z0-9-]+"
    else:
        page = ElementTree.fromstring(fetch(NIH + "/sitemap-sc.xml"))
        links = (node.text or "" for node in page.findall(".//{*}loc"))
        pattern = re.escape(NIH_PUBLIC) + r"[a-z0-9-]+(?:/[a-z0-9-]+)*"
    urls = sorted({url for url in links if re.fullmatch(pattern, url)})
    if not urls:
        raise ValueError("Catalog format not recognized")
    cache.set(key, urls, TTL)
    return urls


def words(value):
    ignored = {"who", "nih", "niddk", "and", "for", "the", "of", "in", "health", "information",
               "recommendation", "guideline", "dietary", "intake", "food", "nutrition"}
    return {word.removesuffix("s") for word in re.findall("[a-z0-9]+", value.lower())
            if word.removesuffix("s") not in ignored}


def best_page(provider, topic):
    terms = words(topic)
    # WHO uses broader page titles for some common nutrition terms.
    aliases = {"salt": "sodium", "sugar": "healthy diet", "sweetener": "healthy diet",
               "fiber": "healthy diet", "fibre": "healthy diet", "fruit": "healthy diet",
               "vegetable": "healthy diet", "breastfeeding": "infant young child feeding"}
    ranked_terms = set(terms)
    if provider == "WHO":
        for term in terms:
            ranked_terms.update(words(aliases.get(term, "")))
    best, highest = None, (0, 0, 0, 0)
    for url in catalog(provider):
        path = url.split("/detail/" if provider == "WHO" else "/health-information/", 1)[1]
        parts = path.split("/")
        if parts[-1] in {"clinical-trials", "diagnosis", "treatment"}:
            continue
        tokens = words(path)
        matches = ranked_terms & tokens
        if not matches:
            continue
        score = (len(terms & tokens), len(matches),
                 int(parts[-1] == "eating-diet-nutrition"), -len(tokens))
        if score > highest:
            highest, best = score, url
    return best


def search_provider(provider, topic):
    url = best_page(provider, topic)
    if not url:
        return []
    key = "factsheets:article:" + hashlib.sha256(url.encode()).hexdigest()
    row = cache.get(key)
    if row is None:
        page = BeautifulSoup(fetch(url), "html.parser", from_encoding="utf-8")
        article = page.select_one("article.sf-detail-body-wrapper" if provider == "WHO" else "article.dk-content")
        heading = page.select_one("h1")
        if article is None or heading is None:
            raise ValueError("Article format not recognized")
        for extra in article.select("nav, aside, script, style, form, footer"):
            extra.decompose()
        blocks = [el.get_text(" ", strip=True) for el in article.select("h2, h3, p, li")
                  if not el.find_parent(["li", "p"]) and el.get_text(strip=True)]
        if not blocks:
            raise ValueError("Missing article body")
        title = heading.get_text(" ", strip=True)
        row = {"id": provider.lower() + "-" + key[-16:], "url": url,
               "title": ("ВОЗ" if provider == "WHO" else "NIH · NIDDK") + " · " + title,
               "text": "\n".join(blocks), "version": hashlib.sha256("\n".join(blocks).encode()).hexdigest()[:10]}
        cache.set(key, row, TTL)
    return [{**row, "text": row["text"][:15000]}]


def search(topic):
    if not isinstance(topic, str) or not re.fullmatch(r"[a-zA-Z0-9 -]{1,80}", topic):
        return [], []
    results, unavailable = [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name: pool.submit(search_provider, name, topic) for name in ("WHO", "NIH")}
        for name, job in jobs.items():
            try:
                results.extend(job.result())
            except (OSError, HTTPException, ValueError, ElementTree.ParseError):
                unavailable.append("ВОЗ" if name == "WHO" else "NIH")
    return results, unavailable
