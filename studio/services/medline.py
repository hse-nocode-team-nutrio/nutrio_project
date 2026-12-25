"""Public health-topic search in the US National Library of Medicine catalog."""
import hashlib
import re
import time
from html import unescape
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree

from django.core.cache import cache
from django.utils.html import strip_tags

from studio.services.common import Problem


def search(topic):
    topic = " ".join(topic.lower().split()) if isinstance(topic, str) else ""
    if not re.fullmatch(r"[a-z][a-z0-9-]*(?: [a-z0-9-]+){0,7}", topic) or len(topic) > 80:
        return []
    key = "medline:topic:" + topic.replace(" ", "_")
    cached = cache.get(key)
    if cached is not None:
        return cached
    # Stay below NLM's per-IP request ceiling for this local server.
    window = "medline:requests:" + str(int(time.time()) // 60)
    cache.add(window, 0, timeout=120)
    if cache.incr(window) > 40:
        raise Problem("Поиск MedlinePlus занят. Попробуйте через минуту.", 429)
    params = urlencode({"db": "healthTopics", "term": topic, "retmax": 3, "tool": "Nutrio"})
    try:
        with urlopen("https://wsearch.nlm.nih.gov/ws/query?" + params, timeout=10) as response:
            raw = response.read(256001)
        if len(raw) > 256000:
            raise ValueError
        root = ElementTree.fromstring(raw)
        if root.tag != "nlmSearchResult" or root.find("count") is None:
            raise ValueError
    except (OSError, HTTPException, ValueError, ElementTree.ParseError):
        raise Problem("Сейчас не удалось получить материалы MedlinePlus. Попробуйте позже.", 503)

    results = []
    for doc in root.findall("list/document"):
        url = doc.get("url", "")
        if not re.fullmatch(r"https://medlineplus\.gov/[a-z0-9-]+\.html", url):
            continue
        fields = {}
        for element in doc.findall("content"):
            name = element.get("name", "").lower()
            if name in {"title", "fullsummary"}:
                markup = " ".join(element.itertext())
                fields[name] = " ".join(unescape(strip_tags(markup)).split())
        if fields.get("title") and fields.get("fullsummary"):
            article = fields["fullsummary"][:6000]
            results.append({"id": "medline-" + url.rsplit("/", 1)[1][:-5],
                            "title": "MedlinePlus · " + fields["title"], "url": url,
                            "text": article, "version": hashlib.sha256(article.encode()).hexdigest()[:10]})
    cache.set(key, results, timeout=12 * 3600)
    return results
