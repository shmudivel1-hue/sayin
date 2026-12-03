import time

import numpy as np

from diktovka.soft_split import choose_split, continue_sentence, first_word_from, max_frame_rms, text_after_context
from diktovka.speech_segmenter import SpeechSession
from tests.fake_speech import EnergyVad, FakeRecognizer, feed_in_chunks, silence, tone, words_audio


def make_session(rec=None, errors=None):
    rec = rec or FakeRecognizer()
    return SpeechSession(rec, on_error=(errors.append if errors is not None else None),
                         vad_factory=lambda: EnergyVad()), rec


def wait_for(cond, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_finished_phrase_is_recognized_before_cut_and_tail_after():
    session, rec = make_session()
    feed_in_chunks(session, np.concatenate([tone(1.0), silence(0.6), tone(0.5)]))
    assert wait_for(lambda: len(rec.calls) == 1), "first phrase must be decoded in background"
    text = session.cut()
    assert text == "w10 w5"
    assert session.last_cut.background_phrases == 1
    assert 0.4 < session.last_cut.tail_seconds < 1.0  # only the second phrase (+pads) decoded at cut
    session.close()


def test_cut_splits_text_and_recording_continues():
    session, rec = make_session()
    feed_in_chunks(session, tone(0.8))
    assert session.cut() == "w8"
    feed_in_chunks(session, np.concatenate([silence(0.2), tone(0.4)]))
    assert session.close() == "w4"


def test_silence_only_gives_empty_text_without_decoding():
    session, rec = make_session()
    feed_in_chunks(session, silence(2.0))
    assert session.cut() == ""
    assert rec.calls == []
    session.close()


def test_device_rate_44100_is_resampled():
    session, rec = make_session()
    feed_in_chunks(session, np.concatenate([tone(1.0, rate=44100), silence(0.5, rate=44100)]), rate=44100)
    assert session.cut() == "w10"
    assert all(sr == 16000 for _, sr in rec.calls)
    session.close()


def test_recognizer_error_reported_and_session_survives():
    errors = []
    session, rec = make_session(FakeRecognizer(fail_on_call=1), errors)
    feed_in_chunks(session, np.concatenate([tone(0.5), silence(0.6), tone(0.3)]))
    text = session.cut()
    assert len(errors) == 1
    assert text == "w3"
    session.close()


def test_cut_after_close_is_empty():
    session, _ = make_session()
    session.close()
    assert session.cut() == ""


def testmax_frame_rms():
    assert max_frame_rms(np.zeros(1000, np.float32)) == 0.0
    assert abs(max_frame_rms(np.ones(960, np.float32) * 0.5) - 0.5) < 1e-6


def test_long_speech_without_pause_is_decoded_in_background_without_loss():
    session, rec = make_session(FakeRecognizer(words=True))
    feed_in_chunks(session, words_audio(60))  # 7.8 s, gaps too short for the VAD
    assert wait_for(lambda: len(rec.calls) >= 1), "soft split must decode the first part before the cut"
    text = session.cut()
    words = text.split()
    assert len(words) == 60, f"no words lost or doubled at soft splits: {len(words)}"
    assert len(rec.calls) >= 3
    assert session.last_cut.tail_seconds < 4.0
    session.close()


def test_choose_split_cuts_in_the_quietest_word_gap():
    sr = 16000
    # words: 0.0-0.9 loud, gap 0.9-1.0, 1.0-1.6 loud, tiny gap 1.6-1.62, 1.62-2.5 loud
    audio = np.concatenate([tone(0.9), silence(0.1), tone(0.6), tone(0.02, amp=0.1), tone(0.88)])
    tokens = [" один", " два", " три"]
    stamps = [0.05, 1.08, 1.7]      # emitted a bit after the sound starts
    boundary, cut = choose_split(tokens, stamps, audio, sr, limit_s=2.0, min_s=0.5)
    assert boundary == 1
    assert 0.9 * sr <= cut <= 1.0 * sr
    assert choose_split(tokens, stamps, audio, sr, limit_s=0.5) is None
    assert choose_split(tokens, [], audio, sr, limit_s=2.0) is None


def test_context_words_are_dropped():
    from diktovka.recognizer import Transcript
    r = Transcript("фразу без единой паузы", [" фра", "зу", " без", " е", "ди", "ной", " паузы"],
                   [0.1, 0.3, 0.82, 1.0, 1.1, 1.2, 1.4])
    assert first_word_from(r.tokens, r.timestamps, 0.8) == 2
    assert text_after_context(r, 0.8) == "без единой паузы"
    assert text_after_context(r, 0.0) == r.text
    assert text_after_context(r, 2.0) == ""
    # stamped a hair before the context edge: kept (jitter), unless it repeats the previous word
    assert text_after_context(r, 0.85) == "без единой паузы"
    assert text_after_context(r, 0.85, previous_text="фразу без") == "единой паузы"
    # light model stamps the word that ended the previous piece ~0.3 s late: still the same word
    assert text_after_context(r, 0.6, previous_text="фразу без") == "единой паузы"
    assert text_after_context(r, 0.3, previous_text="фразу без") == "без единой паузы"


def test_discard_drops_audio_and_text_since_last_cut():
    session, rec = make_session()
    feed_in_chunks(session, np.concatenate([tone(0.5), silence(0.5)]))
    session.discard()
    feed_in_chunks(session, tone(0.3))
    assert session.close() == "w3"


def test_continue_sentence():
    assert continue_sentence("куском речи и", "Сколько времени") == "сколько времени"
    assert continue_sentence("Конец фразы.", "Сколько времени") == "Сколько времени"
    assert continue_sentence("залей в", "GitHub сейчас") == "GitHub сейчас"
    assert continue_sentence("и", "Я пошёл") == "Я пошёл"
    assert continue_sentence("", "Привет") == "Привет"
    assert continue_sentence("ну", "Кстати, давай") == "кстати, давай"
