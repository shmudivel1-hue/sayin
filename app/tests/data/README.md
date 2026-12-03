# Test audio

Eight short clips (49 s, 16 kHz, 16-bit PCM mono) used by the integration and end-to-end tests.
Reference texts, groups (`ru`, `en`, `mixed`) and checksums are in `clips.json`.

## Source and licence

All clips come from **FLEURS** — Conneau, A., Ma, M., Khanuja, S., Zhang, Y., Axelrod, V., Dalmia, S.,
Riesa, J., Rivera, C., Bapna, A. (2022). *FLEURS: Few-shot Learning Evaluation of Universal Representations
of Speech*. Google. Dataset: https://huggingface.co/datasets/google/fleurs (dev split of `ru_ru` and `en_us`).

Licence: **Creative Commons Attribution 4.0 International (CC BY 4.0)**,
https://creativecommons.org/licenses/by/4.0/

Changes made: converted from 32-bit float WAV to 16-bit PCM WAV and renamed. The audio content is unchanged.

| File | FLEURS file | Text |
|---|---|---|
| ru_wifi.wav | ru_ru dev 10042203520901241191.wav | Он сказал, что создал дверной звонок, работающий от WiFi. |
| ru_coaster.wav | ru_ru dev 15148266892267581241.wav | Большинство районов обслуживается небольшими японскими автобусами Coaster, удобными и надежными. |
| ru_aristarkh.wav | ru_ru dev 10121434821159649865.wav | Тысячи лет назад человек по имени Аристарх сказал, что Солнечная система вращается вокруг Солнца. |
| ru_season.wav | ru_ru dev 10221250944584729444.wav | О первых случаях заболевания в этом сезоне было сообщено в июле. |
| en_satellite.wav | en_us dev 10010138729160973689.wav | When you call someone who is thousands of miles away, you are using a satellite. |
| en_moldova.wav | en_us dev 10146705666908229607.wav | The major religion in Moldova is Orthodox Christian. |
| en_islands.wav | en_us dev 10238777279729691182.wav | The East African Islands are in the Indian Ocean off the eastern coast of Africa. |
| en_festivals.wav | en_us dev 10280794863324544626.wav | Some festivals have special camping areas for families with young children. |

The "mixed" set is `ru_wifi.wav` and `ru_coaster.wav` (Russian sentences with an English word). The streaming test
also joins a Russian and an English clip with a one-second pause at run time (no extra files).
