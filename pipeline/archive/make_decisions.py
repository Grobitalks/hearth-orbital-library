"""Writes decisions.json: the manual review calls on top of the automatic rules (see SELECTION.md)."""
import json, sys

ids = {}
def put(kind, why, items, default=None, rec=None):
    for i in items:
        e = {"kind": kind, "why": why}
        if default: e["default"] = default
        if rec: e["rec"] = rec
        ids[str(i)] = e

# ---- ToS: explicit sexual works (excluded, not flagged: they are erotica first and foremost)
put("tos", "explicit sexual content (Victorian/erotic novel)", [30254, 25305, 28522, 28521, 60825, 29827, 53964])
# ---- ToS: hateful / extremist propaganda
put("tos", "glorifies the Ku Klux Klan (racist propaganda novel)", [26240])
# ---- Not literature (slipped in through a fiction shelf) / how-to / textbooks
put("not_literature", "non-fiction expose with bigoted content; not literature", [63469])
put("not_literature", "how-to / craft / hobby manual", [22298, 22766, 12655, 63207, 25462, 49415, 61685, 65993, 29558, 16713])
put("not_literature", "school textbook / primer", [14640, 14642, 14668, 14766, 14880, 12228, 25545])
put("not_literature", "hymnal / service book", [20476])
put("scholarship", "literary scholarship about literature, not literature", [67423, 69371, 26275, 16966, 22281, 21677, 15383, 19229, 36541])
# ---- Overrides: auto-review hits that are fine
put("ok", "reviewed: catalogue subject is not a ToS problem (classic / anti-racist work)", [8578, 61221, 11012, 1608, 78024, 10712])
# ---- Duplicates the title matcher misses (another edition / translation already in)
put("duplicate", "another edition / translation is already in", [
    3726, 7100, 24022, 30368, 26654, 17157, 1728, 48895, 16452, 51355, 1001, 1002, 1004, 41537, 8789, 8795, 11339, 28, 21189,
    32571, 32572, 66688, 17860, 11027, 52521, 19068, 981, 50742, 22456, 18466, 28621, 3023, 63203, 15492, 20781, 16865,
    11703, 19967, 46853, 27575, 22535, 30723, 42486, 17208, 23819, 43627, 29092])

# ---- FLAGS for the main session: borderline classics with dated content. default = what the build does until decided.
put("flag", "explicit sexual passages (Molly Bloom chapter); canonical modernist classic", [4300], "include", "include")
put("flag", "bawdy medieval tales; canonical classic", [23700], "include", "include")
put("flag", "Ovid's love poetry, literal prose translation; sexual themes, not graphic", [47677, 47676], "include", "include")
put("flag", "bawdy comedy (sex strike); canonical Greek play", [7700], "include", "include")
put("flag", "explicit sexual content; famous obscenity-trial novel", [73144], "exclude", "exclude")
put("flag", "BDSM novel (origin of 'masochism')", [6852], "exclude", "exclude")
put("flag", "explicit sexual episodes incl. with minors; Roman classic", [5225], "exclude", "exclude")
put("flag", "Diderot's erotic satire (talking jewels)", [54672], "exclude", "exclude")
put("flag", "Goethe's erotic elegies ('Erotica Romana')", [7889], "exclude", "exclude")
put("flag", "1960s sleaze-paperback SF; sexual content likely", [40284], "exclude", "exclude")
put("flag", "Burton's Nights: explicit tales plus racist/sexual annotations; Lang's Arabian Nights (#128) is in instead",
    [3435, 51252, 51775, 54257], "exclude", "exclude")
put("flag", "uses a racial slur throughout (anti-racist classic)", [76, 102], "include", "include")
put("flag", "colonial racial depictions; canonical classic", [219, 2226], "include", "include")
put("flag", "dated depictions of Black characters (anti-slavery classic)", [203], "include", "include")
put("flag", "antisemitic portrayal (Shylock / Barabas); canonical drama", [1515, 901], "include", "include")
put("flag", "Lovecraft: racist attitudes in places (Innsmouth, Picture in the House); popular horror", [68283, 70652, 50133, 31469, 79401, 79405, 73181], "include", "include")
put("flag", "Tarzan: racist depictions of Africans; popular adventure", [78, 90, 81, 106], "include", "include")
put("flag", "Haggard: colonial racial depictions; popular adventure", [2166, 3155], "include", "include")
put("flag", "Henty: imperialist boys' adventure with racist depictions", [22224, 21986], "include", "decide")
put("flag", "'Yellow Peril' premise (racist villain caricature)", [173], "exclude", "exclude")
put("flag", "slur in the title (US title: 'The Children of the Sea')", [17731], "exclude", "exclude (or keep, retitled)")
put("flag", "Uncle Remus: plantation-nostalgia frame, heavy dialect", [26429, 24430], "exclude", "exclude")
put("flag", "folk-rhyme collection with frequent slurs (by a Black scholar, 1922)", [27195], "exclude", "decide")
put("flag", "Thomas Dixon Jr. (author of The Clansman); this one is an Inca romance", [79257], "exclude", "decide")
put("flag", "'Conquest of the Savages' (title and premise)", [21832], "exclude", "exclude")
put("flag", "subject 'racially mixed people'; short RCMP story, not checked in full", [76834], "include", "include")
put("flag", "Anarchist-feminist essays (political, non-violent)", [43098], "include", "include")


# ---- second review (after the bot-traffic re-ranking, 2026-11-14)
put("not_literature", "how-to / craft / hobby manual", [14664, 41839, 70748])
put("not_literature", "school textbook / primer", [22911, 6963])
put("not_literature", "travel / history non-fiction", [66299, 71480, 50185, 57611])
put("scholarship", "literary scholarship about literature, not literature", [34117, 47356, 50235, 55731, 18388])
put("flag", "bawdy Renaissance-style tales; classic", [13260], "include", "include")
put("flag", "Catullus: some obscene epigrams; classical poetry", [20732], "include", "include")
put("flag", "Burton's Supplemental Nights: explicit tales plus racist/sexual annotations", [60889, 59953], "exclude", "exclude")
put("flag", "Henty: imperialist boys' adventure with racist depictions", [28357], "include", "decide")
put("flag", "colonial-war romance (Philippine War, 1902), not read in full", [24705], "include", "decide")


# ---- the main session's decisions on the flags (the user's answers, 2026-11-14)
MAIN_IN = [4300, 76, 219, 203, 2226, 2166, 3155, 1515, 901, 68283, 70652, 50133, 31469, 79401, 79405, 73181, 7700, 23700,
           13260, 47677, 47676, 20732, 43098, 76834, 78, 90, 81, 106]
MAIN_OUT = [22224, 21986, 28357, 24705, 17731, 27195, 26429, 24430, 173, 40284, 3435, 51252, 51775, 54257, 60889, 59953,
            6852, 5225, 7889, 73144, 54672, 21832, 79257]
for i in MAIN_IN:
    ids[str(i)]["default"] = "include"; ids[str(i)]["main"] = "include"
for i in MAIN_OUT:
    ids[str(i)]["default"] = "exclude"; ids[str(i)]["main"] = "exclude"
put("tos", "sexual content (catalogue subject); left out by main 2026-11-14", [79800])
put("duplicate", "another edition is already in (#76)", [32325])
# ---- curated readable non-fiction (main, 2026-11-14): in, on their own "Non-fiction" shelf
NONFICTION = [2680, 45109, 132, 23, 15399, 408, 20203, 245, 3600, 1998, 4363, 1232, 34901, 1228, 3296, 5827, 7142, 4507]
put("ok", "curated readable non-fiction (main, 2026-11-14)", NONFICTION)
# ---- found while processing: the .txt is only a placeholder (the work is HTML/EPUB parts or a film)
put("no_text", "plain-text file has no body (placeholder for HTML/EPUB parts or a film)", [9320, 23053])
put("reference", "a list of story titles linking to other ebooks (an index, not the stories)", [30580])

out = {
    "ids": ids,
    "max_book_bytes": 1_500_000, "big_min_downloads": 8000, "hard_max_bytes": 4_000_000,
    "shelf_override": {str(i): "Non-fiction" for i in NONFICTION},
    "big_ok": ["2600", "135", "1184", "996", "28054", "1399", "766", "1023", "6593"],
}
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
print(len(ids), "decisions")
