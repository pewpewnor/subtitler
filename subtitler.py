import argparse
import os
import sys
import tempfile
from typing import List, Optional, Tuple

import argostranslate.package
import argostranslate.translate
import speech_recognition as sr
from moviepy import ColorClip, CompositeVideoClip, TextClip, VideoFileClip
from pydub import AudioSegment

SUBTITLE_HEIGHT_PX = 80
FONT_SIZE = 32
SUBTITLE_COLOR = "white"
BG_COLOR = (0, 0, 0)
CHUNK_DURATION_MS = 5000
CHUNK_DURATION_S = CHUNK_DURATION_MS / 1000

recognizer = sr.Recognizer()


def whisper_transcriber(audio_data: sr.AudioData) -> str:
    return recognizer.recognize_whisper(audio_data)  # type: ignore


def ensure_translation_package(from_code: str, to_code: str = "en") -> None:
    installed = argostranslate.translate.get_installed_languages()
    installed_codes = [lang.code for lang in installed]
    if from_code in installed_codes and to_code in installed_codes:
        return
    print(f"Downloading translation package: {from_code} -> {to_code}")
    argostranslate.package.update_package_index()
    available = argostranslate.package.get_available_packages()
    pkg = next(
        (p for p in available if p.from_code == from_code and p.to_code == to_code),
        None,
    )
    if pkg is None:
        raise RuntimeError(f"No translation package found for {from_code} -> {to_code}")
    argostranslate.package.install_from_path(pkg.download())
    print("Translation package installed.")


def translate_to_english(text: str, from_code: str) -> str:
    if from_code == "en":
        return text
    installed = argostranslate.translate.get_installed_languages()
    src = next((l for l in installed if l.code == from_code), None)
    tgt = next((l for l in installed if l.code == "en"), None)
    if src is None or tgt is None:
        raise RuntimeError(f"Translation language not available: {from_code} -> en")
    return src.get_translation(tgt).translate(text)  # type: ignore


def extract_audio_chunks(video_path: str) -> List[AudioSegment]:
    audio = AudioSegment.from_file(video_path)
    duration_ms = len(audio)
    chunks = []
    for i in range(0, duration_ms, CHUNK_DURATION_MS):
        end = min(i + CHUNK_DURATION_MS, duration_ms)
        chunks.append(audio[i:end])
    return chunks


def transcribe_chunks(chunks: List[AudioSegment]) -> List[Tuple[float, float, str]]:
    results = []
    for i, chunk in enumerate(chunks):
        start_s = i * CHUNK_DURATION_S
        end_s = start_s + (len(chunk) / 1000.0)

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            chunk.export(tmp_path, format="wav")
            with sr.AudioFile(tmp_path) as source:
                audio_data = recognizer.record(source)
            try:
                print(f"Transcribing chunk {i + 1}/{len(chunks)} [{start_s:.1f}s]...")
                text = whisper_transcriber(audio_data)
                if text.strip():
                    results.append((start_s, end_s, text.strip()))
                    print(f"  -> {text.strip()}")
            except sr.UnknownValueError:
                print(f"  -> (no speech detected)")
            except Exception as e:
                print(f"  -> transcription error: {e}")
        finally:
            os.remove(tmp_path)

    return results


def detect_language(segments: List[Tuple[float, float, str]]) -> str:
    from langdetect import detect

    combined = " ".join(text for _, _, text in segments[:5])
    try:
        lang = detect(combined)
        print(f"Detected language: {lang}")
        return lang
    except Exception:
        print("Could not detect language, defaulting to 'en'")
        return "en"


def make_subtitle_clips(
    segments: List[Tuple[float, float, str]], video_width: int
) -> list:
    clips = []
    for start, end, text in segments:
        duration = end - start
        if duration <= 0:
            continue

        bg = (
            ColorClip(
                size=(video_width, SUBTITLE_HEIGHT_PX),
                color=BG_COLOR,
                duration=duration,
            )
            .with_opacity(0.5)
            .with_start(start)
            .with_position(("center", "bottom"))
        )

        txt = (
            TextClip(
                text=text,
                font_size=FONT_SIZE,
                color=SUBTITLE_COLOR,
                size=(video_width, SUBTITLE_HEIGHT_PX),
                method="caption",
                duration=duration,
            )
            .with_start(start)
            .with_position(("center", "bottom"))
        )

        clips.append(bg)
        clips.append(txt)
    return clips


def generate_subtitle_video(
    input_video_path: str,
    output_video_path: str,
    source_language: Optional[str] = None,
    translate: bool = True,
) -> None:
    print("Extracting audio chunks...")
    chunks = extract_audio_chunks(input_video_path)

    print("Transcribing...")
    segments = transcribe_chunks(chunks)

    if not segments:
        print("No speech detected. Exiting.")
        return

    if translate:
        lang = source_language or detect_language(segments)
        if lang != "en":
            print(f"Installing translation package for '{lang}' if needed...")
            ensure_translation_package(lang, "en")
            print("Translating subtitles to English...")
            segments = [
                (start, end, translate_to_english(text, lang))
                for start, end, text in segments
            ]
            for start, end, text in segments:
                print(f"  [{start:.1f}s -> {end:.1f}s] {text}")

    print("Compositing subtitles onto video...")
    video = VideoFileClip(input_video_path)
    subtitle_clips = make_subtitle_clips(segments, video.w)

    output = CompositeVideoClip([video] + subtitle_clips)
    output.write_videofile(
        output_video_path,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile="temp_audio.m4a",
        remove_temp=True,
        logger=None,
    )
    print(f"Done! Saved to: {output_video_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate a video with auto-transcribed and translated English subtitles (fully local)."
    )
    parser.add_argument("input", help="Path to input video file")
    parser.add_argument("output", help="Path for output video (e.g. output.mp4)")
    parser.add_argument(
        "--language",
        default=None,
        help="Source language code (e.g. 'ja', 'zh', 'fr'). Auto-detected if omitted.",
    )
    parser.add_argument(
        "--no-translate",
        action="store_true",
        help="Skip translation, keep subtitles in original language.",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"Error: input file not found: {args.input}")
        sys.exit(1)

    generate_subtitle_video(
        input_video_path=args.input,
        output_video_path=args.output,
        source_language=args.language,
        translate=not args.no_translate,
    )


if __name__ == "__main__":
    main()
