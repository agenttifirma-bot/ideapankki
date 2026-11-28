import json
import unittest

from agentti import skeema, tulos

S = {"type": "object", "required": ["a"], "properties": {
    "a": {"type": "string", "maxLength": 5},
    "n": {"type": "integer"},
    "l": {"type": "array", "maxItems": 2, "items": {"type": "string"}},
    "e": {"type": "string", "enum": ["x", "y"]}}}


class SkeemaTesti(unittest.TestCase):
    def virhe(self, arvo):
        with self.assertRaises(skeema.SkeemaVirhe):
            skeema.tarkista(arvo, S)

    def test_kelvollinen(self):
        skeema.tarkista({"a": "abc", "n": 3, "l": ["q"], "e": "x"}, S)

    def test_puuttuva_pakollinen(self):
        self.virhe({})

    def test_ylimaarainen_kentta(self):
        self.virhe({"a": "x", "muu": 1})

    def test_vaara_tyyppi(self):
        self.virhe({"a": 5})
        self.virhe({"a": "x", "n": "3"})

    def test_bool_ei_ole_kokonaisluku(self):
        self.virhe({"a": "x", "n": True})

    def test_enum_pituus_ja_lista(self):
        self.virhe({"a": "x", "e": "z"})
        self.virhe({"a": "liianpitka"})
        self.virhe({"a": "x", "l": ["a", "b", "c"]})
        self.virhe({"a": "x", "l": [1]})

    def test_tuntematon_tyyppi_skeemassa(self):
        with self.assertRaises(skeema.SkeemaVirhe):
            skeema.tarkista(1, {"type": "foo"})


SIS = {"type": "object", "required": ["t"], "properties": {"t": {"type": "string"}}}


class TulosTesti(unittest.TestCase):
    def test_ok(self):
        t = tulos.lue(json.dumps({"tila": "ok", "sisalto": {"t": "hei"}}), SIS)
        self.assertEqual((t.tila, t.sisalto["t"]), ("ok", "hei"))

    def test_ei_tietoa_on_sallittu(self):
        t = tulos.lue(json.dumps({"tila": "ei_tietoa", "syy": "data puuttuu"}), SIS)
        self.assertEqual((t.tila, t.syy, t.sisalto), ("ei_tietoa", "data puuttuu", None))

    def test_ei_tietoa_vaatii_syyn(self):
        for v in ({"tila": "ei_tietoa"}, {"tila": "ei_tietoa", "syy": "  "}):
            with self.assertRaises(tulos.TulosVirhe) as e:
                tulos.lue(json.dumps(v), SIS)
            self.assertEqual(e.exception.koodi, "llm_skeema")

    def test_ok_vaatii_sisallon(self):
        with self.assertRaises(tulos.TulosVirhe):
            tulos.lue(json.dumps({"tila": "ok"}), SIS)

    def test_vaara_sisalto(self):
        with self.assertRaises(tulos.TulosVirhe) as e:
            tulos.lue(json.dumps({"tila": "ok", "sisalto": {"t": 1}}), SIS)
        self.assertEqual(e.exception.koodi, "llm_skeema")

    def test_ei_json(self):
        with self.assertRaises(tulos.TulosVirhe) as e:
            tulos.lue("Tassa on vastaus.", SIS)
        self.assertEqual(e.exception.koodi, "llm_vastaus_ei_json")

    def test_koodiaita_poistetaan(self):
        teksti = "```json\n" + json.dumps({"tila": "ok", "sisalto": {"t": "a"}}) + "\n```"
        self.assertEqual(tulos.lue(teksti, SIS).sisalto["t"], "a")

    def test_tuntematon_tila(self):
        with self.assertRaises(tulos.TulosVirhe):
            tulos.lue(json.dumps({"tila": "ehka", "sisalto": {"t": "a"}}), SIS)


OK_JSON = json.dumps({"tila": "ok", "sisalto": {"t": "a"}}, indent=2)


class TulosAitaTesti(unittest.TestCase):
    """LLM kirjoittaa usein selitysta JSON-aidan ymparille (ideapankki.service kaatui 22.11.2026)."""

    def t(self, teksti):
        return tulos.lue(teksti, SIS).sisalto["t"]

    def ei_json(self, teksti):
        with self.assertRaises(tulos.TulosVirhe) as e:
            tulos.lue(teksti, SIS)
        self.assertEqual(e.exception.koodi, "llm_vastaus_ei_json")
        self.assertEqual(str(e.exception), "llm_vastaus_ei_json")  # sisaltoa ei virheessa

    def test_pelkka_json(self):
        self.assertEqual(self.t(OK_JSON), "a")
        self.assertEqual(self.t("\n  " + OK_JSON + "\n"), "a")

    def test_selitys_ennen_aitaa(self):
        self.assertEqual(self.t("Tassa tiivistys:\n\n```json\n" + OK_JSON + "\n```"), "a")

    def test_selitys_aidan_jalkeen(self):
        self.assertEqual(self.t("```json\n" + OK_JSON + "\n```\n\nToivottavasti tasta on apua!"), "a")

    def test_selitys_molemmin_puolin_ja_aita_ilman_json_sanaa(self):
        self.assertEqual(self.t("Vastaus:\n```\n" + OK_JSON + "\n```\nLoppu."), "a")

    def test_aita_isolla_kirjoitettuna(self):
        self.assertEqual(self.t("```JSON\n" + OK_JSON + "```"), "a")

    def test_kaksi_aitaa_ensimmainen_voittaa(self):
        toinen = json.dumps({"tila": "ok", "sisalto": {"t": "b"}})
        self.assertEqual(self.t("A:\n```json\n" + OK_JSON + "\n```\nB:\n```json\n" + toinen + "\n```"), "a")

    def test_ilman_aitaa_ensimmainen_tasapainoinen_olio(self):
        teksti = 'Tulos on {"tila": "ok", "sisalto": {"t": "}{"}} ja muuta {"x": 1}'
        self.assertEqual(self.t(teksti), "}{")

    def test_aaltosulkeet_selityksessa_ennen_oliota(self):
        # PR #3:sta: ensimmainen { ei aina aloita JSON-oliota.
        self.assertEqual(self.t("Tassa arvio {ei json}:\n" + OK_JSON + "\nValmis."), "a")

    def test_aita_ilman_jsonia_ennen_oikeaa_oliota(self):
        self.assertEqual(self.t("Komento:\n```sh\nls\n```\nTulos:\n" + OK_JSON), "a")

    def test_poimittu_vaara_muoto_on_skeemavirhe(self):
        # PR #3:sta: tekstin seasta poimittu olio tarkistetaan skeemaa vasten kuten muutkin.
        with self.assertRaises(tulos.TulosVirhe) as e:
            tulos.lue('Arvio: {"tila": "ok", "sisalto": {"t": 1}}', SIS)
        self.assertEqual(e.exception.koodi, "llm_skeema")

    def test_katkennut_json_on_edelleen_virhe(self):
        self.ei_json(OK_JSON[:-6])

    def test_rikkinainen_json_aidassa(self):
        self.ei_json('Tassa:\n```json\n{"tila": "ok", "sisalto": {"t": "a"}\n```\nloppu')

    def test_rikkinainen_json_ilman_aitaa(self):
        self.ei_json('Selitys {"tila": "ok", "sisalto": {"t": "a"')

    def test_tyhja_ja_pelkka_aita(self):
        self.ei_json("")
        self.ei_json("```json\n```")

    def test_skeemavirhe_aidan_sisalla_pysyy_skeemavirheena(self):
        with self.assertRaises(tulos.TulosVirhe) as e:
            tulos.lue("Ok:\n```json\n" + json.dumps({"tila": "ok", "sisalto": {"t": 1}}) + "\n```", SIS)
        self.assertEqual(e.exception.koodi, "llm_skeema")


if __name__ == "__main__":
    unittest.main()
