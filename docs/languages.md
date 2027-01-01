# Language packs

[Home](../README.md) · [Settings](configuration.md) · [Command line](cli.md)

Wispo offers **94 language, regional and writing-system options in 37 speech packs**. A pack can cover several choices. For example, downloading English also makes Russian and Ukrainian available. Select the language you want to dictate in, even when it shares a pack.

## Choose a language

During setup, choose a language and click **Continue**. To change it later, open **General → Language → Spoken language**, search by name and click **Download** if prompted.

You can also prepare packs from a terminal. These commands list the supported codes and download English, Hindi in Devanagari and Spanish. Codes are case-sensitive.

```bash
wispo-asr download --list
wispo-asr download en hi-Deva es
```

The download command leaves your selected language unchanged. The desktop app and [command-line tools](cli.md) share downloads under your account.

## Automatic detection

**Auto-detect** chooses one language for each hold of the shortcut. If you switch languages, release the shortcut and start a new dictation.

1. Install the speech packs and the TinyLID detector. For English and Spanish, run `wispo-asr download en es auto`. Running `download auto` alone gives the detector no new speech packs.
2. In **General → Language → Spoken language**, choose **Auto-detect**.
3. Check **English** and **Spanish**. Clear any other choices you don't plan to use. Shared packs can add extra languages to this list.

Live drafts may take longer to appear while TinyLID collects speech. For short phrases or a specific script, choose a fixed language. For example, the Hindi detection candidate is `hi`. Select `hi-Deva` directly for Devanagari. With every pack installed, Wispo lists 74 detection candidates because it groups most regional and script variants together.

## Storage and removal

Wispo downloads compressed files from [Telegram’s TinyASR repository](https://huggingface.co/TelegramMessenger/TinyASR) and extracts them into `~/.local/share/wispo-asr/models/tinyasr/` by default. The first English setup downloads about **34.4 MiB** including voice detection and automatic paragraphs.

Open **General → Language → Manage packs** to see installed sizes. To delete a pack, choose **Remove → Remove pack**. All options in that row become unavailable until you download the pack again.

If a pack is **In use**, select a language from another pack or clear all detection candidates that use it while keeping at least one other candidate selected. Turn off **Automatic paragraphs** before removing TinyPar. Wispo always protects the shared voice detector.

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
