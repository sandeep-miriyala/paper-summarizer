"""Offline audio, speech-to-text, slides and video. Nothing is sent to a cloud service."""
import io
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()      # ffmpeg comes with the pip package
SIZES = {"Slides 16:9": (1280, 720), "Reel 9:16": (720, 1280)}


def plain(text):
    """Remove Markdown symbols so the voice does not read them."""
    text = re.sub(r"^\s*(#{1,6}|[-*+]|\d+\.|>)\s+", "", text, flags=re.M)
    return re.sub(r"[*`|]|_{2,}|-{3,}", " ", text).strip()


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=900)
    if r.returncode:
        raise RuntimeError(r.stderr[-600:] or "command failed")


def speak(text, mp3, rate=170):
    """Text to speech. pyttsx3 runs in its own process, which avoids freezes in Streamlit."""
    with tempfile.TemporaryDirectory() as tmp:
        txt, wav = Path(tmp, "t.txt"), Path(tmp, "t.wav")
        txt.write_text(plain(text), encoding="utf-8")
        run([sys.executable, __file__, str(txt), str(wav), str(rate)])
        run([FFMPEG, "-y", "-i", str(wav), "-ar", "44100", "-ac", "1", "-b:a", "96k", str(mp3)])


def audio_bytes(text, rate=170):
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = Path(tmp, "a.mp3")
        speak(text, mp3, rate)
        return mp3.read_bytes()


def transcribe(audio, model_size="base"):
    """Speech to text with faster-whisper. The model downloads once, on first use."""
    from faster_whisper import WhisperModel
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    parts, _ = model.transcribe(io.BytesIO(audio))
    return " ".join(p.text.strip() for p in parts).strip()


def font(size, bold=False):
    for name in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def draw_slide(title, bullets, number, total, size):
    w, h = size
    img = Image.new("RGB", size, "#0f172a")
    d = ImageDraw.Draw(img)
    pad = 60 if w > h else 45
    for font_size in range(36, 17, -2):       # shrink text until the slide fits
        f_title, f_body = font(font_size + 10, True), font(font_size)
        width = int((w - 2 * pad - 30) / (font_size * 0.55))
        heads = textwrap.wrap(title, int(width * 0.75))
        body = [textwrap.wrap(b, width) for b in bullets]
        need = len(heads) * (font_size + 22) + sum(len(x) * (font_size + 12) + 18 for x in body)
        if need < h - 190:
            break
    d.rectangle([0, 0, w, 14], fill="#7c3aed")
    y = 70
    for line in heads:
        d.text((pad, y), line, font=f_title, fill="#c4b5fd")
        y += font_size + 22
    y += 30
    for lines in body:
        d.ellipse([pad, y + font_size // 2 - 5, pad + 10, y + font_size // 2 + 5], fill="#f472b6")
        for line in lines:
            d.text((pad + 30, y), line, font=f_body, fill="#f1f5f9")
            y += font_size + 12
        y += 18
    d.text((pad, h - 55), f"{number} / {total}", font=font(22), fill="#94a3b8")
    return img


def make_video(slides, layout, progress=None):
    """slides = [(title, [bullets])]. Each slide is shown while its text is spoken."""
    size = SIZES[layout]
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, (title, bullets) in enumerate(slides):
            if progress:
                progress(i / len(slides), f"Making slide {i + 1}/{len(slides)}")
            png, mp3, mp4 = (Path(tmp, f"{i}.{e}") for e in ("png", "mp3", "mp4"))
            draw_slide(title, bullets, i + 1, len(slides), size).save(png)
            speak(". ".join([title] + [b.rstrip(".") for b in bullets]) + ".", mp3)
            run([FFMPEG, "-y", "-loop", "1", "-framerate", "10", "-i", str(png), "-i", str(mp3),
                 "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-shortest", str(mp4)])
            parts.append(mp4)
        listing, out = Path(tmp, "list.txt"), Path(tmp, "video.mp4")
        listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
        run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(out)])
        return out.read_bytes()


def make_pptx(slides):
    """Editable PowerPoint with the narration text in the speaker notes."""
    from pptx import Presentation
    deck = Presentation()
    for title, bullets in slides:
        s = deck.slides.add_slide(deck.slide_layouts[1])
        s.shapes.title.text = title
        frame = s.placeholders[1].text_frame
        frame.word_wrap = True
        frame.text = "\n".join(bullets)
        for p in frame.paragraphs:
            p.font.size = 228600          # 18 pt
        s.notes_slide.notes_text_frame.text = ". ".join(b.rstrip(".") for b in bullets) + "."
    buf = io.BytesIO()
    deck.save(buf)
    return buf.getvalue()


if __name__ == "__main__":                     # used by speak()
    import pyttsx3
    source, target, speed = sys.argv[1:4]
    engine = pyttsx3.init()
    engine.setProperty("rate", int(speed))
    engine.save_to_file(Path(source).read_text(encoding="utf-8"), target)
    engine.runAndWait()
