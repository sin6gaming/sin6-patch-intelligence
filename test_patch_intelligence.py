import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch
import patch_intelligence as pi

NOW = datetime(2026, 12, 19, 18, tzinfo=timezone.utc)
BASE = "https://test.github.io/sin6-patch-intelligence/"
APP = 1623730

def xml(app, entries):
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    for n, title, days, extra in entries:
        node = ET.SubElement(channel, "item")
        values = {"title": title, "link": f"https://store.steampowered.com/news/app/{app}/view/{n}",
                  "pubDate": format_datetime(NOW-timedelta(days=days), usegmt=True),
                  "description": ""}
        values.update(extra)
        for k,v in values.items():
            ET.SubElement(node,k).text = v
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)

def fixture(app):
    return xml(app, [(1,"Patch Notes 1.2.3",1,{}),(2,"Hotfix 1.2.2",2,{}),
                     (3,"Winter Sale",0,{})])

def pergame(fn=fixture):
    return {a:pi.parse_source(a,fn(a),NOW)[0] for a in pi.GAMES}

class PatchFilter(unittest.TestCase):
    def test_eight_unique_games(self):
        self.assertEqual(len(pi.GAMES),8)
        self.assertEqual(pi.GAMES[4126040],"Aniimo")
        self.assertEqual(len({pi.source_url(a) for a in pi.GAMES}),8)
    def test_patch_notes(self):
        self.assertIsNotNone(pi.classify("Modern Warfare 4 Season 1 Reloaded Patch Notes"))
    def test_aniimo(self):
        self.assertIsNotNone(pi.classify("Patch Notes-v1.2.4192295"))
    def test_hotfix(self):
        self.assertIsNotNone(pi.classify("Changelog for Hotfix #9: v1.0.2.5"))
    def test_live_update(self):
        self.assertIsNotNone(pi.classify("Live Update 2.9.0"))
    def test_version_only(self):
        self.assertIsNotNone(pi.classify("Palworld v1.1.3"))
    def test_versioned_release(self):
        self.assertEqual(pi.classify("Palworld: Side by Side Is Out Now",
            "<p>Today we release Palworld v1.1, our first major update!</p>"),
            "Versioned game update")
    def test_reject_marketing_and_previews(self):
        for title in ["Store Update 2.10.0","Winter Sale","Free Weekend",
                      "Developer Update Livestream","Community Crunch 536",
                      "Patch Preview 2.0","Update Preview & Server Maintenance",
                      "Announcement: Update Notice", "Patch Notes Trailer", "Steam Awards",
                      "Roadmap and new major update", "New bundle is out now"]:
            with self.subTest(title=title):
                self.assertIsNone(pi.classify(title))
    def test_season_not_automatically_patch(self):
        self.assertIsNone(pi.classify("Season 16 Now Live!"))
    def test_script_body_not_evidence(self):
        self.assertIsNone(pi.classify("Is Out Now","<script>release v1.2 major update</script>"))
    def test_safe_title(self):
        t = pi.clean_title("Patch Notes @everyone <@123>\x01")
        self.assertNotIn("@",t)
        self.assertNotIn("<",t)
        self.assertEqual(t,pi.clean_title(t))

class Sources(unittest.TestCase):
    def test_unknown_app_rejected(self):
        with self.assertRaises(ValueError): pi.source_url(1)
    def test_url_normalization(self):
        self.assertEqual(pi.canonical_link(APP,
            f"https://store.steampowered.com/news/app/{APP}/view/123?l=english#x"),
            f"https://store.steampowered.com/news/app/{APP}/view/123")
    def test_url_allowlist(self):
        for u in ["http://store.steampowered.com/news/app/1623730/view/1",
                  "https://store.steampowered.com.evil.test/news/app/1623730/view/1",
                  "https://other.test/news/app/1623730/view/1",
                  "https://store.steampowered.com/news/app/1938090/view/1",
                  "https://store.steampowered.com@evil.test/news/app/1623730/view/1",
                  "https://store.steampowered.com:443/news/app/1623730/view/1"]:
            with self.subTest(u=u): self.assertIsNone(pi.canonical_link(APP,u))
    def test_external_ignored(self):
        data = xml(APP,[(1,"Patch Notes",1,{}),(2,"Patch Notes",1,{"link":"https://evil.test/"})])
        entries, info = pi.parse_source(APP,data,NOW)
        self.assertEqual(len(entries),1)
        self.assertEqual(info["excluded_untrusted"],1)
    def test_external_only_fails(self):
        with self.assertRaises(ValueError):
            pi.parse_source(APP,xml(APP,[(1,"Patch Notes",0,{"link":"https://evil.test/"})]),NOW)
    def test_bad_xml_fails(self):
        with self.assertRaises(ET.ParseError): pi.parse_source(APP,b"<rss>",NOW)
    def test_dtd_fails(self):
        with self.assertRaises(ValueError): pi.parse_source(APP,b'<!DOCTYPE rss [<!ENTITY a "a">]><rss/>',NOW)
    def test_utf16_fails(self):
        with self.assertRaises(ValueError): pi.parse_source(APP,"<rss/>".encode("utf-16"),NOW)
    def test_empty_fails(self):
        with self.assertRaises(ValueError): pi.parse_source(APP,xml(APP,[]),NOW)
    def test_oversize_fails(self):
        with self.assertRaises(ValueError): pi.parse_source(APP,b"a"*(pi.MAX_BYTES+1),NOW)
    def test_bad_date_fails(self):
        data = xml(APP,[(1,"Patch Notes",1,{"pubDate":"not a date"}),(2,"Hotfix",1,{})])
        with self.assertRaises(ValueError): pi.parse_source(APP,data,NOW)
    def test_future_date_fails(self):
        with self.assertRaises(ValueError): pi.parse_source(APP,xml(APP,[(1,"Hotfix",-3,{})]),NOW)

class Ledger(unittest.TestCase):
    def test_bootstrap_limits(self):
        result,counts = pi.merge(pi.new_state(),pergame(),NOW)
        self.assertEqual(len(result["items"]),8)
        self.assertEqual(len(result["seen_ids"]),16)
        self.assertTrue(all(x["bootstrap_skipped"]==1 for x in counts.values()))
    def test_old_bootstrap_skipped(self):
        d = pergame(lambda a:xml(a,[(1,"Hotfix",31,{})]))
        state,_ = pi.merge(pi.new_state(),d,NOW)
        self.assertEqual(len(state["items"]),0)
        self.assertEqual(len(state["seen_ids"]),8)
    def test_repeat_no_duplicate(self):
        state,_ = pi.merge(pi.new_state(),pergame(),NOW)
        next_state,counts = pi.merge(state,pergame(),NOW)
        self.assertEqual(state,next_state)
        self.assertEqual(sum(n["new"] for n in counts.values()),0)
    def test_same_day_title_dup(self):
        d = pergame(lambda a:xml(a,[(1,"Patch Notes",1,{}),(2,"patch notes",1,{})]))
        state,_ = pi.merge(pi.new_state(),d,NOW)
        self.assertEqual(len(state["items"]),8)
        self.assertEqual(len(state["seen_ids"]),16)
        self.assertEqual(len(state["seen_fingerprints"]),8)
    def test_distinct_games_same_title(self):
        state,_ = pi.merge(pi.new_state(),pergame(),NOW)
        self.assertEqual(len({i["fingerprint"] for i in state["items"]}),8)
    def test_new_patch_retained(self):
        state,_ = pi.merge(pi.new_state(),pergame(),NOW)
        d=pergame(lambda a:xml(a,[(4,"Hotfix 1.2.4",0,{})]))
        after,_=pi.merge(state,d,NOW)
        self.assertEqual(len(after["items"]),16)
    def test_history_survives_feed_rolloff(self):
        state,_=pi.merge(pi.new_state(),pergame(),NOW)
        empty_match=pergame(lambda a:xml(a,[(5,"Sale",0,{})]))
        after,_=pi.merge(state,empty_match,NOW)
        self.assertEqual(state,after)
    def test_missing_game_stops(self):
        with self.assertRaises(ValueError): pi.merge(pi.new_state(),{},NOW)
    def test_invalid_state_stops(self):
        s=pi.new_state()
        s["schema"]=99
        with self.assertRaises(ValueError): pi.validate_state(s)
    def test_evicted_item_never_reposts(self):
        s,_=pi.merge(pi.new_state(),pergame(),NOW)
        for n in range(20,32):
            d=pergame(lambda a:xml(a,[(n,f"Patch Notes {n}",0,{})]))
            s,_=pi.merge(s,d,NOW)
        self.assertEqual(len(s["items"]),pi.RSS_LIMIT)
        next_state,counts=pi.merge(s,pergame(),NOW)
        self.assertEqual(s,next_state)
        self.assertEqual(sum(c["new"] for c in counts.values()),0)

class EndToEnd(unittest.TestCase):
    def test_rss_valid_stable_and_safe(self):
        state,_=pi.merge(pi.new_state(),pergame(),NOW)
        rss=pi.rss_bytes(state,BASE)
        self.assertEqual(rss,pi.rss_bytes(state,BASE))
        root=ET.fromstring(rss)
        items=root.findall("./channel/item")
        self.assertEqual(len(items),8)
        self.assertEqual(len({i.findtext("guid") for i in items}),8)
        self.assertTrue(all(i.findtext("link")==i.findtext("guid") for i in items))
        self.assertIn(b"patch-notes.xml",rss)
        self.assertNotIn(b"<iframe",rss)
    def test_blank_rss_still_valid(self):
        root=ET.fromstring(pi.rss_bytes(pi.new_state(),BASE))
        self.assertEqual(root.findall("./channel/item"),[])
    def test_bad_base_url(self):
        with self.assertRaises(ValueError): pi.rss_bytes(pi.new_state(),"http://test.example")
    def test_complete_refresh_then_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); state=root/"state.json"; out=root/"site"
            report=pi.generate(state,out,BASE,fixture,NOW)
            self.assertEqual(report["sources_ok"],8)
            self.assertEqual(report["retained"],8)
            before=(out/"patch-notes.xml").read_bytes()
            after=pi.generate(state,out,BASE,fixture,NOW)
            self.assertEqual(sum(x["new"] for x in after["games"]),0)
            self.assertEqual(before,(out/"patch-notes.xml").read_bytes())
            self.assertEqual(set(p.name for p in out.iterdir()),{"index.html","patch-notes.xml","status.json"})
    def test_source_failure_preserves_prior_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); state=root/"state.json"; out=root/"site"
            pi.generate(state,out,BASE,fixture,NOW)
            snapshot={p:p.read_bytes() for p in [state,*out.iterdir()]}
            def fail(a):
                if a==APP: raise TimeoutError("offline")
                return fixture(a)
            with self.assertRaises(RuntimeError): pi.generate(state,out,BASE,fail,NOW)
            self.assertEqual(snapshot,{p:p.read_bytes() for p in snapshot})
    def test_first_run_failure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); state=root/"state.json"; out=root/"site"
            with self.assertRaises(RuntimeError): pi.generate(state,out,BASE,lambda a:b"bad",NOW)
            self.assertFalse(state.exists())
            self.assertFalse(out.exists())
    def test_corrupted_state_no_fetch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); state=root/"state.json"; state.write_text('{"schema":99}')
            with patch.object(pi,"parse_source") as parser:
                with self.assertRaises(ValueError): pi.generate(state,root/"site",BASE,fixture,NOW)
                parser.assert_not_called()

if __name__ == "__main__":
    unittest.main()
