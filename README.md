# Video Confession Reel Generator

Auto-generates 18-second 9:16 viral confession posts with blurred backgrounds, text cards, and background music.

## Quick Setup

### 1. Install Python

Download from [python.org](https://www.python.org/downloads/) — **check "Add Python to PATH"** during install.

Verify:
```
python --version
```

### 2. Install FFmpeg

```
winget install Gyan.FFmpeg
```

Or download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.

### 3. Install Dependencies

```
pip install -r requirements.txt
```

### 4. Add Your Content

- Put images in `input_images/` — these become the profile pictures in each video
- Put background music (`.mp3` / `.wav`) in `music/` — one will be picked randomly
- Edit `prompts.txt` to customize the confession stories, or use the included examples

### 5. Run

```
python video_generator.py
```

Videos are saved to `videos/`

## Folder Structure

```
├── video_generator.py     # main script
├── requirements.txt       # Python packages
├── prompts.txt            # confession prompts
├── input_images/          # add profile avatar images here
├── music/                 # add background music here
├── videos/                # output directory
└── batch_videos/          # batch output
```

## Requirements

- Python 3.10+
- FFmpeg
- Pillow, moviepy, replicate, requests, numpy (via `requirements.txt`)
