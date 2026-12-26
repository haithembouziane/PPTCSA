# Datasets for Algerian Darija STT

Checked on 2026-12-17. Sizes and licenses are as stated on each dataset page; re-check the license before
publishing a model trained on them.

## Usable now (open access)

| Dataset | Size | Algerian? | License | Notes |
|---|---|---|---|---|
| [oddadmix/arabic-audio-collection-algerian-kahwa-postcast](https://huggingface.co/datasets/oddadmix/arabic-audio-collection-algerian-kahwa-postcast) | 23,264 clips, ~110 h | Yes | "other" (YouTube channel keeps rights) | One speaker, conversational. Mixed styles: French mostly in Arabic letters (أوبسيون, باسكو) but sometimes Latin ("mais surtout"); some transcripts fully diacritized. Tags like `<laugh>`. AI-assisted transcripts. **Default training set in the notebook.** |
| [oddadmix/arabic-audio-collection-algerian-loubna-stories](https://huggingface.co/datasets/oddadmix/arabic-audio-collection-algerian-loubna-stories) | 48,590 clips, ~237 h | Yes | "other" | One speaker, storytelling. Some transcripts are empty. |
| [oddadmix/arabic-audio-collection-algerian-rawi](https://huggingface.co/datasets/oddadmix/arabic-audio-collection-algerian-rawi) | 5,296 clips, ~51 h | Yes | "other" | One speaker, folk tales. Fully diacritized transcripts. |
| [oddadmix/lahgtna-v3-small-augmented](https://huggingface.co/datasets/oddadmix/lahgtna-v3-small-augmented) | 210,600 rows, 117 GB | Mixed: filter `language == "dz"` | Not stated | Each clip appears in several noise/speed variants: split by `source_index`, not by row. |
| [CAFE](https://www.zenodo.org/records/16964503) (Zenodo) | ~2.6 h manually transcribed (+ ~35 h pseudo-labelled in v1.0.0) | Yes, 100+ speakers | CC BY 4.0 | Spontaneous conversations with French/English code-switching. Best open source for *varied speakers*. |
| [UBC-NLP/Casablanca](https://huggingface.co/datasets/UBC-NLP/Casablanca), config `Algeria` | 844 validation + 843 test clips | Yes | CC BY-NC-ND 4.0 | No train split. French words mostly in Arabic letters, some in Latin. **Evaluation set in the notebook.** |
| [ayoubkirouane/darija-stt-mix](https://huggingface.co/datasets/ayoubkirouane/darija-stt-mix) | 13,178 clips | Algerian + Moroccan, no column to filter | Not stated | Use with care: Moroccan speech would be mixed in. |

## Gated or paid

| Dataset | Size | Access | Notes |
|---|---|---|---|
| [hananeek2/STT-algerian-dialect](https://huggingface.co/datasets/hananeek2/STT-algerian-dialect) | 2,370 clips, ~5.6 h | Click-through, CC BY 4.0 | TV shows, YouTube, series. Many speakers. Worth requesting. |
| [hananeek2/algerian-STT-dialect](https://huggingface.co/datasets/hananeek2/algerian-STT-dialect) | 7,498 clips, ~9.7 h | Paid license | Same sources as above. |
| [Natiq-Studio/Algeria-TTS-dataset](https://huggingface.co/datasets/Natiq-Studio/Algeria-TTS-dataset) | 101,034 clips, ~303 h | Manual review; academic use possible | Largest Algerian corpus. French in Latin script. 24 kHz. Worth an academic request. |

## Not useful for us

- [BrunoHays/darija-speech-to-text](https://huggingface.co/datasets/BrunoHays/darija-speech-to-text): mostly Moroccan.
- Common Voice: no Algerian Arabic set found.

## Things to keep consistent

- **Script:** the samples we checked from Kahwa and Casablanca write Darija *and most French words* in
  Arabic letters, with occasional Latin. Natiq's card shows French in Latin letters ("le prof"). Rawi is
  diacritized. Pick one convention and convert or skip the sources that differ: mixed styles confuse
  training and make WER meaningless.
- **Speakers:** the oddadmix sets have one speaker each. Mix in multi-speaker data (CAFE, hananeek2) or the
  model will overfit to one voice.
- **Test data never in training:** keep Casablanca test and our own recordings for evaluation only.
