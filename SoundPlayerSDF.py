import logging
import time

import numpy as np


OUTPUT_RETRY_DELAY = 5.0


class SoundPlayer:
    def __init__(self, soundfile_path, parent=None, fps=24):
        self.soundfile_path = soundfile_path
        self.stream = None
        self.stream_started = False
        self.output_error = None
        self.next_output_retry = 0.0
        self.playing = False
        try:
            import soundfile as sf
        except Exception as exc:
            raise RuntimeError(f"The soundfile audio decoder is not available: {exc}") from exc

        try:
            self.soundfile, self.samplerate = sf.read(soundfile_path, dtype='float32')
            self.soundinfo = sf.info(soundfile_path)
        except Exception as exc:
            raise RuntimeError(f"Could not decode audio file '{soundfile_path}': {exc}") from exc

        self.channels = self.soundinfo.channels
        self.volume = 1.0
        self.current_frame = 0
        self.play_only_segment = False
        self.fps = fps

    def __del__(self):
        self._close_stream()

    def _close_stream(self):
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                pass
        self.stream = None
        self.stream_started = False

    def _record_output_error(self, exc):
        self.output_error = f"Audio playback is unavailable: {exc}"
        self.next_output_retry = time.monotonic() + OUTPUT_RETRY_DELAY
        logging.warning("%s", self.output_error)

    def _get_stream(self, force_retry=False):
        if self.stream is not None:
            return self.stream
        if not force_retry and time.monotonic() < self.next_output_retry:
            return None
        try:
            import sounddevice as sd
        except Exception as exc:
            self._record_output_error(exc)
            return None
        try:
            self.stream = sd.OutputStream(
                samplerate=self.samplerate,
                channels=self.channels,
                callback=self.callback,
                blocksize=int(self.samplerate / self.fps),
            )
        except Exception as exc:
            self._record_output_error(exc)
            return None
        return self.stream

    def _start_output(self, force_retry=False):
        stream = self._get_stream(force_retry)
        if stream is None:
            return False
        if not self.stream_started:
            try:
                stream.start()
                self.stream_started = True
            except Exception as exc:
                self._record_output_error(exc)
                self._close_stream()
                return False
        return True

    def change_fps(self, new_fps):
        self.fps = new_fps
        was_started = self.stream_started
        self._close_stream()
        if was_started:
            self._start_output(force_retry=True)

    def callback(self, outdata, frames, time, status):
        if self.playing:
            start = self.current_frame
            end = start + frames
            if end > len(self.soundfile):
                end = len(self.soundfile)
                self.playing = False
            data = self.soundfile[start:end] * self.volume
            if self.channels == 1:
                data = np.expand_dims(data, axis=1)
            outdata[:len(data)] = data
            if len(data) < frames:
                outdata[len(data):] = 0
            self.current_frame = end
            if self.play_only_segment:
                self.playing = False
        else:
            outdata.fill(0)

    def play_segment(self, start, length):  # times are in seconds
        if not self._start_output():
            return False
        start_frame = int(start * self.samplerate)
        self.current_frame = start_frame
        self.play_only_segment = True
        self.playing = True
        return True

    def play(self, arg):
        if not self._start_output(force_retry=True):
            return False
        self.current_frame = 0
        self.play_only_segment = False
        self.playing = True
        return True

    def stop(self):
        self.playing = False

    def set_volume(self, volume):
        self.volume = volume / 100.0

    def is_playing(self):
        return self.playing

    def IsValid(self):
        return True

    def current_time(self):
        return self.current_frame / self.samplerate

    def set_cur_time(self, newtime):
        self.current_frame = int(newtime * self.samplerate)

    def Duration(self):
        return self.soundinfo.duration

    def get_rms_amplitude(self, time_pos, sample_dur):
        time_start = time_pos * (len(self.soundfile) / self.Duration())
        time_end = (time_pos + sample_dur) * (len(self.soundfile) / self.Duration())
        samples = self.soundfile[int(time_start):int(time_end)]

        if len(samples):
            rms_amplitude = np.sqrt(np.mean(samples ** 2))
            return rms_amplitude
        else:
            return 1
