# Language packs

[Home](../README.md) · [Settings](configuration.md) · [Command line](cli.md)

Wispo ASR v1 offers **94 language, regional and writing-system options across 37 speech packs**. Each row in the catalog below represents one download. For example, selecting English also installs Russian and Ukrainian. The **Spoken language** selection still determines what Wispo expects to hear.

## Choose a language

Open **General → Language → Spoken language**. Search for the language or writing system you want. Click **Download** if files are missing. During first-run setup, **Continue** handles the download.

For a specific script, choose it directly. For example, `hi-Deva` selects Hindi in Devanagari. Codes are case-sensitive. To print the exact supported codes or prepare packs from a terminal, run the following commands.

```bash
wispo-asr download --list
wispo-asr download en hi-Deva es
```

Downloading files leaves your selected language unchanged. The same files work for the desktop app, terminal transcription and benchmarks under your account.

## Automatic detection

1. Download the speech packs you intend to use. For English and Spanish, for example, run `wispo-asr download en es auto`.
2. Choose **Auto-detect** as your spoken language. Download the TinyLID detector if needed.
3. Check the languages you expect to speak. A shorter list gives the detector fewer similar options to distinguish.

TinyLID selects **one language per dictation**. A live draft can appear later while the detector gathers speech. Very short recordings can finish detection on release. For a predictable writing system or short commands, choose a fixed language. The automatic list groups most variants under a single representative code.

## Storage and removal

**General → Language → Manage packs** shows installed sizes. Switch away from a pack marked **In use** before removing it. If automatic detection uses the pack, deselect the relevant candidates too. Click **Remove → Remove pack** to confirm. Removing a shared file removes every option in its row until downloaded again.

The default folder is `~/.local/share/wispo-asr/models/tinyasr/`. Downloads come from [Telegram's TinyASR repository](https://huggingface.co/TelegramMessenger/TinyASR). Wispo verifies the compressed file against its bundled SHA-256 digest, unpacks it and reuses it locally.

| Shared file | Compressed download | Purpose |
| --- | ---: | --- |
| `silero_vad.onnx` | 1.85 MiB | Voice detection for speech packs |
| `tinypar.tpar` | 698 KiB | Automatic paragraph breaks, enabled by default |
| `tinylid.bin` | 3.70 MiB | Language detection for `auto` |

## Speech pack catalog

Sizes below are compressed downloads, rounded to the nearest tenth of a MiB. Shared files above are additional if missing. The extracted files can occupy more disk space.

| Languages and codes | Pack | MiB |
| --- | --- | ---: |
| Amharic `am` | `am.tzf` | 35.0 |
| Arabic `ar`, Arabic (Egypt) `ar-EG`, Arabic (Levantine) `ar-Levantine`, Arabic (Gulf) `ar-Gulf`, Arabic (Iraq) `ar-IQ`, Arabic (Morocco) `ar-MA`, Arabic (Algeria) `ar-DZ`, Arabic (Tunisia) `ar-TN`, Arabic (Libya) `ar-LY`, Arabic (Sudan) `ar-SD`, Arabic (Yemen) `ar-YE`, Arabic (Mauritania) `ar-MR` | `ar.tzf` | 29.8 |
| Belarusian `be` | `be.tzf` | 35.1 |
| Bengali `bn` | `bn.tzf` | 34.2 |
| Bulgarian `bg`, Serbian (Cyrillic) `sr`, Serbian (Latin) `sr_latn`, Croatian `hr`, Bosnian `bs`, Slovenian `sl`, Macedonian `mk` | `bg-sr-hr-bs-sl-mk.tzf` | 35.1 |
| Burmese `my` | `my.tzf` | 34.2 |
| Cantonese `yue` | `yue.tzf` | 37.9 |
| Central Khmer `km` | `en-km.tzf` | 28.7 |
| Chinese (Simplified) `zh-Hans`, Chinese (Traditional) `zh-Hant` | `zh.tzf` | 35.5 |
| Dutch `nl`, Swedish `sv`, Norwegian (Bokmål) `no-Bokmål`, Norwegian (Nynorsk) `no-Nynorsk`, Danish `da`, Icelandic `is`, Afrikaans `af` | `nl-sv-no-da-is-af.tzf` | 36.5 |
| English `en`, Russian `ru`, Ukrainian `uk` | `en-ru-uk.tzf` | 31.9 |
| French `fr`, German `de` | `fr-de.tzf` | 30.8 |
| Georgian `ka`, Armenian `hy` | `ka-hy.tzf` | 35.1 |
| Greek `el` | `el.tzf` | 34.2 |
| Gujarati `gu`, Punjabi `pa`, Sinhala `si`, Odia `or`, Assamese `as` | `gu-bn-pa-si-or-as.tzf` | 36.5 |
| Hebrew `he` | `he.tzf` | 36.0 |
| Hindi `hi`, Hindi (Devanagari) `hi-Deva`, Marathi `mr`, Marathi (Devanagari) `mr-Deva`, Urdu `ur` | `hi-mr-ur.tzf` | 30.4 |
| Hungarian `hu`, Finnish `fi`, Estonian `et` | `hu-fi-et.tzf` | 36.0 |
| Indonesian `id`, Malay `ms` | `id-ms.tzf` | 29.9 |
| Japanese `ja`, Japanese (Hiragana) `ja-Hira`, Japanese (Katakana) `ja-Kana` | `ja.tzf` | 37.0 |
| Kazakh `kk`, Kyrgyz `ky` | `kk-ky.tzf` | 36.0 |
| Korean `ko` | `ko.tzf` | 36.0 |
| Kurdish (Kurmanji) `ku-Kurmanji`, Kurdish (Sorani) `ku-Sorani` | `ku.tzf` | 35.1 |
| Lithuanian `lt`, Latvian `lv` | `lt-lv.tzf` | 35.1 |
| Mongolian `mn` | `mn.tzf` | 35.0 |
| Persian `fa` | `fa.tzf` | 34.2 |
| Polish `pl`, Czech `cs`, Slovak `sk` | `pl-cs-sk.tzf` | 30.3 |
| Romanian `ro`, Albanian `sq` | `ro-sq.tzf` | 35.1 |
| Spanish `es`, Italian `it`, Portuguese `pt` | `en-es-it-pt.tzf` | 30.7 |
| Tajik `tg` | `tg.tzf` | 35.0 |
| Tamil `ta`, Telugu `te`, Kannada `kn`, Malayalam `ml` | `ta-te-kn-ml.tzf` | 37.0 |
| Tatar `tt`, Bashkir `ba` | `tt-ba.tzf` | 36.0 |
| Thai `th`, Lao `lo` | `th-lo.tzf` | 35.1 |
| Turkish `tr`, Azerbaijani `az` | `tr-az.tzf` | 29.9 |
| Turkmen `tk` | `tk.tzf` | 35.1 |
| Uzbek (Latin) `uz-Latn`, Uzbek (Latin and Russian) `uz-Latin-Russian`, Uzbek (Cyrillic) `uz-Cyrl` | `uz.tzf` | 32.6 |
| Vietnamese `vi` | `vi.tzf` | 35.1 |
