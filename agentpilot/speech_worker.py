"""Isolated optional transcription worker. Reads audio from stdin, never fetches a model."""
import io
import json
import os
import sys


def main():
    from faster_whisper import WhisperModel
    model_path = os.environ['AGENTPILOT_SPEECH_MODEL']
    audio = sys.stdin.buffer.read(8_000_001)
    if not audio or len(audio) > 8_000_000: raise ValueError('Invalid audio size.')
    model = WhisperModel(model_path, device='cpu', compute_type='int8', local_files_only=True)
    segments, info = model.transcribe(io.BytesIO(audio), beam_size=3)
    text = ' '.join(segment.text.strip() for segment in segments).strip()
    print(json.dumps({'text': text[:4000], 'language': info.language}))


if __name__ == '__main__':
    main()
