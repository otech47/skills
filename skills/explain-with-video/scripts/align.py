# /// script
# requires-python = ">=3.12"
# dependencies = ["mlx-whisper==0.4.3"]
# ///
"""Word timestamps for narration whose speech engine returns none.

Reads one JSON request per line on stdin, {"audio": path, "text": script}, and writes one JSON line per request:
{"words": [...], "match": fraction, "heard": transcript}. Each word is a whitespace token of the script with
start_time and end_time in seconds, the format narrate.py also gets from Kokoro.

Whisper transcribes the audio with its own word timings and without seeing the script, so the transcript also
checks what the speech engine said. The script and the transcript are matched letter by letter. A script word
takes the times of its matched letters, and a word with no match takes the gap between its neighbours. `match`
is the share of script letters found in the transcript.
"""
import difflib
import json
import re
import sys
import wave

MODEL = "mlx-community/whisper-large-v3-turbo"


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


def cardinal(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            rest = n % size
            return cardinal(n // size) + " " + name + ("" if rest == 0 else " " + cardinal(rest))


def ordinal(n):
    words = cardinal(n).split()
    last = words[-1]
    words[-1] = ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return " ".join(words)


def spoken(text):
    """Whisper writes numbers as digits. Narration scripts spell them out, so the transcript is spelled out too."""
    def number(match):
        digits, fraction, suffix = match.group(1).replace(",", ""), match.group(2), (match.group(3) or "").casefold()
        if len(digits) > 12:
            return match.group(0)
        if suffix in ("st", "nd", "rd", "th"):
            return ordinal(int(digits))
        words = cardinal(int(digits))
        if fraction:
            words += " point " + " ".join(ONES[int(d)] for d in fraction)
        return words + (" percent" if suffix == "%" else "")
    return re.sub(r"(\d[\d,]*)(?:\.(\d+))?(st|nd|rd|th|%)?", number, text)


def letters(text):
    return "".join(re.findall(r"\w", text.casefold()))


def duration(path):
    with wave.open(path) as audio:
        return audio.getnframes() / audio.getframerate()


def heard_letters(result):
    """Each letter Whisper heard with its time, spread evenly across the word that holds it."""
    chars, times = [], []
    for segment in result.get("segments", []):
        for word in segment.get("words", []):
            text = letters(spoken(word["word"]))
            if not text:
                continue
            start, end = float(word["start"]), float(word["end"])
            step = (end - start) / len(text)
            for index, char in enumerate(text):
                chars.append(char)
                times.append((start + index * step, start + (index + 1) * step))
    return "".join(chars), times


def align(result, text, total):
    tokens = text.split()
    script = [letters(token) for token in tokens]
    flat = "".join(script)
    heard, times = heard_letters(result)
    mapped = [None] * len(flat)
    for block in difflib.SequenceMatcher(None, flat, heard, autojunk=False).get_matching_blocks():
        for offset in range(block.size):
            mapped[block.a + offset] = times[block.b + offset]
    words, cursor = [], 0
    for token, form in zip(tokens, script):
        spans = [span for span in mapped[cursor:cursor + len(form)] if span]
        cursor += len(form)
        words.append({"word": token, "start_time": spans[0][0], "end_time": spans[-1][1]} if spans else {"word": token})
    index = 0
    while index < len(words):
        if "start_time" in words[index]:
            index += 1
            continue
        stop = index
        while stop < len(words) and "start_time" not in words[stop]:
            stop += 1
        low = words[index - 1]["end_time"] if index else 0.0
        high = words[stop]["start_time"] if stop < len(words) else total
        step = max(0.0, high - low) / (stop - index)
        for k in range(index, stop):
            words[k] |= {"start_time": low + (k - index) * step, "end_time": low + (k - index + 1) * step,
                         "alignment_adjustment": "not heard in the transcript; placed in the gap between its neighbours"}
        index = stop
    # narrate.py wants each word to start after the previous one ends, inside the audio
    prior = 0.0
    for word in words:
        start = min(max(word["start_time"], prior), total - 0.01)
        end = min(max(word["end_time"], start + 0.01), total)
        word["start_time"], word["end_time"] = round(start, 3), round(end, 3)
        prior = word["end_time"]
    matched = sum(1 for span in mapped if span)
    return words, matched / max(1, len(flat))


def main():
    import mlx_whisper

    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        result = mlx_whisper.transcribe(request["audio"], path_or_hf_repo=MODEL, language=request.get("language", "en"), word_timestamps=True,
                                        condition_on_previous_text=False, verbose=None)
        words, match = align(result, request["text"], duration(request["audio"]))
        print(json.dumps({"words": words, "match": round(match, 4), "heard": result.get("text", "").strip(), "model": MODEL}), flush=True)


if __name__ == "__main__":
    main()
