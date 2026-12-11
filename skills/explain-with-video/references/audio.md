# narration and captions

`scripts/narrate.py` turns the scene plan into timed narration. It works with two kinds of speech engine:

- `--provider kokoro`, the default, calls a [Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI) server at `http://127.0.0.1:8880`, or at `--base-url`, with the stock `af_heart` voice. Its captioned-speech endpoint returns word timestamps with the audio.
- `--provider PATH` loads a provider module, a small Python file that wraps any other speech engine. The engine returns only audio, and `scripts/align.py` times the words.

When `local/README.md` names a provider and voice, use those. Otherwise use Kokoro, or a different provider or voice when the request requires it. Keep paid providers and external transfers within the user's authorization. Do not silently switch provider or voice after a failure.

```bash
python3 "$SKILL_DIR/scripts/narrate.py" "$RUN/files/scene-plan.json" --output "$RUN/files/audio" --fframes-captions
```

## Kokoro

Check that the server answers before generation. When this task started it, stop it once narration is final, and verify that it stopped. Leave a server that was already running for other work alone.

## provider modules

A provider module defines:

- `NAME`, a short string recorded in the cache keys and in `timing.json`.
- `synthesize(text, voice, seed, args)`, which returns the speech for one phrase as WAV bytes, mono 16-bit PCM. `args` is the parsed command line, including `base_url` and `timeout`.
- `DEFAULT_VOICE`, optional, used when `--voice` is absent.
- `prepare(args)`, optional, called once before generation. It returns a JSON-serializable dict that describes the voice, such as a hash of the service's voice settings. That dict joins every cache key, so a changed voice regenerates its speech.

An exception from either function fails the phrase with its message. `scripts/say_provider.py` wraps the macOS `say` command. It needs no server, suits drafts and tests, and is the starting point for a new module.

`scripts/align.py` supplies the word timestamps. Whisper large-v3-turbo transcribes each phrase on its own, without seeing the script, and the script's words take the times of the letters Whisper heard. Whisper writes numbers as digits and the aligner spells them out before comparing. The aligner runs through `uv` from the script's inline dependencies. It uses `mlx-whisper`, which needs Apple silicon, and downloads the Whisper model into the Hugging Face cache on first use.

Whisper transcribes in English unless `--language` names the narration's language, such as `pt` for Brazilian Portuguese. A narration in another language needs that option, or Whisper translates it and every take fails.

A take passes when Whisper's transcript holds at least `--min-match` of the script's letters, 0.9 by default. A take below that is made again with the next seed, up to `--attempts`, and the phrase fails when no take passes. An engine that ignores the seed makes the same take every time. `timing.json` records the seed, the match and Whisper's transcript of every phrase. A failed phrase leaves its best take and transcript in the cache under `rejected-`. Read that transcript before rewording the phrase: a homophone or a spelling difference fails differently from a skipped or repeated word.

A passing take can still say a different word. Read Whisper's transcript of every phrase whose match is below 1.0. A homophone such as red and read is harmless. A word that changes the meaning is not: in one video the voice contracted "what the client is promised" so that every take sounded like "has promised". Try other seeds with `--seed`, then reword the phrase.

## exporter output

Use the script's `--help` for timing options. Set `--fps` to the video frame rate, which defaults to 30. The exporter pads scene ends with silence to whole frames without cutting speech. It writes scene WAVs, a complete narration WAV, `words.json`, `captions.vtt`, `transcript.md`, and `timing.json`. Scene clips include their holds. Place each clip once at its recorded start, or place the complete WAV once at zero. Do not add the holds again in scene code. Consume `timing.json` only when its status is `complete` and its `source_sha256` matches the current scene plan. A failed generation invalidates that timing file.

The `--fframes-captions` option also writes `captions-fframes.vtt`, recorded as `captions_fframes` in the timing file. It uses the same cue times and text as the standard sidecar. The pinned renderer requires total-minute timestamps and one physical line per cue, with `<br>` between display lines. Use this derived file for FFrames ingestion. Deliver and validate the standard `captions.vtt`.

## timing and reuse

Use measured audio duration and returned word timestamps. Never spread words uniformly across an estimated duration and call that alignment. If a provider cannot return usable timestamps, use a verified alignment tool or report the missing caption step. Compare important names and numbers against the final script. The exporter records narrow corrections as `alignment_adjustment`: Kokoro timestamps at its trimmed audio boundaries, and words Whisper did not hear, which take the gap between their neighbours. Inspect those records before accepting an adjustment.

The exporter caches unchanged speech by input and voice settings. For a provider module the key includes what `prepare` returns. Keep the cache with the working project so revisions regenerate only changed text. If a voice model changes behind the same endpoint without changing that record, delete the affected cache before comparing or shipping output.

Check the caption text against the spoken script and keep each cue short enough to read. Captions must match the final audio, with ordered intervals inside the video duration. Reserve space so captions do not cover meaningful UI. Deliver a separate WebVTT file and a captioned export when the chosen player cannot expose it reliably.

Keep narration intelligible. Music and sound effects are optional. If used, lower music during speech and time cues from the same event timings as the animation. Read the upstream FFrames audio guide for mixing and ducking. Measure loudness and peaks, then listen for pronunciation, abrupt edits, pauses, and balance. Measurements alone do not establish audible quality.
