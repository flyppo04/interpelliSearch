"""Test su pagine salvate (tests/fixtures). Lancio: python -m unittest"""
import unittest
from pathlib import Path

from watcher import fetch, filters, sources

FIXTURES = Path(__file__).parent / "fixtures"
RULES = {"must_any": ["interpell", "supplenz"],
         "classes": {"A041": ["A041", "A41"], "B016": ["B016", "B16", "laboratorio di informatica"], "AR02": ["AR02"]},
         "other": ["informatic"],
         "exclude_any": ["esit", "graduatoria definitiva", "individuat"]}


class TestRss(unittest.TestCase):
    def setUp(self):
        body = (FIXTURES / "ustms_feed.xml").read_bytes()
        self.items = list(sources.parse_rss(body, "https://www.ustms.it/"))

    def test_reads_all_items(self):
        self.assertEqual(len(self.items), 10)
        first = self.items[0]
        self.assertEqual(first["titolo"], "LUCCA – INTERPELLO PER SUPPLENZA A041- 16h settimanali")
        self.assertEqual(first["url"], "https://www.ustms.it/?p=9141")  # link breve, senza titolo
        self.assertEqual(first["data"], "2026-11-24")

    def test_filter_labels_every_class(self):
        labels = {i["titolo"]: filters.classes(f"{i['titolo']} {i['testo']}", RULES) for i in self.items}
        self.assertEqual(labels["LUCCA – INTERPELLO PER SUPPLENZA A041- 16h settimanali"], ["A041"])
        self.assertEqual(labels["I.T.C. ZACCAGNA: INTERPELLO CLASSE DI CONCORSO A041"], ["A041"])
        self.assertEqual(labels["IC MORATTI-BONOMI: Interpello c.d.c. EEEE – sede Monzone"], ["EEEE"])


class TestHtml(unittest.TestCase):
    def test_collects_links(self):
        body = (FIXTURES / "scuola_interpelli.html").read_bytes()
        items = list(sources.parse_html(body, "https://scuola.example.it/interpelli/"))
        titles = [i["titolo"] for i in items]
        self.assertIn("Interpello cl. di concorso A041 – SCIENZE E TECNOLOGIE INFORMATICHE", titles)
        self.assertIn("https://scuola.example.it/interpello-a041/", [i["url"] for i in items])  # link relativo risolto
        self.assertIn("Interpello cl. di concorso A040 – ELETTRONICA", titles)  # testo dentro <b> incluso
        self.assertEqual(len(items), 3)  # Home + 2 interpelli: duplicati e link senza testo scartati


class TestNotAFeed(unittest.TestCase):
    def test_error_names_the_page(self):
        from unittest import mock
        page = b"<html><head><title>Access denied</title></head><body><p>x</div></body></html>"
        with mock.patch.object(fetch, "get", return_value=page):
            with self.assertRaisesRegex(ValueError, "Access denied"):
                sources.read({"name": "x", "type": "rss", "url": "https://usp.example.it/feed/"})


class TestRobots(unittest.TestCase):
    URL = "https://sito.example/pagina"

    def test_two_groups_one_forbids(self):
        # caso reale: un blocco permette tutto, un secondo blocco aggiunto dal gestore vieta tutto
        lines = ["User-agent: *", "Allow: /", "", "User-agent: GPTBot", "Disallow: /", "",
                 "User-agent: *", "Disallow: /", "Allow: /presentazione/"]
        self.assertFalse(fetch.robots_allow(lines, self.URL))

    def test_only_other_bots_forbidden(self):
        lines = ["User-agent: GPTBot", "Disallow: /", "", "User-agent: *", "Disallow: /wp-admin/"]
        self.assertTrue(fetch.robots_allow(lines, self.URL))
        self.assertFalse(fetch.robots_allow(lines, "https://sito.example/wp-admin/x"))

    def test_missing_robots(self):
        self.assertTrue(fetch.robots_allow([], self.URL))


class TestFilters(unittest.TestCase):
    def test_cases(self):
        c = lambda text: filters.classes(text, RULES)
        self.assertEqual(c("Interpello classe A-041 - assenza doc. Mario Rossi"), ["A041"])
        self.assertEqual(c("Interpello ITP classe di concorso B-016"), ["B016"])
        self.assertEqual(c("Interpello assistente tecnico area AR02"), ["AR02"])
        self.assertEqual(c("Avviso supplenza Informatica"), ["informatica, classe da verificare"])
        self.assertEqual(c("Interpello assistente tecnico area AR23"), ["AR23"])
        self.assertEqual(c("Interpello A40 elettronica e A-041"), ["A041", "A040"])
        self.assertEqual(c("Interpello classe di concorso A040-SCIENZE E TECNOLOGIE ELETTRICHE"), ["A040"])
        self.assertEqual(c("Interpello sostegno ADSS e lingua AB24"), ["ADSS", "AB24"])
        self.assertEqual(c("Interpello strumento AI55, tedesco AM2D, ITP BC02"), ["AI55", "AM2D", "BC02"])
        self.assertEqual(c("Interpello collaboratore scolastico"), ["classe non indicata"])
        self.assertEqual(c("Esito interpello A041"), [])
        self.assertEqual(c("Orario lezioni A041"), [])

    def test_empty_rules_keep_everything(self):
        self.assertTrue(filters.classes("qualsiasi cosa", {}))


class TestPageDate(unittest.TestCase):
    def test_formats(self):
        d = lambda html: (m := sources._DATE.search(html)) and m.group(1)
        self.assertEqual(d('<meta property="article:published_time" content="2026-11-20T08:58:39+00:00" />'), "2026-11-20")
        self.assertEqual(d('<meta name="DC.date" content="2026-05-21">'), "2026-05-21")  # tema "Design Scuole"
        self.assertEqual(d('{"datePublished": "2026-11-02T10:00"}'), "2026-11-02")
        self.assertEqual(d('<time class="x" datetime="2026-11-03">3 nov</time>'), "2026-11-03")
        self.assertIsNone(d("<p>Pubblicato: 21.05.2026</p>"))


class TestSourcePage(unittest.TestCase):
    def test_human_page_instead_of_feed(self):
        from watcher.main import _page
        self.assertEqual(_page("https://usp.example.it/category/interpelli/feed/"), "https://usp.example.it/category/interpelli/")
        self.assertEqual(_page("https://usp.example.it/index.php/docenti/interpelli?format=feed&type=rss"),
                         "https://usp.example.it/index.php/docenti/interpelli")
        self.assertEqual(_page("https://generale.portaleargo.it/albopretorio/api/public/atti/rss/SG12345"),
                         "https://www.portaleargo.it/albopretorio/online/#/?customerCode=SG12345")
        self.assertEqual(_page("https://nuvola.madisoft.it/feed/XX/rss/1"), "https://nuvola.madisoft.it/feed/XX/rss/1")


class TestRun(unittest.TestCase):
    """Cosa finisce sul sito: casi veri visti su una fonte html (link rotti, avvisi vecchi senza data nell'elenco)."""

    def test_only_dated_recent_items(self):
        import json, tempfile
        from datetime import date, timedelta
        from unittest import mock
        from watcher import main
        today, old = date.today().isoformat(), (date.today() - timedelta(days=30)).isoformat()
        site = "https://scuola.example.it/"
        items = [
            {"titolo": "Interpello A041", "url": site + "nuovo/", "data": None, "testo": ""},
            {"titolo": "Interpello A040", "url": site + "vecchio/", "data": None, "testo": ""},
            {"titolo": "Interpello BC02", "url": site + "troncato-…/", "data": None, "testo": ""},
            {"titolo": "Interpello A040", "url": site + "?p=6279&preview=true", "data": None, "testo": ""},
            {"titolo": "Interpello EEEE", "url": site + "rss/", "data": today, "testo": ""},
            {"titolo": "Orario lezioni", "url": site + "orario/", "data": today, "testo": ""},
        ]
        dates = {site + "nuovo/": today, site + "vecchio/": old}  # gli altri: pagina illeggibile o 404
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "interpelli.json"
            # stato precedente con un avviso salvato senza data dalla versione di prima: deve sparire
            out.write_text(json.dumps({"avvisi": [{"titolo": "Interpello AM56", "classi": ["AM56"], "url": site + "x/",
                                                   "data": None, "visto_il": today + "T08:00:00+00:00"}], "fonti": []}))
            yamls = {"filters.yaml": RULES, "sources.yaml": [{"name": "Scuola", "type": "html", "url": site, "province": "MS"}]}
            with mock.patch.object(main, "OUTPUT", out), mock.patch.object(main, "_yaml", yamls.get), \
                 mock.patch.object(sources, "read", return_value=items), \
                 mock.patch.object(sources, "page_date", side_effect=lambda url, render=None: dates.get(url)), \
                 mock.patch("builtins.print"):
                main.run()
            saved = json.loads(out.read_text(encoding="utf-8"))["avvisi"]
        self.assertEqual([(a["url"], a["classi"], a["data"]) for a in saved],
                         [(site + "nuovo/", ["A041"], today), (site + "rss/", ["EEEE"], today)])


if __name__ == "__main__":
    unittest.main()
