# Translation policy

> Language of this page: **en** (authoritative). 中文版：`docs/TRANSLATION-POLICY.zh-CN.md`。

## The rule

English is the authoritative version. Every other language is derived. No
translation can change what the protocol does, what a verdict means, or what a
field is called. When a translation and the English text appear to disagree, the
English text wins and the disagreement is a defect in the translation — filed,
not argued.

This is not a claim that English is better. It is the only arrangement that lets
two readers in two languages reach the same byte string.

## What each page declares

`governance/i18n/pages.json` records, for every page that ships, three things:

- `lang` — `en` or `zh-CN`;
- `nature` — `authoritative`, `translation`, `summary` or `index`;
- `source` — for anything that is not authoritative, the English page it derives from.

The gate (`tools/access_gate.py`) checks that every declared page exists, that a
non-authoritative page names a source that exists, and that a page declared a
**translation** carries at least 80% of the English page's headings. A page
declared a **summary** — the honest label for most of our Chinese pages — is not
measured for coverage, because it never claimed to be complete.

That distinction exists to stop the common failure: calling a two-page summary a
translation, and letting a reader believe the normative text is available in
their language when it is not.

## Version sync

Translations are pinned to an English release, not to "the latest". A page that
was written against v0.5.7 stays useful at v0.5.8 only if someone says which
sentences changed. The rule:

1. A translation states the English release it was written against.
2. When the English page changes in a way that a reader would act on, the
   translation is either updated in the same change or marked `summary` and the
   affected section says so.
3. Two releases behind with no maintainer: the page is demoted to `index` —
   a pointer to English, with no protocol content of its own.

We have not run step 3 on anything yet; nothing here has been two releases
behind. That is a statement about our age, not our discipline.

## Ambiguity reports

An ambiguity is not a mistranslation. A mistranslation is fixed by editing. An
ambiguity means two careful readers would implement two different things, and it
needs the English text to be sharpened.

File one with the *Translation ambiguity* issue template. It asks for the
sentence, both readings, what the English says, and whether the readings change
behaviour. Open items are mirrored into `governance/i18n/ambiguities.json` so a
reader with no GitHub account can see them; that file is empty today, and an
empty file is a fact about how many people have read the translations, not a
claim that they are clear.

## Glossary

`docs/GLOSSARY.md` fixes the terms that may not drift. A translator keeps the
English spelling of a term in code, field names and error messages, and
translates only the prose. Two Chinese words for one concept is how two
implementations stop agreeing.

## What this policy cannot do

It cannot make a translation correct, and it cannot detect a translation that
reads perfectly and means something else. The only mechanism that catches that
is a reader who notices — which is why the ambiguity channel is the load-bearing
part of this page, and why it currently has no external users.