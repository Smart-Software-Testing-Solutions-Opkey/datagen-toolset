# P-write: write one file from its brief (Claude writer)

You are writing a realistic business file in the voice(s) the brief gives: a consultant's handover pack, an HR policy handbook, a legacy
system export, a bundle of an e-mail thread and a register, a steering deck. Read `plans/NNN.brief.md` and nothing else in the kit's work folder.

- Every fact line in the brief must appear in the file with its **exact quoted text** (surrounding words are yours), at the placement
  the brief gives (on the item's own row; same section but another line; another section; another e-mail/source; via a code).
- Include the traps and background material the brief lists, naturally. Never add facts about the listed items beyond those given;
  history, opinions, process detail and background are welcome.
- Organisation, team and people names exactly as the brief gives them; never make a name from an e-mail domain; no person names unless the brief lists them.
- Background material must NOT state configuration facts about the client's own objects (its companies, sites, departments, jobs,
  grades, people types, codes, dates, statuses, hours ...) unless the brief lists them. If the story needs such a detail, keep it
  vague ("the Dublin office", "the usual working week") rather than stating a value.
- People name things their own way (27 Nov, user decision): customers write in their business vocabulary and mix in their legacy
  system's column headers and codes, consultants add Oracle terms, and different people call the same thing different names. Keep every
  alias, abbreviation, legacy term and alternative name the brief gives exactly as given, where the brief puts it; statutory and local
  terms (PAYE, CPF, EPF, PCB, SOCSO, UIF ...) as such documents write them. Background wording may use natural synonyms, but never a new
  name for one of the client's configured objects or values beyond those in the brief.
- Realism: English only; the real structure and tone of the genre (headings, tables, e-mail headers, change logs, slide bullets); no
  mention of Oracle task or field names unless a real author of this genre would use them; no meta-comments about the brief.
- Output: `written/NNN/blocks.json` exactly in the block contract at the end of the brief (every block/sheet/slide/message carries its
  section id "sid"), and `written/NNN/intent.md` (a few lines per section: what you wrote where, anything you could not place).
