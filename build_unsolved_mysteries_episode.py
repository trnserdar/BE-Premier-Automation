#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Premiere Pro 2025 için FCP7 XML üretir (Unsolved Mysteries Edition - Basit versiyon):

- Sequence: HD 1920x1080 delivery in Rec.709, 23.976 fps

- V3 Track (Fog Overlay):
    fog_overlay.mp4 (basit, filtre yok)

- V1 Track (Ana görsel, özel timeline):
    scene-000: 0.0s'de başlar
    scene-001: intro bittikten sonra başlar (audio_000_end + 3.0s)
    scene-00X: önceki audio bittiğinde başlar

- A1 Track (Narasyon):
    scene-000: 1.5s'de başlar
    scene-001: background başladıktan sonra başlar (audio_000_end + 6.0s)
    scene-00X: önceki audio bitişinden 1.5s sonra başlar

- A2 Track (Background Music):
    intro_background.mp3: 0.0s'de başlar, scene-000 audio bittiğinde biter
    background.mp3: intro bittikten sonra başlar, sonra loop

- Geçişler:
    Tüm görsel geçişleri 1.0s cross-dissolve

Gereken paketler:
    pip install mutagen pymediainfo
    brew install mediainfo  # macOS system dependency
"""

import argparse
import os
import re
import urllib.parse
import math
from mutagen import File as MutagenFile
from pymediainfo import MediaInfo


# ---------- Yardımcı fonksiyonlar ----------

def natural_key(s: str):
    """Doğal sıralama için."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def extract_scene_number(filename: str):
    """
    Extract scene number from filename.
    Example: "unsolved_mysteries_20251126_093506-scene-000.jpeg" → 0

    DEPRECATED: Use extract_scene_and_part() for new code.
    """
    match = re.search(r'scene-(\d+)', filename)
    if match:
        return int(match.group(1))
    return None


def extract_scene_and_part(filename: str) -> tuple:
    """
    Extract scene number and optional part number from filename.

    Supports TTS-generated split audio files:
        "scene-005.wav" → (5, None)
        "scene-005-01.wav" → (5, 1)
        "scene-005-02.wav" → (5, 2)

    Returns: (scene_num, part_num) where part_num is None for non-split files
    """
    # Pattern: scene-(\d+)(?:-(\d+))?
    # First group: scene number (required)
    # Second group: part number (optional, for split audio files)
    match = re.search(r'scene-(\d+)(?:-(\d+))?', filename)
    if match:
        scene_num = int(match.group(1))
        part_num = int(match.group(2)) if match.group(2) else None
        return (scene_num, part_num)
    return (None, None)


def to_file_url_localhost(p: str) -> str:
    """Premiere için en uyumlu pathurl formatı."""
    return "file://localhost" + urllib.parse.quote(os.path.abspath(p))


def sec_to_frames(seconds: float, fps: float) -> int:
    return int(round(seconds * fps))


def frames_xml(v: int) -> str:
    return str(v)


def get_rate_xml(fps: float) -> tuple:
    """
    FPS'e göre timebase ve ntsc değerlerini döndürür.
    23.976 fps için: timebase=24, ntsc=TRUE
    Diğerleri için: timebase=fps, ntsc=FALSE
    """
    if abs(fps - 23.976) < 0.01:  # 23.976 fps (NTSC)
        return (24, 'TRUE')
    else:
        return (int(fps), 'FALSE')


def rate_xml(fps: float) -> str:
    """Rate XML snippet üretir."""
    timebase, ntsc = get_rate_xml(fps)
    return f"<rate><timebase>{timebase}</timebase><ntsc>{ntsc}</ntsc></rate>"


FCP_HEADER = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="5">
"""

FCP_FOOTER = "</xmeml>\n"


# ---------- Media Detection & Metadata ----------

def get_media_type(file_path: str) -> str:
    """
    Dosya tipini belirler.
    Returns: 'image', 'video', veya 'audio'
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext in ['.jpg', '.jpeg', '.png']:
        return 'image'
    elif ext in ['.mp4', '.mov']:
        return 'video'
    elif ext in ['.wav', '.mp3']:
        return 'audio'
    else:
        return 'unknown'


def get_video_metadata(video_path: str) -> dict:
    """
    Video metadata'sını çıkarır (pymediainfo kullanarak).
    Returns: {'duration': float, 'fps': float, 'width': int, 'height': int}
    """
    try:
        media_info = MediaInfo.parse(video_path)

        for track in media_info.tracks:
            if track.track_type == 'Video':
                duration = float(track.duration) / 1000.0  # milliseconds to seconds
                fps = float(track.frame_rate) if track.frame_rate else 23.976
                width = int(track.width) if track.width else 1920
                height = int(track.height) if track.height else 1080

                return {
                    'duration': duration,
                    'fps': fps,
                    'width': width,
                    'height': height
                }

        raise ValueError(f"Video track bulunamadı: {video_path}")

    except Exception as e:
        raise SystemExit(f"Video metadata okunamadı ({video_path}): {e}")


def get_audio_metadata(audio_path: str) -> dict:
    """
    Audio metadata'sını çıkarır (WAV ve MP3 desteği).
    Returns: {'duration': float, 'samplerate': int}
    """
    try:
        # Önce mutagen dene
        audio_info = MutagenFile(audio_path)
        if audio_info and hasattr(audio_info, 'info'):
            duration = float(audio_info.info.length)
            samplerate = int(getattr(audio_info.info, 'sample_rate', 48000))
            return {
                'duration': duration,
                'samplerate': samplerate
            }

        # Mutagen başarısız olursa pymediainfo kullan
        media_info = MediaInfo.parse(audio_path)
        for track in media_info.tracks:
            if track.track_type == 'Audio':
                duration = float(track.duration) / 1000.0  # milliseconds to seconds
                samplerate = int(track.sampling_rate) if track.sampling_rate else 48000
                return {
                    'duration': duration,
                    'samplerate': samplerate
                }

        raise ValueError(f"Audio track bulunamadı: {audio_path}")

    except Exception as e:
        raise SystemExit(f"Audio metadata okunamadı ({audio_path}): {e}")


def calculate_loop_instances(clip_duration: float, total_duration: float) -> int:
    """
    Bir klibin kaç kez tekrar etmesi gerektiğini hesaplar.
    """
    return math.ceil(total_duration / clip_duration)


# ---------- ClipItem Functions ----------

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
    """
    Image clip item (simple, no filters).
    """
    duration_frames = out_f - in_f

    return f"""
      <clipitem id="vclip-{idx}">
        <name>{name}</name>
        <enabled>TRUE</enabled>
        <duration>{frames_xml(duration_frames)}</duration>
        {rate_xml(fps)}
        <start>{frames_xml(start)}</start>
        <end>{frames_xml(end)}</end>
        <in>{frames_xml(in_f)}</in>
        <out>{frames_xml(out_f)}</out>
        <file id="vfile-{idx}">
          <name>{name}</name>
          <pathurl>{file_url}</pathurl>
          {rate_xml(fps)}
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
      </clipitem>
    """


def make_clipitem_fog_overlay(
    idx,
    name,
    file_url,
    start,
    end,
    in_f,
    out_f,
    fps,
):
    """
    V3 fog overlay clip (simple, no filters).
    """
    duration_frames = out_f - in_f

    return f"""
      <clipitem id="fog-{idx}">
        <name>{name}</name>
        <enabled>TRUE</enabled>
        <duration>{frames_xml(duration_frames)}</duration>
        {rate_xml(fps)}
        <start>{frames_xml(start)}</start>
        <end>{frames_xml(end)}</end>
        <in>{frames_xml(in_f)}</in>
        <out>{frames_xml(out_f)}</out>
        <file id="fog-file-{idx}">
          <name>{name}</name>
          <pathurl>{file_url}</pathurl>
          {rate_xml(fps)}
          <media>
            <video>
              <duration>{frames_xml(duration_frames)}</duration>
            </video>
          </media>
        </file>
        <sourcetrack>
          <mediatype>video</mediatype>
          <trackindex>1</trackindex>
        </sourcetrack>
        <link>
          <linkclipref>fog-{idx}</linkclipref>
          <mediatype>video</mediatype>
          <trackindex>1</trackindex>
          <clipindex>1</clipindex>
        </link>
      </clipitem>
    """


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
    id_prefix="a",
):
    """
    Audio clip item (simple, no filters).
    """
    duration_frames = out_f - in_f
    clip_id = f"{id_prefix}clip-{idx}"
    file_id = f"{id_prefix}file-{idx}"

    return f"""
      <clipitem id="{clip_id}">
        <name>{name}</name>
        <enabled>TRUE</enabled>
        <duration>{frames_xml(duration_frames)}</duration>
        {rate_xml(fps)}
        <start>{frames_xml(start)}</start>
        <end>{frames_xml(end)}</end>
        <in>{frames_xml(in_f)}</in>
        <out>{frames_xml(out_f)}</out>

        <file id="{file_id}">
          <name>{name}</name>
          <pathurl>{file_url}</pathurl>
          {rate_xml(fps)}
          <media>
            <audio>
              <samplecharacteristics>
                <samplerate>{int(samplerate)}</samplerate>
                <sampledepth>16</sampledepth>
              </samplecharacteristics>
            </audio>
          </media>
        </file>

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
    """Cross Dissolve transition."""
    return f"""
      <transitionitem id="trans-{idx}">
        <name>Cross Dissolve</name>
        {rate_xml(fps)}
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
    ap = argparse.ArgumentParser(
        description="Generate Premiere Pro FCP7 XML for Unsolved Mysteries episodes"
    )

    # Required
    ap.add_argument("folder", help="Folder containing scene files (scene-000.jpeg/wav, scene-001.jpeg/wav, etc.)")

    # Required background files
    ap.add_argument("--intro-background", required=True, help="Path to intro_background.mp3")
    ap.add_argument("--background-music", required=True, help="Path to background.mp3")
    ap.add_argument("--fog-overlay", required=True, help="Path to fog_overlay.mp4")

    # Timeline settings
    ap.add_argument("--fps", type=float, default=23.976, help="Timeline FPS (default: 23.976)")
    ap.add_argument("--seq-name", default="Unsolved Mysteries Episode", help="Sequence name")
    ap.add_argument("--xml-out", default="unsolved_mysteries_sequence.xml", help="Output XML file path")

    # Timing
    ap.add_argument(
        "--crossfade-duration",
        type=float,
        default=3.0,
        help="Music crossfade duration in seconds (default: 3.0)",
    )
    ap.add_argument(
        "--transition-duration",
        type=float,
        default=1.0,
        help="Cross dissolve duration in seconds (default: 1.0)",
    )

    args = ap.parse_args()

    folder = os.path.abspath(args.folder)
    fps = args.fps
    seq_name = args.seq_name
    crossfade_duration = args.crossfade_duration
    transition_duration = args.transition_duration

    # Required files
    intro_bg_path = os.path.abspath(args.intro_background)
    main_bg_path = os.path.abspath(args.background_music)
    fog_overlay_path = os.path.abspath(args.fog_overlay)

    if not os.path.exists(intro_bg_path):
        raise SystemExit(f"intro_background.mp3 not found: {intro_bg_path}")
    if not os.path.exists(main_bg_path):
        raise SystemExit(f"background.mp3 not found: {main_bg_path}")
    if not os.path.exists(fog_overlay_path):
        raise SystemExit(f"fog_overlay.mp4 not found: {fog_overlay_path}")

    print(f"[OK] Folder: {folder}")
    print(f"[OK] intro_background: {intro_bg_path}")
    print(f"[OK] background_music: {main_bg_path}")
    print(f"[OK] fog_overlay: {fog_overlay_path}")

    # ---------- Phase A: File Discovery & Pairing ----------

    files = os.listdir(folder)

    # Group by scene number (supports split audio files)
    scene_files = {}

    for f in files:
        full_path = os.path.join(folder, f)
        if not os.path.isfile(full_path):
            continue

        scene_num, part_num = extract_scene_and_part(f)
        if scene_num is None:
            continue

        media_type = get_media_type(full_path)
        if media_type == 'unknown':
            continue

        if scene_num not in scene_files:
            scene_files[scene_num] = {'audio_parts': []}

        if media_type == 'audio':
            scene_files[scene_num]['audio_parts'].append((part_num, full_path))
        elif media_type == 'image':
            scene_files[scene_num]['image'] = full_path

    # Sort audio parts numerically (None comes first, then 1, 2, 3...)
    for scene_num in scene_files:
        if 'audio_parts' in scene_files[scene_num]:
            parts = scene_files[scene_num]['audio_parts']
            parts.sort(key=lambda x: (x[0] is not None, x[0] if x[0] is not None else 0))
            scene_files[scene_num]['audio_parts'] = parts

    # Validate scenes have both image and audio parts
    valid_scenes = []
    for scene_num, files_dict in scene_files.items():
        has_image = 'image' in files_dict
        has_audio = 'audio_parts' in files_dict and len(files_dict['audio_parts']) > 0

        if has_image and has_audio:
            valid_scenes.append(scene_num)
        elif has_image or has_audio:
            # Warn about incomplete scenes
            missing = []
            if not has_image:
                missing.append("image")
            if not has_audio:
                missing.append("audio")
            print(f"[WARNING] Scene {scene_num:03d} missing: {', '.join(missing)}")

    if not valid_scenes:
        raise SystemExit("No matching scene-XXX.jpeg/wav pairs found.")

    # Sort by scene number
    valid_scenes = sorted(valid_scenes)

    # Scene-000 is required
    if 0 not in valid_scenes:
        raise SystemExit("scene-000.jpeg and scene-000.wav not found (required).")

    print(f"[OK] Found {len(valid_scenes)} scenes: {valid_scenes}")

    # ---------- Phase B: Metadata Extraction ----------

    scene_data = {}

    for scene_num in valid_scenes:
        image_path = scene_files[scene_num]['image']
        audio_parts = scene_files[scene_num]['audio_parts']

        # Calculate total duration from all audio parts
        total_duration = 0.0
        samplerate = None
        audio_paths = []

        for part_num, audio_path in audio_parts:
            audio_meta = get_audio_metadata(audio_path)
            total_duration += audio_meta['duration']
            if samplerate is None:
                samplerate = audio_meta['samplerate']
            audio_paths.append(audio_path)

        scene_data[scene_num] = {
            'image_path': image_path,
            'audio_paths': audio_paths,  # List of audio file paths
            'audio_duration': total_duration,  # Combined duration
            'audio_samplerate': samplerate,
        }

        parts_info = f" ({len(audio_paths)} parts)" if len(audio_paths) > 1 else ""
        print(f"  scene-{scene_num:03d}: audio={total_duration:.1f}s{parts_info}")

    # Background music metadata
    intro_bg_meta = get_audio_metadata(intro_bg_path)
    main_bg_meta = get_audio_metadata(main_bg_path)
    intro_bg_duration = intro_bg_meta['duration']
    main_bg_duration = main_bg_meta['duration']

    print(f"[OK] intro_background duration: {intro_bg_duration:.1f}s")
    print(f"[OK] background_music duration: {main_bg_duration:.1f}s")

    # Fog overlay metadata
    fog_meta = get_video_metadata(fog_overlay_path)
    fog_duration = fog_meta['duration']

    print(f"[OK] fog_overlay duration: {fog_duration:.1f}s")

    # ---------- Phase C: Timeline Calculation ----------

    # SCENE-000 (Special)
    scene_000_image_start = 0.0
    scene_000_audio_start = 1.5
    scene_000_audio_end = scene_000_audio_start + scene_data[0]['audio_duration']
    audio_000_end = scene_000_audio_end

    # Scene-000 görseli intro fade bittiğinde (audio_000_end + 3.0s) biter
    scene_000_image_end = audio_000_end + crossfade_duration

    print(f"\n[Timeline] scene-000:")
    print(f"  image: {scene_000_image_start:.1f}s → {scene_000_image_end:.1f}s")
    print(f"  audio: {scene_000_audio_start:.1f}s → {scene_000_audio_end:.1f}s")

    # SCENE-001 (Special)
    scene_001_image_start = audio_000_end + crossfade_duration  # intro fade bittiğinde
    scene_001_audio_start = audio_000_end + (2 * crossfade_duration)  # background fade bittiğinde
    scene_001_audio_end = scene_001_audio_start + scene_data[1]['audio_duration']
    scene_001_image_end = scene_001_audio_end

    print(f"[Timeline] scene-001:")
    print(f"  image: {scene_001_image_start:.1f}s → {scene_001_image_end:.1f}s")
    print(f"  audio: {scene_001_audio_start:.1f}s → {scene_001_audio_end:.1f}s")

    # Build timeline
    timeline = []

    # Add scene-000
    timeline.append({
        'scene_num': 0,
        'image_start': scene_000_image_start,
        'image_end': scene_000_image_end,
        'audio_start': scene_000_audio_start,
        'audio_end': scene_000_audio_end
    })

    # Add scene-001
    timeline.append({
        'scene_num': 1,
        'image_start': scene_001_image_start,
        'image_end': scene_001_image_end,
        'audio_start': scene_001_audio_start,
        'audio_end': scene_001_audio_end
    })

    # REGULAR SCENES (002+)
    prev_audio_end = scene_001_audio_end

    for scene_num in valid_scenes[2:]:  # Starting from scene-002
        # Audio: 1.5s gap after previous audio
        audio_start = prev_audio_end + 1.5
        audio_end = audio_start + scene_data[scene_num]['audio_duration']

        # Image: starts when previous audio ends
        image_start = prev_audio_end
        image_end = audio_end

        timeline.append({
            'scene_num': scene_num,
            'image_start': image_start,
            'image_end': image_end,
            'audio_start': audio_start,
            'audio_end': audio_end
        })

        print(f"[Timeline] scene-{scene_num:03d}:")
        print(f"  image: {image_start:.1f}s → {image_end:.1f}s")
        print(f"  audio: {audio_start:.1f}s → {audio_end:.1f}s")

        prev_audio_end = audio_end

    # Add 5 seconds of background music after last narration
    total_duration = prev_audio_end + 5.0
    print(f"\n[OK] Total duration: {total_duration:.1f}s (last narration + 5s background music)")

    # ---------- Phase D: Background Music Timeline ----------

    # intro_background.mp3
    intro_bg_start = 0.0
    intro_bg_fade_start = audio_000_end
    intro_bg_fade_end = audio_000_end + crossfade_duration
    intro_bg_end = intro_bg_fade_end

    # background.mp3 (sequential fade - intro bittikten SONRA başlar)
    main_bg_fade_start = intro_bg_end  # audio_000_end + 3.0s
    main_bg_fade_end = intro_bg_end + crossfade_duration  # audio_000_end + 6.0s

    # Main background music clips (loop if needed)
    main_bg_clips = []

    # First clip with fade-in
    first_clip_start = main_bg_fade_start
    first_clip_end = min(first_clip_start + main_bg_duration, total_duration)

    main_bg_clips.append({
        'start': first_clip_start,
        'end': first_clip_end,
        'fade_in_start': first_clip_start,
        'fade_in_end': main_bg_fade_end,
        'has_fade_in': True
    })

    # Additional loops if needed
    if first_clip_end < total_duration:
        remaining = total_duration - first_clip_end
        num_loops = calculate_loop_instances(main_bg_duration, remaining)

        for loop in range(num_loops):
            loop_start = first_clip_end + (loop * main_bg_duration)
            loop_end = min(loop_start + main_bg_duration, total_duration)

            main_bg_clips.append({
                'start': loop_start,
                'end': loop_end,
                'fade_in_start': None,
                'fade_in_end': None,
                'has_fade_in': False
            })

    print(f"\n[Music] intro_background: {intro_bg_start:.1f}s → {intro_bg_end:.1f}s")
    print(f"[Music] background: {len(main_bg_clips)} clip(s)")

    # ---------- Phase E: Fog Overlay Timeline ----------

    fog_clips = []
    num_fog_loops = calculate_loop_instances(fog_duration, total_duration)

    for loop in range(num_fog_loops):
        loop_start = loop * fog_duration
        loop_end = min(loop_start + fog_duration, total_duration)

        fog_clips.append({
            'start': loop_start,
            'end': loop_end
        })

    print(f"[Fog overlay] {num_fog_loops} clip(s)")

    # ---------- Phase F: Transitions ----------

    transitions = []

    for i in range(1, len(timeline)):
        cut_sec = timeline[i]['image_start']
        half_trans = transition_duration / 2.0

        trans_start = sec_to_frames(cut_sec - half_trans, fps)
        trans_end = sec_to_frames(cut_sec + half_trans, fps)

        transitions.append({
            'index': i,
            'start': trans_start,
            'end': trans_end,
            'from_scene': timeline[i-1]['scene_num'],
            'to_scene': timeline[i]['scene_num']
        })

    print(f"[Transitions] {len(transitions)} cross-dissolve(s)")

    # ---------- XML Generation ----------

    print(f"\n[XML] Generating sequence XML...")

    # V3 Track (Fog Overlay)
    fog_clip_xmls = []
    for idx, fog_clip in enumerate(fog_clips, start=1):
        v_start = sec_to_frames(fog_clip['start'], fps)
        v_end = sec_to_frames(fog_clip['end'], fps)
        v_in = 0
        v_out = v_end - v_start

        clip = make_clipitem_fog_overlay(
            idx=idx,
            name=os.path.basename(fog_overlay_path),
            file_url=to_file_url_localhost(fog_overlay_path),
            start=v_start,
            end=v_end,
            in_f=v_in,
            out_f=v_out,
            fps=fps,
        )
        fog_clip_xmls.append(clip)

    video_track3_xml = "    <track>\n" + "".join(fog_clip_xmls) + "    </track>\n"

    # V1 Track (Images with Ken Burns)
    video_clip_xmls = []
    for item in timeline:
        scene_num = item['scene_num']
        v_start = sec_to_frames(item['image_start'], fps)
        v_end = sec_to_frames(item['image_end'], fps)
        v_in = 0
        v_out = v_end - v_start

        clip = make_clipitem_image(
            idx=scene_num + 1,  # 1-indexed for clip IDs
            name=os.path.basename(scene_data[scene_num]['image_path']),
            file_url=to_file_url_localhost(scene_data[scene_num]['image_path']),
            start=v_start,
            end=v_end,
            in_f=v_in,
            out_f=v_out,
            fps=fps,
            vtrack_index=1,
        )
        video_clip_xmls.append(clip)

    # Transitions
    transition_xmls = []
    for trans in transitions:
        transition_xmls.append(
            make_transition(
                idx=trans['index'],
                start_on_tl=trans['start'],
                end_on_tl=trans['end'],
                fps=fps,
                from_clip_id=f"vclip-{trans['from_scene'] + 1}",
                to_clip_id=f"vclip-{trans['to_scene'] + 1}",
                vtrack_index=1
            )
        )

    video_track1_xml = "    <track>\n" + "".join(video_clip_xmls) + "".join(transition_xmls) + "    </track>\n"

    # A1 Track (Narration) - Support split audio files
    audio_clip_a1_xmls = []
    audio_clip_index = 1

    for item in timeline:
        scene_num = item['scene_num']
        scene_audio_paths = scene_data[scene_num]['audio_paths']

        # Calculate start time for first audio part
        current_audio_start_sec = item['audio_start']

        # Create a clip for each audio part (sequential, no gaps)
        for audio_path in scene_audio_paths:
            # Get metadata for this specific audio part
            part_meta = get_audio_metadata(audio_path)
            part_duration_sec = part_meta['duration']

            # Convert to frames
            a_start = sec_to_frames(current_audio_start_sec, fps)
            a_end = sec_to_frames(current_audio_start_sec + part_duration_sec, fps)
            a_in = 0
            a_out = a_end - a_start

            clip = make_clipitem_audio(
                idx=audio_clip_index,
                name=os.path.basename(audio_path),
                file_url=to_file_url_localhost(audio_path),
                start=a_start,
                end=a_end,
                in_f=a_in,
                out_f=a_out,
                fps=fps,
                samplerate=part_meta['samplerate'],
                atrack_index=1,
                achannel=1,
                id_prefix="a"
            )
            audio_clip_a1_xmls.append(clip)

            # Update start time for next part (no gaps)
            current_audio_start_sec += part_duration_sec
            audio_clip_index += 1

    audio_track1_xml = "    <track>\n" + "".join(audio_clip_a1_xmls) + "    </track>\n"

    # A2 Track (Background Music with Sequential Fade)
    audio_clip_a2_xmls = []

    # intro_background.mp3 (with fade-out)
    intro_a_start = sec_to_frames(intro_bg_start, fps)
    intro_a_end = sec_to_frames(intro_bg_end, fps)
    intro_a_in = 0
    intro_a_out = intro_a_end - intro_a_start

    intro_clip = make_clipitem_audio(
        idx=1,
        name=os.path.basename(intro_bg_path),
        file_url=to_file_url_localhost(intro_bg_path),
        start=intro_a_start,
        end=intro_a_end,
        in_f=intro_a_in,
        out_f=intro_a_out,
        fps=fps,
        samplerate=intro_bg_meta['samplerate'],
        atrack_index=2,
        achannel=1,
        id_prefix="intro",
    )
    audio_clip_a2_xmls.append(intro_clip)

    # background.mp3 clips (first with fade-in, rest without)
    for idx, bg_clip in enumerate(main_bg_clips, start=2):
        bg_a_start = sec_to_frames(bg_clip['start'], fps)
        bg_a_end = sec_to_frames(bg_clip['end'], fps)
        bg_a_in = 0
        bg_a_out = bg_a_end - bg_a_start

        bg_clip_xml = make_clipitem_audio(
            idx=idx,
            name=os.path.basename(main_bg_path),
            file_url=to_file_url_localhost(main_bg_path),
            start=bg_a_start,
            end=bg_a_end,
            in_f=bg_a_in,
            out_f=bg_a_out,
            fps=fps,
            samplerate=main_bg_meta['samplerate'],
            atrack_index=2,
            achannel=1,
            id_prefix="bg",
        )
        audio_clip_a2_xmls.append(bg_clip_xml)

    audio_track2_xml = "    <track>\n" + "".join(audio_clip_a2_xmls) + "    </track>\n"

    # Assemble Sequence XML
    sequence_xml = f"""
{FCP_HEADER}
  <sequence id="seq-1">
    <name>{seq_name}</name>
    <duration>{frames_xml(sec_to_frames(total_duration, fps))}</duration>
    {rate_xml(fps)}
    <timecode>
      {rate_xml(fps)}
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
{video_track1_xml}{video_track3_xml}      </video>
      <audio>
        <numOutputChannels>2</numOutputChannels>
{audio_track1_xml}{audio_track2_xml}      </audio>
    </media>
  </sequence>
{FCP_FOOTER}
"""

    # Write to file
    with open(args.xml_out, "w", encoding="utf-8") as f:
        f.write(sequence_xml)

    print(f"\n[SUCCESS] XML file created: {args.xml_out}")
    print("Import into Premiere Pro: File ▸ Import… (HD 1920x1080 @ 23.976fps, Rec.709)")
    print(f"\nFeatures:")
    print(f"  - {len(timeline)} scenes")
    print(f"  - Simple version: no effects, basic timeline only")
    print(f"  - Fog overlay: V3 track (simple)")
    print(f"  - Background music: Sequential (intro → background)")
    print(f"  - 5-second outro with background music")


if __name__ == "__main__":
    main()
