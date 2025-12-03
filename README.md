# Unsolved Mysteries Episode Builder

Generate Adobe Premiere Pro FCP7 XML sequences for "Unsolved Mysteries" style video episodes.

## Features

- **HD 1920x1080 @ 23.976fps** (Rec.709 color space)
- **Custom timeline structure** with special scene-000 and scene-001 timing
- **V3 Track**: Fog overlay video (loops automatically)
- **V1 Track**: Scene images with 1.0s cross-dissolve transitions
- **A1 Track**: Narration audio
- **A2 Track**: Background music (intro → main background, sequential)
- **5-second outro**: Background music continues for 5 seconds after last narration

## Requirements

### System Dependencies
```bash
# macOS
brew install mediainfo

# Ubuntu/Debian
sudo apt-get install mediainfo

# Windows
# Download and install MediaInfo from https://mediaarea.net/en/MediaInfo
```

### Python Dependencies
```bash
pip install -r requirements.txt
```

## File Naming Convention

Your scene folder should contain matching pairs of image and audio files:

```
ImagesAndSounds/
├── unsolved_mysteries_20251126_093506-scene-000.jpeg
├── unsolved_mysteries_20251126_093506-scene-000.wav
├── unsolved_mysteries_20251126_093506-scene-001.jpeg
├── unsolved_mysteries_20251126_093506-scene-001.wav
├── unsolved_mysteries_20251126_093506-scene-002.jpeg
├── unsolved_mysteries_20251126_093506-scene-002.wav
└── ...
```

**Note**: `scene-000` is **required** as the intro scene.

### Split Audio Files (TTS Support)

When TTS (Text-to-Speech) systems split long narrations into multiple files, the script automatically handles them:

```
ImagesAndSounds/
├── scene-005.jpeg           (single image)
├── scene-005-01.wav         (first audio part)
├── scene-005-02.wav         (second audio part)
├── scene-005-03.wav         (third audio part - if needed)
└── ...
```

**How it works:**
- Audio parts are automatically detected by the `-01`, `-02`, `-03` suffix pattern
- Parts are sorted numerically and played sequentially on the timeline
- Total duration is calculated by combining all parts
- No gaps between audio parts (continuous playback)
- Mix of single and split audio files is supported

**Example:**
- `scene-005.wav` → Single audio file (works as before)
- `scene-006-01.wav`, `scene-006-02.wav` → Split audio (automatically concatenated)

## Usage

### Basic Command

```bash
python build_unsolved_mysteries_episode.py \
    "/path/to/ImagesAndSounds" \
    --intro-background "/path/to/intro_background.mp3" \
    --background-music "/path/to/background.mp3" \
    --fog-overlay "/path/to/fog_overlay.mp4" \
    --seq-name "Unsolved Mysteries Ep1" \
    --xml-out "/path/to/output.xml"
```

### Real Example

```bash
python build_unsolved_mysteries_episode.py \
    "/Users/serdarturan/Side Hustle/Youtube/Story - Unsolved Mysteries/Episodes/USM_001/ImagesAndSounds" \
    --intro-background "/Users/serdarturan/Side Hustle/Youtube/Story - Unsolved Mysteries/Common Sounds/intro_background.mp3" \
    --background-music "/Users/serdarturan/Side Hustle/Youtube/Story - Unsolved Mysteries/Common Sounds/background.mp3" \
    --fog-overlay "/Users/serdarturan/Side Hustle/Youtube/Story - Unsolved Mysteries/Common Assets/fog_overlay.mp4" \
    --seq-name "Unsolved Mysteries Ep1" \
    --xml-out "/Users/serdarturan/Side Hustle/Youtube/Story - Unsolved Mysteries/Episodes/USM_001/outputEp1.xml"
```

## Command-Line Options

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `folder` | **Yes** | - | Folder containing scene files (scene-000.jpeg/wav, etc.) |
| `--intro-background` | **Yes** | - | Path to intro_background.mp3 |
| `--background-music` | **Yes** | - | Path to background.mp3 |
| `--fog-overlay` | **Yes** | - | Path to fog_overlay.mp4 |
| `--seq-name` | No | "Unsolved Mysteries Episode" | Sequence name in Premiere Pro |
| `--xml-out` | No | "unsolved_mysteries_sequence.xml" | Output XML file path |
| `--fps` | No | 23.976 | Timeline FPS |
| `--crossfade-duration` | No | 3.0 | Music crossfade duration (seconds) |
| `--transition-duration` | No | 1.0 | Cross dissolve duration (seconds) |

## Timeline Structure

### Scene-000 (Intro Scene)
- **Image (V1)**: Starts at `0.0s`
- **Audio (A1)**: Starts at `1.5s`
- **intro_background.mp3 (A2)**: Starts at `0.0s`, ends when scene-000 audio ends + 3.0s

### Scene-001
- **Image (V1)**: Starts when intro_background ends (`audio_000_end + 3.0s`)
- **Audio (A1)**: Starts when background music begins (`audio_000_end + 6.0s`)

### Scene-002 and Beyond
- **Image (V1)**: Starts when previous audio ends
- **Audio (A1)**: Starts `1.5s` after previous audio ends
- **Transition**: 1.0s cross-dissolve between images

### Outro
- After the last narration ends, background music continues for **5 seconds**

## Importing into Premiere Pro

1. Open Adobe Premiere Pro 2025
2. Go to **File** → **Import…**
3. Select the generated XML file
4. The sequence will be imported with:
   - HD 1920x1080 resolution
   - 23.976 fps (NTSC drop frame)
   - Rec.709 color space

## Troubleshooting

### "No matching scene-XXX.jpeg/wav pairs found"
- Ensure your files follow the naming convention with `scene-000`, `scene-001`, etc.
- Check that both `.jpeg` (or `.jpg`) and `.wav` files exist for each scene

### "scene-000.jpeg and scene-000.wav not found (required)"
- Scene-000 is mandatory as the intro scene
- Make sure you have both the image and audio for scene-000

### "intro_background.mp3 not found"
- Check the path to your intro background music file
- Use absolute paths or paths relative to where you run the script

### Imported sequence appears empty in Premiere
- Make sure all file paths in the XML are accessible from your system
- Try using absolute paths instead of relative paths
- Check that media files haven't been moved or renamed

## License

MIT License - Feel free to use and modify for your projects.
