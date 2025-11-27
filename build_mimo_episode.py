#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Premiere Pro 2025 için FCP7 XML üretir (simple version):

- Sequence: 1920x1080, 25 fps, HD SDR (Rec.709)

- Fotoğraflar (V1, CHAIN MODEL):
    Foto 1: start = 0.0,   end = ses1_end
    Foto i: start = foto_(i-1)_end, end = ses_i_end

- Sesler (A1, hikaye):
    Ses 1: start = 2.0
    Ses i+1: start = ses_i_end + audio_gap (default: 2.0 sn)
    Volume Level = -6 dB

- Geçiş:
    Foto i ↔ i+1 arası Cross Dissolve:
        prev last 1s + next first 1s

- Foto scale:
    Uniform Scale = TRUE
    Scale = 100 (sabit, keyframe yok)

- Arka plan müziği (A2): YOK
- Sparkle overlay (V2): YOK

Gereken paket:
    pip install mutagen
"""

import argparse
import os
import re
import urllib.parse
import math
from mutagen import File as MutagenFile


# ---------- Yardımcı fonksiyonlar ----------

def natural_key(s: str):
    """Doğal sıralama için (Mimo-2, Mimo-10 vs.)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def to_file_url_localhost(p: str) -> str:
    """Premiere için en uyumlu pathurl formatı."""
    return "file://localhost" + urllib.parse.quote(os.path.abspath(p))


def sec_to_frames(seconds: float, fps: float) -> int:
    return int(round(seconds * fps))


def frames_xml(v: int) -> str:
    return str(v)


FCP_HEADER = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="5">
"""

FCP_FOOTER = "</xmeml>\n"


# ---------- Motion / Scale (foto) ----------

def make_static_scale_filter() -> str:
    """
    Foto için sabit scale:
      - Uniform Scale = TRUE
      - Scale = 100
    Keyframe yok.
    """
    start_scale = 100.0
    return f"""
        <filter>
          <effect>
            <name>Motion</name>
            <effectid>motion</effectid>
            <effectcategory>motion</effectcategory>
            <effecttype>motion</effecttype>
            <mediatype>video</mediatype>

            <parameter>
              <name>Uniform Scale</name>
              <parameterid>uniformscale</parameterid>
              <value>TRUE</value>
            </parameter>

            <parameter>
              <name>Scale</name>
              <parameterid>scale</parameterid>
              <valuemin>0</valuemin>
              <valuemax>10000</valuemax>
              <value>{start_scale:.3f}</value>
            </parameter>

          </effect>
        </filter>
    """


# ---------- Fotoğraf ClipItem ----------

def make_clipitem_image(
    idx,
    name,
    file_url,
    start,
    end,
    in_f,
    out_f,
    fps,
    vtrack_index=1,
):
    duration_frames = out_f - in_f
    motion_filter_xml = make_static_scale_filter()

    return f"""
      <clipitem id="vclip-{idx}">
        <name>{name}</name>
        <enabled>TRUE</enabled>
        <duration>{frames_xml(duration_frames)}</duration>
        <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
        <start>{frames_xml(start)}</start>
        <end>{frames_xml(end)}</end>
        <in>{frames_xml(in_f)}</in>
        <out>{frames_xml(out_f)}</out>
        <file id="vfile-{idx}">
          <name>{name}</name>
          <pathurl>{file_url}</pathurl>
          <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
          <media>
            <video>
              <duration>{frames_xml(duration_frames)}</duration>
            </video>
          </media>
        </file>
        <sourcetrack>
          <mediatype>video</mediatype>
          <trackindex>{vtrack_index}</trackindex>
        </sourcetrack>
        <link>
          <linkclipref>vclip-{idx}</linkclipref>
          <mediatype>video</mediatype>
          <trackindex>{vtrack_index}</trackindex>
          <clipindex>1</clipindex>
        </link>
        {motion_filter_xml}
      </clipitem>
    """


# ---------- Audio (ses) ----------

def make_clipitem_audio(
    idx,
    name,
    file_url,
    start,
    end,
    in_f,
    out_f,
    fps,
    samplerate=48000,
    atrack_index=1,
    achannel=1,
    level_db=-6.0,
    id_prefix="a",
):
    """
    Audio klip:
    - Volume Level = level_db dB
    - id_prefix: sadece ID isimlendirme için (örn: 'a')
    """
    duration_frames = out_f - in_f
    clip_id = f"{id_prefix}clip-{idx}"
    file_id = f"{id_prefix}file-{idx}"

    return f"""
      <clipitem id="{clip_id}">
        <name>{name}</name>
        <enabled>TRUE</enabled>
        <duration>{frames_xml(duration_frames)}</duration>
        <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
        <start>{frames_xml(start)}</start>
        <end>{frames_xml(end)}</end>
        <in>{frames_xml(in_f)}</in>
        <out>{frames_xml(out_f)}</out>

        <file id="{file_id}">
          <name>{name}</name>
          <pathurl>{file_url}</pathurl>
          <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
          <media>
            <audio>
              <samplecharacteristics>
                <samplerate>{int(samplerate)}</samplerate>
                <sampledepth>16</sampledepth>
              </samplecharacteristics>
            </audio>
          </media>
        </file>

        <filter>
          <effect>
            <name>Volume</name>
            <effectid>volume</effectid>
            <effectcategory>volume</effectcategory>
            <effecttype>audio</effecttype>
            <mediatype>audio</mediatype>
            <parameter>
              <name>Level</name>
              <parameterid>level</parameterid>
              <value>{level_db}</value>
            </parameter>
          </effect>
        </filter>

        <sourcetrack>
          <mediatype>audio</mediatype>
          <trackindex>{atrack_index}</trackindex>
        </sourcetrack>

        <link>
          <linkclipref>{clip_id}</linkclipref>
          <mediatype>audio</mediatype>
          <trackindex>{atrack_index}</trackindex>
          <clipindex>{achannel}</clipindex>
        </link>
      </clipitem>
    """


# ---------- Transition ----------

def make_transition(
    idx,
    start_on_tl,
    end_on_tl,
    fps,
    from_clip_id,
    to_clip_id,
    vtrack_index=1,
):
    """2s Cross Dissolve; prev last 1s + next first 1s."""
    return f"""
      <transitionitem id="trans-{idx}">
        <name>Cross Dissolve</name>
        <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
        <start>{frames_xml(start_on_tl)}</start>
        <end>{frames_xml(end_on_tl)}</end>
        <alignment>centered</alignment>
        <effect>
          <name>Cross Dissolve</name>
          <effectid>Cross Dissolve</effectid>
          <effecttype>transition</effecttype>
          <mediatype>video</mediatype>
        </effect>
        <fromclipitem>{from_clip_id}</fromclipitem>
        <toclipitem>{to_clip_id}</toclipitem>
        <sourcetrack>
          <mediatype>video</mediatype>
          <trackindex>{vtrack_index}</trackindex>
        </sourcetrack>
      </transitionitem>
    """


# ---------- Ana fonksiyon ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="Klasör (eşleşen .mp3 & .jpg/.jpeg dosyaları)")
    ap.add_argument("--fps", type=float, default=25.0, help="Timeline FPS (default: 25)")
    ap.add_argument("--seq-name", default="Mimo Otomatik", help="Sequence adı")
    ap.add_argument("--xml-out", default="premiere_auto_sequence_simple.xml", help="XML çıktı dosyası")
    ap.add_argument(
        "--audio-gap",
        type=float,
        default=2.0,
        help="Ardışık hikaye sesleri arası boşluk (sn) (default: 2.0)",
    )
    args = ap.parse_args()

    folder = os.path.abspath(args.folder)
    fps = args.fps
    seq_name = args.seq_name
    audio_gap = args.audio_gap

    files = os.listdir(folder)
    mp3s = [f for f in files if f.lower().endswith(".mp3")]
    jpegs = [f for f in files if f.lower().endswith((".jpg", ".jpeg"))]

    # Hikaye için eşleşen mp3/jpg çiftlerini bul (background ve sparkle yok)
    base_to_mp3 = {
        os.path.splitext(f)[0]: os.path.join(folder, f)
        for f in mp3s
    }
    base_to_jpg = {os.path.splitext(f)[0]: os.path.join(folder, f) for f in jpegs}

    common_bases = sorted(
        set(base_to_mp3.keys()) & set(base_to_jpg.keys()),
        key=natural_key,
    )
    if not common_bases:
        raise SystemExit("Eşleşen hikaye MP3-JPEG bulunamadı. (örn: Mimo-1.mp3 & Mimo-1.jpg)")

    video_clipitems_v1 = []
    audio_clipitems_story = []
    transitions = []

    vtrack_index_v1 = 1
    atrack_story_index = 1

    prev_audio_end_sec = None
    prev_photo_end_sec = None
    first_audio_start_sec = None  # kullanılmıyor ama dursun
    overall_end_frame = 0

    # ---------- Hikaye foto & sesleri (V1 & A1) ----------
    for i, base in enumerate(common_bases, start=1):
        mp3_path = base_to_mp3[base]
        jpg_path = base_to_jpg[base]

        # --- Ses bilgisi ---
        audio_info = MutagenFile(mp3_path)
        if not audio_info or not getattr(audio_info, "info", None):
            raise SystemExit(f"Hikaye MP3 okunamadı: {mp3_path}")

        audio_duration_sec = float(audio_info.info.length)
        samplerate = int(getattr(audio_info.info, "sample_rate", 48000))

        # Ses başlangıç/bitiş
        if i == 1:
            audio_start_sec = 2.0
            first_audio_start_sec = audio_start_sec
        else:
            audio_start_sec = prev_audio_end_sec + audio_gap

        audio_end_sec = audio_start_sec + audio_duration_sec

        # Foto başlangıç/bitiş (CHAIN MODEL)
        if i == 1:
            photo_start_sec = 0.0
        else:
            photo_start_sec = prev_photo_end_sec

        photo_end_sec = audio_end_sec

        # Frame'e çevir
        a_start = sec_to_frames(audio_start_sec, fps)
        a_end   = sec_to_frames(audio_end_sec,   fps)
        v_start = sec_to_frames(photo_start_sec, fps)
        v_end   = sec_to_frames(photo_end_sec,   fps)

        a_in, a_out = 0, a_end - a_start
        v_in, v_out = 0, v_end - v_start

        v_name = os.path.basename(jpg_path)
        a_name = os.path.basename(mp3_path)

        # Video klip (V1)
        video_clipitems_v1.append(
            make_clipitem_image(
                idx=i,
                name=v_name,
                file_url=to_file_url_localhost(jpg_path),
                start=v_start,
                end=v_end,
                in_f=v_in,
                out_f=v_out,
                fps=fps,
                vtrack_index=vtrack_index_v1,
            )
        )

        # Hikaye audio klip (A1, -6 dB)
        audio_clipitems_story.append(
            make_clipitem_audio(
                idx=i,
                name=a_name,
                file_url=to_file_url_localhost(mp3_path),
                start=a_start,
                end=a_end,
                in_f=a_in,
                out_f=a_out,
                fps=fps,
                samplerate=samplerate,
                atrack_index=atrack_story_index,
                achannel=1,
                level_db=-6.0,
                id_prefix="a",
            )
        )

        # Transition (i ↔ i+1, 2s: prev last 1s + next first 1s)
        if i < len(common_bases):
            cut_sec = photo_end_sec  # foto i bitişi = foto i+1 başlangıcı
            trans_start = sec_to_frames(cut_sec - 1.0, fps)
            trans_end   = sec_to_frames(cut_sec + 1.0, fps)
            transitions.append(
                make_transition(
                    idx=i,
                    start_on_tl=trans_start,
                    end_on_tl=trans_end,
                    fps=fps,
                    from_clip_id=f"vclip-{i}",
                    to_clip_id=f"vclip-{i+1}",
                    vtrack_index=vtrack_index_v1,
                )
            )

        prev_audio_end_sec = audio_end_sec
        prev_photo_end_sec = photo_end_sec
        overall_end_frame = max(overall_end_frame, v_end, a_end)

    # ---------- Track XML ----------

    video_track1_xml = "    <track>\n" + "".join(video_clipitems_v1) + "".join(transitions) + "    </track>\n"
    audio_story_track_xml = "    <track>\n" + "".join(audio_clipitems_story) + "    </track>\n"

    # ---------- Sequence XML ----------

    sequence_xml = f"""
{FCP_HEADER}
  <sequence id="seq-1">
    <name>{seq_name}</name>
    <duration>{frames_xml(overall_end_frame)}</duration>
    <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
    <timecode>
      <rate><timebase>{int(fps)}</timebase><ntsc>FALSE</ntsc></rate>
      <string>00:00:00:00</string>
      <frame>0</frame>
      <displayformat>DF</displayformat>
    </timecode>
    <media>
      <video>
        <format>
          <samplecharacteristics>
            <width>1920</width>
            <height>1080</height>
            <anamorphic>FALSE</anamorphic>
            <pixelaspect>square</pixelaspect>
            <fielddominance>none</fielddominance>
          </samplecharacteristics>
        </format>
{video_track1_xml}      </video>
      <audio>
        <numOutputChannels>2</numOutputChannels>
{audio_story_track_xml}      </audio>
    </media>
  </sequence>
{FCP_FOOTER}
"""
    with open(args.xml_out, "w", encoding="utf-8") as f:
        f.write(sequence_xml)

    print(f"[OK] XML oluşturuldu: {args.xml_out}")
    print("Premiere Pro ▸ File ▸ Import… ile içe aktarın (Sequence 1920x1080/25p).")


if __name__ == "__main__":
    main()