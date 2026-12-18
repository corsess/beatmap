# beatmap

TTF and OTF to bitmap font converter specifically made for Garmin Connect IQ.

## Usage

Requires Python 3.11+.

```powershell
python -m pip install -r requirements.txt
```

```powershell
python beatmap.py font.ttf --height 90
```

The `out` folder gets the `.fnt`, `.png` and `.xml` files for your project's `resources/fonts`, plus a preview on a round screen.

| Option | Default | Description |
|---|---|---|
| `--height` | required | digit height in pixels |
| `--chars` | `0123456789:` | characters to export |
| `--mono` | off | 1-bit glyphs without antialiasing |
| `--name` | font name and height | resource ID and file name |
| `--out` | `out` | output folder |
| `--screen` | `390` | preview screen diameter |