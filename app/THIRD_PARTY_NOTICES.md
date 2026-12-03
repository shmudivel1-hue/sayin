# Сказал — сторонние компоненты и их лицензии

Сама программа «Сказал» — лицензия MIT (файл `LICENSE.txt` в папке установки).
«Сказал» распространяется вместе с перечисленными ниже компонентами. Полные тексты лицензий лежат в папке
установки: `_internal\licenses\` (копии файлов LICENSE из самих пакетов) и в этом файле — для тех, у кого
отдельного файла нет. Ни один компонент не распространяется под GPL или LGPL без исключения для runtime.

## Модели распознавания речи (папка `models\`)

- **GigaAM v4 ru-en с пунктуацией** (`sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28`) — MIT.
  Copyright (c) 2026 Giga (SberDevices, https://github.com/salute-developers/GigaAM). Текст лицензии —
  `models\sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28\LICENSE`. Перевод в ONNX — проект sherpa-onnx.
- **Silero VAD** (`silero_vad.onnx`) — MIT. Copyright (c) 2020-present Silero Team. https://github.com/snakers4/silero-vad
- **NVIDIA NeMo FastConformer transducer (be, de, en, es, fr, hr, it, pl, ru, uk)**, int8, лёгкая модель для слабых
  процессоров (`sherpa-onnx-nemo-fast-conformer-transducer-be-de-en-es-fr-hr-it-pl-ru-uk-20k-int8`) — Creative Commons
  Attribution 4.0 (CC BY 4.0), © NVIDIA Corporation; перевод в ONNX — проект sherpa-onnx (k2-fsa).
  https://creativecommons.org/licenses/by/4.0/ . В установщик не входит: на медленном компьютере программа сама
  скачивает её из официального релиза sherpa-onnx в `%APPDATA%\Skazal\models\`.
- **Пример речи для самопроверки** (`_internal\data\selftest.wav`) — пример из репозитория GigaAM, MIT (см. выше).

## Библиотеки программы

- **sherpa-onnx** 2.0.3 — Apache License 2.0. Copyright (c) Xiaomi Corporation и участники k2-fsa.
  `_internal\licenses\sherpa-onnx-LICENSE`.
- **ONNX Runtime** (`onnxruntime.dll`, поставляется в составе sherpa-onnx) — MIT. Copyright (c) Microsoft Corporation.
- **NumPy** 2.5.5 — BSD-3-Clause; внутри — OpenBLAS (BSD-3-Clause), LAPACK (BSD-3-Clause-Open-MPI), библиотека
  времени выполнения GCC/libgfortran (GPL-3.0-or-later WITH GCC Runtime Library Exception 3.1 — исключение разрешает
  распространять программу под любой лицензией). `_internal\licenses\numpy-LICENSE.txt` — полный перечень.
- **python-sounddevice** 0.5.6 — MIT. Copyright (c) 2015-2025 Matthias Geier. `_internal\licenses\sounddevice-LICENSE`.
- **PortAudio** (`libportaudio64bit.dll`, без ASIO) — MIT. Copyright (c) 1999-2006 Ross Bencina, Phil Burk.
- **CFFI** 2.1.1 — MIT-0; **pycparser** 3.12 — BSD-3-Clause (нужны sounddevice).
- **pywin32** 312 — BSD-3-Clause, Copyright (c) 1994-2008
  Mark Hammond (попадает в сборку вместе с зависимостями). `_internal\licenses\pywin32-win32-License.txt`,
  `_internal\licenses\pywin32-com-License.txt`.
- **comtypes** 1.5.0 — MIT (чтение поля ввода через UI Automation для обучения словаря). `_internal\licenses\comtypes-LICENSE.txt`.
- **Python** 3.12 — Python Software Foundation License 2. `_internal\licenses\python-LICENSE.txt`.
- **Tcl/Tk** 8.6 (окно «Словарь») — лицензия Tcl/Tk (BSD-подобная). `_internal\licenses\tcl-tk-license.terms` (а также раздел Tcl/Tk в `python-LICENSE.txt`).
- **PyInstaller** 6 — загрузчик (bootloader) распространяется по GPL-2.0 со специальным исключением: собранную программу
  можно распространять под любой лицензией. `_internal\licenses\pyinstaller-COPYING.txt`.

## Установщик

- **Inno Setup** 7 — лицензия Inno Setup (разрешает бесплатное распространение установщиков).
  Copyright (C) 1997-2026 Jordan Russell, Martijn Laan. `_internal\licenses\inno-setup-license.txt`.

## Текст лицензии MIT (для компонентов MIT без отдельного файла: ONNX Runtime, Silero VAD, PortAudio)

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
